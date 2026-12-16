"""Pure gate logic for the public models (margin_sc, margin_elo). No DB, no ESPN, no research modules.

Gates (values in jobs/config.py SC_GATES; the user approved them after seeing the stage B numbers):
  G1a  MAE <= const MAE - 0.25
  G1b  paired dMAE (sc1 - fs1) 99% upper bound <= +0.10   -> judged from a bdl_gate_checks row written by the
       research-side jobs.g1b_check (fail closed: see g1b_row_verdict)
  G2'  win Brier <= Elo-only win Brier, calibration slope in (0.7, 1.3), |intercept| <= 0.3
  G3   |bias| <= 0.5 and all 30 teams present
There is deliberately NO absolute MAE gate (the old 10.5).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from jobs.config import ELO_FALLBACK_G1A, SC_FRESH_DAYS, SC_GATES
from jobs.model import margin_to_win_prob

EPS = 1e-12


def win_metrics(preds: pd.DataFrame) -> dict:
    """preds: margin, mu, sigma. Same definitions as jobs.score_ablation.summary (tested to 1e-9)."""
    from sklearn.linear_model import LogisticRegression
    p = np.array([margin_to_win_prob(m, s) for m, s in zip(preds["mu"], preds["sigma"])])
    y = (preds["margin"].to_numpy() > 0).astype(float)
    err = preds["margin"].to_numpy() - preds["mu"].to_numpy()
    pc = np.clip(p, 1e-6, 1 - 1e-6)
    lz = np.log(pc / (1 - pc)).reshape(-1, 1)
    lr = LogisticRegression(C=1e9, solver="lbfgs").fit(lz, y)
    return {"n": int(len(preds)), "mae": float(np.abs(err).mean()), "bias": float(err.mean()),
            "winner_accuracy": float(((preds["mu"].to_numpy() > 0) == (preds["margin"].to_numpy() > 0)).mean()),
            "win_brier": float(((p - y) ** 2).mean()),
            "cal_slope": float(lr.coef_[0][0]), "cal_intercept": float(lr.intercept_[0])}


def check_gates_sc(sc: dict, const: dict, elo: dict, team_ok: bool, gates=SC_GATES,
                   parts: Sequence[str] = ("g1a", "g2", "g3")) -> Tuple[bool, List[str]]:
    """G1a + G2' + G3 for margin_sc (G1b is judged from the bdl_gate_checks row). Every gate is read and
    evaluated; a failing gate adds one reason and never hides the others. `parts` lets the one-shot
    confirmation use only G1a and G2' (G3 is not part of its decision rule)."""
    g1a, brier_d = gates["g1a_mae_vs_const"], gates["g2_brier_vs_elo_max_delta"]
    slope_lo, slope_hi = gates["g2_cal_slope"]
    icpt, bias_max, n_teams = gates["g2_cal_intercept_abs"], gates["g3_bias_abs"], gates["g3_teams"]
    reasons: List[str] = []
    if "g1a" in parts and sc["mae"] > const["mae"] - g1a + EPS:
        reasons.append(f"G1a: MAE {sc['mae']:.3f} not better than const {const['mae']:.3f} by {g1a}")
    if "g2" in parts:
        if sc["win_brier"] > elo["win_brier"] + brier_d + EPS:
            reasons.append(f"G2-brier: win Brier {sc['win_brier']:.4f} > Elo-only {elo['win_brier']:.4f}")
        if not (slope_lo - EPS <= sc["cal_slope"] <= slope_hi + EPS):
            reasons.append(f"G2-slope: calibration slope {sc['cal_slope']:.3f} outside ({slope_lo}, {slope_hi})")
        if abs(sc["cal_intercept"]) > icpt + EPS:
            reasons.append(f"G2-intercept: |intercept| {abs(sc['cal_intercept']):.3f} > {icpt}")
    if "g3" in parts:
        if abs(sc["bias"]) > bias_max + EPS:
            reasons.append(f"G3-bias: |bias| {abs(sc['bias']):.3f} > {bias_max}")
        if not team_ok:
            reasons.append(f"G3-teams: not all {n_teams} teams present in eligible rows")
    return (not reasons), reasons


def elo_fallback_verdict(elo: dict, const: dict, margin: float = ELO_FALLBACK_G1A) -> Tuple[bool, List[str]]:
    """margin_elo is bound only by G1a (calibration is reported, not judged)."""
    if elo["mae"] > const["mae"] - margin + EPS:
        return False, [f"G1a: Elo-only MAE {elo['mae']:.3f} not better than const {const['mae']:.3f} by {margin}"]
    return True, []


