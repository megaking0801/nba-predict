"""Stage B evaluation for the public (score-only) model. Read-only.

    python -m jobs.score_ablation --out docs/handoff/stage-b-sc1.json

(a) reference: sc1 on bdl vs fs1 on ESPN, paired on (ET date, home, away). Reported, not judged.
(b) the pre-registered one-shot keep rule for {pd10_diff, pd30_diff} (sc2 vs sc1).
    Deviation approved by the user on 2026-12-16: win-probability Brier replaces cover Brier.
(c) baselines on bdl: constant, Elo-only, always-home, sc1, sc2.

The confirmation segment (2025-26 onward) is cut from both tables BEFORE walk_forward runs,
so no number here is computed from it. Plan: docs/superpowers/plans/2026-12-16-stage-b-sc1-features.md
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

import numpy as np
import pandas as pd

from jobs.config import CONFIG
from jobs.evaluate import walk_forward
from jobs.feature_ablation import (BLOCK_DAYS, CI_LEVEL, FEATURE_SEGMENT, MIN_GAIN, SEASON_SHARE,
                                   _prepare_session, _scrub, block_bootstrap_ci, paired_delta,
                                   per_season_delta)
from jobs.model import margin_to_win_prob
from jobs.score_features import SC1_FEATURES, SC2_FEATURES, build_score_table, load_bdl_bundles

LAST_DEV_SEASON = "2024-25"          # 2025-26 onward is the confirmation segment
REPS, SEED = 2000, 0
SEASON_TYPES = FEATURE_SEGMENT["season_types"]


def cut_dev(table: pd.DataFrame) -> pd.DataFrame:
    out = table[table["season"] <= LAST_DEV_SEASON].reset_index(drop=True)
    assert out["season"].max() <= LAST_DEV_SEASON
    return out


def in_segment(preds: pd.DataFrame, meta: pd.DataFrame) -> pd.DataFrame:
    ok = meta[meta["season_type"].isin(SEASON_TYPES)
              & (meta["season"] >= FEATURE_SEGMENT["first_season"])
              & (meta["season"] <= FEATURE_SEGMENT["last_season"])]["game_id"]
    return preds[preds["game_id"].isin(set(ok))].reset_index(drop=True)


def with_prob(preds: pd.DataFrame) -> pd.DataFrame:
    p = preds.copy()
    p["p_home"] = [margin_to_win_prob(m, s) for m, s in zip(p["mu"], p["sigma"])]
    p["y"] = (p["margin"] > 0).astype(float)
    return p


def brier(p: pd.DataFrame) -> float:
    return float(((p["p_home"] - p["y"]) ** 2).mean())


def calibration(p: pd.DataFrame) -> dict:
    from sklearn.linear_model import LogisticRegression
    pc = p["p_home"].clip(1e-6, 1 - 1e-6).to_numpy()
    lz = np.log(pc / (1 - pc)).reshape(-1, 1)
    lr = LogisticRegression(C=1e9, solver="lbfgs").fit(lz, p["y"].to_numpy())
    return {"cal_slope": float(lr.coef_[0][0]), "cal_intercept": float(lr.intercept_[0])}


def summary(p: pd.DataFrame) -> dict:
    p = with_prob(p)
    return {"n": int(len(p)), "mae": float((p["margin"] - p["mu"]).abs().mean()),
            "winner_accuracy": float(((p["mu"] > 0) == (p["margin"] > 0)).mean()),
            "win_brier": brier(p), **calibration(p)}


def decide_sc(s: dict) -> dict:
    """Pre-registered keep rule for the pd pair (win Brier replaces cover Brier)."""
    failed = []
    if not s["mean"] <= -MIN_GAIN:
        failed.append("gain")
    if not s["hi"] < 0:
        failed.append("interval")
    if not s["share_negative"] >= SEASON_SHARE - 1e-9:
        failed.append("seasons")
    if s.get("win_brier_delta") is None or not s["win_brier_delta"] <= 0:
        failed.append("win_brier")
    if s["n_cand"] < s["n_base"]:
        failed.append("coverage")
    return {"keep": not failed, "failed": failed}


def judge_pd(base: pd.DataFrame, cand: pd.DataFrame) -> dict:
    d = paired_delta(base, cand)
    mean, lo, hi = block_bootstrap_ci(d, reps=REPS, seed=SEED, level=CI_LEVEL, block_days=BLOCK_DAYS)
    seasons, share = per_season_delta(d)
    common = set(d["game_id"])
    pb, pc = with_prob(base[base["game_id"].isin(common)]), with_prob(cand[cand["game_id"].isin(common)])
    m = pb[["game_id", "date", "season", "p_home", "y"]].merge(pc[["game_id", "p_home"]], on="game_id",
                                                              suffixes=("_b", "_c"))
    m["d"] = (m["p_home_c"] - m["y"]) ** 2 - (m["p_home_b"] - m["y"]) ** 2
    bmean, blo, bhi = block_bootstrap_ci(m[["date", "d"]], reps=REPS, seed=SEED, level=CI_LEVEL,
                                         block_days=BLOCK_DAYS)
    s = {"n": int(len(d)), "n_base": int(len(base)), "n_cand": int(len(cand)),
         "mean": mean, "lo": lo, "hi": hi, "share_negative": share, "per_season": seasons,
         "win_brier_delta": bmean, "win_brier_ci_reference_only": [blo, bhi]}
    s.update(decide_sc(s))
    return s


def _keyed(preds: pd.DataFrame, table: pd.DataFrame, extra=()) -> pd.DataFrame:
    """preds (game_id, date, season, margin, mu, sigma) + home/away from the table."""
    return preds.merge(table[["game_id", "home_abbr", "away_abbr", *extra]], on="game_id")


def pair_reference(sc_preds: pd.DataFrame, sc_table: pd.DataFrame,
                   fs_preds: pd.DataFrame, fs_table: pd.DataFrame) -> dict:
    key = ["date", "home_abbr", "away_abbr"]
    a = _keyed(sc_preds, sc_table, ("games_played_min",))
    b = _keyed(fs_preds, fs_table)
    assert not a.duplicated(key).any() and not b.duplicated(key).any()
    m = a.merge(b, on=key, suffixes=("_sc", "_fs"))
    m["d"] = (m["margin_sc"] - m["mu_sc"]).abs() - (m["margin_sc"] - m["mu_fs"]).abs()
    d = m.rename(columns={"season_sc": "season"})[["date", "season", "d"]]
    mean, lo, hi = block_bootstrap_ci(d, reps=REPS, seed=SEED, level=CI_LEVEL, block_days=BLOCK_DAYS)
    seasons, share = per_season_delta(d)
    tup = lambda df: set(df[key].apply(tuple, axis=1))
    in_fs_table, in_sc_table = tup(fs_table), tup(sc_table)
    paired = tup(m)

    def unmatched(side: pd.DataFrame, other_table_keys: set) -> dict:
        keys = side[key].apply(tuple, axis=1)
        miss = keys[~keys.isin(paired)]
        return {"n": int(len(miss)),
                "not_in_other_table": int((~miss.isin(other_table_keys)).sum()),
                "in_other_table_but_not_scored (eligibility / no box score / segment)":
                    int(miss.isin(other_table_keys).sum())}

    bins = pd.cut(a["games_played_min"], [-1, 9, 29, 10_000], labels=["<10", "10-29", ">=30"])
    a_keys = a[key].apply(tuple, axis=1)
    coverage = {str(k): {"n_sc": int(len(g)), "paired": int(a_keys[g.index].isin(paired).sum())}
                for k, g in a.groupby(bins, observed=False)}
    return {
        "n_sc_in_segment": int(len(a)), "n_fs_in_segment": int(len(b)), "n_paired": int(len(m)),
        "margin_disagreements": int((m["margin_sc"] != m["margin_fs"]).sum()),
        "mae_sc1_paired": float((m["margin_sc"] - m["mu_sc"]).abs().mean()),
        "mae_fs1_paired": float((m["margin_sc"] - m["mu_fs"]).abs().mean()),
        "acc_sc1_paired": float(((m["mu_sc"] > 0) == (m["margin_sc"] > 0)).mean()),
        "acc_fs1_paired": float(((m["mu_fs"] > 0) == (m["margin_sc"] > 0)).mean()),
        "delta_mae_sc1_minus_fs1": {"mean": mean, "lo": lo, "hi": hi, "share_seasons_sc1_better": share,
                                    "per_season": seasons},
        "unmatched_sc": unmatched(a, in_fs_table),
        "unmatched_fs": unmatched(b, in_sc_table),
        "coverage_by_games_played_min": coverage,
    }


def run(conn) -> dict:
    from jobs.features import build_feature_table, load_bundles, FEATURE_NAMES
    sc_table = cut_dev(build_score_table(load_bdl_bundles(conn)))
    fs_table = cut_dev(build_feature_table(load_bundles(conn)))
    meta = sc_table[["game_id", "season", "season_type"]]
    wf = lambda df, kind, feats=None: walk_forward(df, kind, cfg=CONFIG, ridge_alpha=CONFIG.RIDGE_ALPHA,
                                                    **({"features": feats} if feats else {}))
    preds = {"sc1": wf(sc_table, "ridge", SC1_FEATURES), "sc2": wf(sc_table, "ridge", SC2_FEATURES),
             "const": wf(sc_table, "const"), "elo": wf(sc_table, "elo")}
    preds = {k: in_segment(v, meta) for k, v in preds.items()}
    fs_preds = in_segment(wf(fs_table, "ridge", FEATURE_NAMES), fs_table[["game_id", "season", "season_type"]])
    seg = preds["sc1"]
    return {
        "segment": {**FEATURE_SEGMENT, "season_types": list(SEASON_TYPES),
                    "confirmation_cut_before_walk_forward": f"season <= {LAST_DEV_SEASON}"},
        "params": {"ridge_alpha": CONFIG.RIDGE_ALPHA, "reps": REPS, "seed": SEED, "ci_level": CI_LEVEL,
                   "block_days": BLOCK_DAYS, "min_gain": MIN_GAIN, "season_share": SEASON_SHARE},
        "a_reference_sc1_vs_fs1": pair_reference(preds["sc1"], sc_table, fs_preds, fs_table),
        "b_pd_pair_keep_rule": judge_pd(preds["sc1"], preds["sc2"]),
        "c_baselines": {**{k: summary(v) for k, v in preds.items()},
                        "always_home_accuracy": float((seg["margin"] > 0).mean())},
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m jobs.score_ablation")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    from webui.build_site import connect_readonly
    try:
        conn = connect_readonly()
    except Exception as exc:
        print(f"DB connection failed ({type(exc).__name__})")
        return 2
    try:
        _prepare_session(conn)
        result = run(conn)
    except Exception as exc:
        print(f"failed: {type(exc).__name__}: {_scrub(str(exc))}")
        raise
    finally:
        conn.close()
    text = json.dumps(result, indent=1, default=str, ensure_ascii=False)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