def check_gates_elo(elo: dict, const: dict, team_ok: bool, gates=SC_GATES) -> Tuple[bool, List[str]]:
    """Weekly retrain of margin_elo: G1a + G3 only (no G1b, no calibration gate, no Elo-vs-Elo Brier)."""
    bias_max, n_teams = gates["g3_bias_abs"], gates["g3_teams"]
    _, reasons = elo_fallback_verdict(elo, const)
    if abs(elo["bias"]) > bias_max + EPS:
        reasons.append(f"G3-bias: |bias| {abs(elo['bias']):.3f} > {bias_max}")
    if not team_ok:
        reasons.append(f"G3-teams: not all {n_teams} teams present in eligible rows")
    return (not reasons), reasons


def confirmation_decision(sc: dict, elo: dict, const: dict, gates=SC_GATES) -> dict:
    """The pre-registered decision table of the one-shot confirmation (G1b and G3 are not part of it)."""
    sc_ok, sc_reasons = check_gates_sc(sc, const, elo, True, gates, parts=("g1a", "g2"))
    elo_ok, elo_reasons = elo_fallback_verdict(elo, const)
    decision = "margin_sc" if sc_ok else ("margin_elo" if elo_ok else "none")
    return {"decision": decision, "sc_pass": sc_ok, "sc_reasons": sc_reasons,
            "elo_g1a_pass": elo_ok, "elo_reasons": elo_reasons}


def _d(x) -> dt.date:
    if isinstance(x, pd.Timestamp):
        return x.date()
    if isinstance(x, dt.datetime):
        return x.date()
    if isinstance(x, str):
        return dt.date.fromisoformat(x[:10])
    return x


def g1b_row_verdict(row: Optional[dict], now: dt.datetime, sc_hash: str, gates=SC_GATES,
                    fresh_days: int = SC_FRESH_DAYS) -> Tuple[bool, List[str]]:
    """Fail closed: the latest bdl_gate_checks row must exist, pass, match this config and be fresh."""
    thr = gates["g1b_dmae_hi_max"]
    if row is None:
        return False, ["G1b: no bdl_gate_checks row"]
    reasons: List[str] = []
    window = dt.timedelta(days=fresh_days)
    try:
        if row.get("pass") is not True:
            reasons.append("G1b: row pass is not TRUE")
        if row.get("hi") is None or float(row["hi"]) > thr + EPS:
            reasons.append(f"G1b: hi {row.get('hi')} > {thr}")
        if row.get("threshold") is None or abs(float(row["threshold"]) - thr) > EPS:
            reasons.append(f"G1b: row threshold {row.get('threshold')} != current gate {thr}")
        if row.get("sc_config_hash") != sc_hash:
            reasons.append(f"G1b: sc_config_hash {row.get('sc_config_hash')} != {sc_hash} (config changed)")
        if row.get("run_at") is None or row["run_at"] < now - window:
            reasons.append(f"G1b: run_at {row.get('run_at')} older than {fresh_days} days")
        bdl_max, espn_max, through = (_d(row.get("bdl_max_final_date")), _d(row.get("espn_max_final_date")),
                                      _d(row.get("through_date")))
        if bdl_max - through > window:
            reasons.append(f"G1b: through_date {through} is more than {fresh_days} days behind bdl {bdl_max}")
        if espn_max < bdl_max - window:
            reasons.append(f"G1b: espn_max_final_date {espn_max} more than {fresh_days} days behind bdl {bdl_max}")
    except (TypeError, KeyError, ValueError) as exc:
        reasons.append(f"G1b: unreadable row ({type(exc).__name__})")
    return (not reasons), reasons


def eval_set_hash(game_ids: Iterable) -> str:
    return hashlib.sha256("\n".join(sorted(str(g) for g in game_ids)).encode("utf-8")).hexdigest()


def eval_summary(preds: pd.DataFrame) -> dict:
    """What an active version stores in metrics so a later candidate can be compared on the SAME games."""
    p = np.array([margin_to_win_prob(m, s) for m, s in zip(preds["mu"], preds["sigma"])])
    y = (preds["margin"].to_numpy() > 0).astype(float)
    return {"eval_through_date": _d(preds["date"].max()).isoformat(), "n": int(len(preds)),
            "win_brier": float(((p - y) ** 2).mean()), "eval_set_hash": eval_set_hash(preds["game_id"])}


PROMOTION_MIN_NEW = 200     # new games (after the active version's eval_through_date) needed before Brier is judged


def _game_key(game_id) -> str:
    return str(game_id).split(":")[-1]


def promotion_check(cand_preds: pd.DataFrame, active_metrics: Optional[dict], live_rows: Optional[Sequence[dict]] = None,
                    gates=SC_GATES, rebaseline: bool = False) -> dict:
    """Upgrade protection on win Brier. -> {ok, reason, mode, n_new, cand_brier, active_brier}.

    Why not compare on the old eval set: the walk-forward is an expanding window, so a weekly retrain reproduces
    the SAME predictions for every date <= the active version's eval_through_date. That comparison is vacuous
    (identical by construction) and can never catch a regression. What can differ is the NEW segment (games after
    eval_through_date), where the candidate is judged against what the active model actually predicted LIVE
    (`live_rows` = its bdl_v_live_record rows: bdl_id, p_home_win, margin; final, not suspect) on the same games.

    Rule: with n >= PROMOTION_MIN_NEW new games the candidate's walk-forward win Brier must be <= the active
    model's live Brier + promotion_brier_tol; with fewer it passes with reason "insufficient new games" (recorded
    in the gates json) - this is a real limitation: a regression in the first <200 games after a promotion is not
    caught here. The eval-set hash check is kept ONLY to detect a config/code change that altered the old
    predictions (fails closed unless `rebaseline`, which needs the user's consent). Live predictions are made
    before the game with the then-current features, the candidate is walk-forward (no future leakage), so the two
    are comparable but not identical in feature timing."""
    tol = gates["promotion_brier_tol"]
    out = {"ok": True, "reason": "", "mode": "no_active", "n_new": 0, "cand_brier": None, "active_brier": None}
    if active_metrics is None:
        out["reason"] = "no active version"
        return out
    through = active_metrics.get("eval_through_date")
    if through is None or "eval_set_hash" not in active_metrics or "win_brier" not in active_metrics:
        mismatch = "active version has no eval_set_hash / eval_through_date"
    else:
        old = cand_preds[cand_preds["date"].map(_d) <= _d(through)]
        mismatch = None
        if old.empty or eval_set_hash(old["game_id"]) != active_metrics["eval_set_hash"]:
            mismatch = (f"eval set differs from the active version through {through} "
                        f"(candidate n={len(old)}, active n={active_metrics.get('n')}); config or code changed")
    if mismatch:
        out["mode"] = "eval_set_mismatch"
        out["ok"] = bool(rebaseline)
        out["reason"] = (f"rebaseline: {mismatch}; Brier comparison skipped" if rebaseline
                         else f"promotion: eval set mismatch, failing closed ({mismatch})")
        return out
    new = cand_preds[cand_preds["date"].map(_d) > _d(through)]
    live = {_game_key(r["bdl_id"]): r for r in (live_rows or [])}
    pairs = [(float(margin_to_win_prob(m, s)), float(live[_game_key(g)]["p_home_win"]),
              1.0 if float(live[_game_key(g)]["margin"]) > 0 else 0.0)
             for g, m, s in zip(new["game_id"], new["mu"], new["sigma"]) if _game_key(g) in live]
    n = len(pairs)
    out["n_new"] = n
    if n < PROMOTION_MIN_NEW:
        out["mode"] = "insufficient_new_games"
        out["reason"] = (f"insufficient new games ({n} < {PROMOTION_MIN_NEW} live-scored games after {through}); "
                         "Brier comparison not judged")
        return out
    cb = sum((c - y) ** 2 for c, _a, y in pairs) / n
    ab = sum((a - y) ** 2 for _c, a, y in pairs) / n
    out.update(mode="compared", cand_brier=cb, active_brier=ab)
    if cb > ab + tol + EPS:
        out["ok"] = False
        out["reason"] = f"promotion: win Brier {cb:.4f} degrades active live {ab:.4f} by > {tol} on {n} new games"
    else:
        out["reason"] = f"win Brier {cb:.4f} vs active live {ab:.4f} on the same {n} new games"
    return out


def promotion_verdict(cand_preds: pd.DataFrame, active_metrics: Optional[dict], live_rows: Optional[Sequence[dict]] = None,
                      gates=SC_GATES, rebaseline: bool = False) -> Tuple[bool, str]:
    out = promotion_check(cand_preds, active_metrics, live_rows, gates, rebaseline)
    return out["ok"], out["reason"]


def criteria_hash(spec: dict) -> str:
    return hashlib.sha256(json.dumps(spec, sort_keys=True, default=str).encode("utf-8")).hexdigest()


# ---- block bootstrap (same algorithm as jobs.feature_ablation.block_bootstrap_ci; no research import) ----
def block_bootstrap_ci(d: pd.DataFrame, reps: int = 2000, seed: int = 0, level: float = 0.99,
                       block_days: int = 14) -> Tuple[float, float, float]:
    """(mean, lo, hi) of d['d']; resamples whole date blocks with replacement. d needs `date` and `d`."""
    mean = float(d["d"].mean())
    dates = pd.to_datetime(d["date"])
    ids = ((dates - dates.min()).dt.days // block_days).to_numpy()
    sums = np.bincount(ids, weights=d["d"].to_numpy(), minlength=int(ids.max()) + 1)
    counts = np.bincount(ids, minlength=int(ids.max()) + 1).astype(float)
    keep = counts > 0
    sums, counts = sums[keep], counts[keep]
    rng = np.random.default_rng(seed)
    draws = np.empty(reps)
    for i in range(reps):
        pick = rng.integers(0, len(sums), len(sums))
        draws[i] = sums[pick].sum() / counts[pick].sum()
    a = (1.0 - level) / 2.0
    return mean, float(np.quantile(draws, a)), float(np.quantile(draws, 1.0 - a))
