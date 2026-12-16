"""Stage C gates (margin_sc): pinned constants, each branch, G1b fail-closed, promotion guard,
fixed alpha, activation date. No DB, no network: only recording fakes."""
from __future__ import annotations

import ast
import datetime as dt
import json
from dataclasses import fields
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from jobs import bdl_gates, bdl_model, config, train_sc
from jobs.config import CONFIG, SC_GATES
from tests.sc_fakes import H, LOAD_COLS, RecConn, rows_handler, synthetic_rows

ROOT = Path(__file__).resolve().parents[1]
NOW = dt.datetime(2026, 12, 20, 12, 0, tzinfo=dt.timezone.utc)


# ---------------- pinned constants ----------------
def test_gate_values_pinned():
    assert SC_GATES == {
        "g1a_mae_vs_const": 0.25,
        "g1b_dmae_hi_max": 0.10,
        "g2_brier_vs_elo_max_delta": 0.0,
        "g2_cal_slope": CONFIG.GATE_CAL_SLOPE,
        "g2_cal_intercept_abs": 0.3,
        "g3_bias_abs": CONFIG.GATE_BIAS_ABS,
        "g3_teams": 30,
        "promotion_brier_tol": CONFIG.PROMOTION_BRIER_TOL,
    }
    assert CONFIG.GATE_CAL_SLOPE == (0.7, 1.3) and CONFIG.GATE_BIAS_ABS == 0.5
    assert not any("abs" in k and "mae" in k for k in SC_GATES)        # no absolute MAE (10.5) gate
    assert config.ELO_FALLBACK_G1A == 0.25
    assert config.SC_RIDGE_ALPHA == 10.0 and config.SC_FRESH_DAYS == 8
    assert config.SC_LAST_DEV_SEASON == "2024-25"


class SpyGates(dict):
    def __init__(self, *a):
        super().__init__(*a)
        self.read = set()

    def __getitem__(self, k):
        self.read.add(k)
        return super().__getitem__(k)

    def get(self, k, d=None):
        self.read.add(k)
        return super().get(k, d)


GOOD_SC = {"n": 1500, "mae": 10.6, "bias": 0.1, "win_brier": 0.2171, "cal_slope": 1.08, "cal_intercept": -0.05}
CONST = {"n": 1500, "mae": 11.7}
ELO = {"n": 1500, "mae": 10.62, "bias": 0.0, "win_brier": 0.2178, "cal_slope": 1.0, "cal_intercept": 0.0}


def gate_row(**kw):
    row = {"run_at": NOW - dt.timedelta(days=1), "sc_config_hash": config.SC_CONFIG_HASH,
           "through_date": dt.date(2026, 12, 15), "bdl_max_final_date": dt.date(2026, 12, 19),
           "espn_max_final_date": dt.date(2026, 12, 19), "n_paired": 1000, "mean": 0.05, "lo": 0.0,
           "hi": 0.09, "threshold": 0.10, "pass": True}
    row.update(kw)
    return row


def test_every_gate_constant_is_evaluated():
    spy = SpyGates(SC_GATES)
    bdl_gates.check_gates_sc(GOOD_SC, CONST, ELO, True, gates=spy)
    bdl_gates.g1b_row_verdict(gate_row(), NOW, config.SC_CONFIG_HASH, gates=spy)
    bdl_gates.promotion_verdict(_preds(0), None, gates=spy)
    bdl_gates.check_gates_elo(ELO, CONST, True, gates=spy)
    assert spy.read == set(SC_GATES), set(SC_GATES) - spy.read
    # a failing run still reads every key (no short-circuit that would hide an unevaluated gate)
    spy2 = SpyGates(SC_GATES)
    bdl_gates.check_gates_sc(dict(GOOD_SC, mae=99), CONST, ELO, False, gates=spy2)
    assert spy2.read >= {"g1a_mae_vs_const", "g2_brier_vs_elo_max_delta", "g2_cal_slope",
                         "g2_cal_intercept_abs", "g3_bias_abs", "g3_teams"}


def test_config_hash_unchanged():
    assert config.CONFIG_HASH == "00c53d1984b2"
    assert not [f.name for f in fields(config.Config) if f.name.startswith(("SC_", "ELO_MODEL"))]
    assert config.SC_CONFIG_HASH == config.sc_config_hash() and len(config.SC_CONFIG_HASH) == 12
    from jobs.score_features import SC1_FEATURES
    assert list(config.SC_FEATURES) == SC1_FEATURES


def test_sc_config_hash_depends_on_gates_and_alpha(monkeypatch):
    base = config.sc_config_hash()
    monkeypatch.setattr(config, "SC_RIDGE_ALPHA", 3.0)
    assert config.sc_config_hash() != base
    monkeypatch.setattr(config, "SC_RIDGE_ALPHA", 10.0)
    monkeypatch.setitem(config.SC_GATES, "g1a_mae_vs_const", 0.2)
    assert config.sc_config_hash() != base


# ---------------- gate branches ----------------
@pytest.mark.parametrize("patch,prefix", [
    ({"mae": 11.5}, "G1a"),
    ({"win_brier": 0.2200}, "G2-brier"),
    ({"cal_slope": 1.31}, "G2-slope"),
    ({"cal_slope": 0.69}, "G2-slope"),
    ({"cal_intercept": 0.31}, "G2-intercept"),
    ({"cal_intercept": -0.31}, "G2-intercept"),
    ({"bias": 0.51}, "G3-bias"),
    ({"bias": -0.51}, "G3-bias"),
])
def test_check_gates_sc_each_branch(patch, prefix):
    ok, reasons = bdl_gates.check_gates_sc(dict(GOOD_SC, **patch), CONST, ELO, True)
    assert not ok and len(reasons) == 1 and reasons[0].startswith(prefix), reasons


def test_check_gates_sc_teams_and_pass():
    assert bdl_gates.check_gates_sc(GOOD_SC, CONST, ELO, True) == (True, [])
    ok, reasons = bdl_gates.check_gates_sc(GOOD_SC, CONST, ELO, False)
    assert not ok and len(reasons) == 1 and reasons[0].startswith("G3-teams")


def test_check_gates_sc_boundaries_are_inclusive():
    ok, _ = bdl_gates.check_gates_sc(dict(GOOD_SC, mae=11.45, win_brier=0.2178, cal_slope=1.3,
                                          cal_intercept=0.3, bias=0.5), CONST, ELO, True)
    assert ok


def test_elo_gates_g1a_and_g3_only():
    ok, r = bdl_gates.check_gates_elo(dict(ELO, mae=10.0, bias=0.0), CONST, True)
    assert ok and r == []
    ok, r = bdl_gates.check_gates_elo(dict(ELO, mae=11.6, bias=0.0), CONST, True)
    assert not ok and r[0].startswith("G1a")
    ok, r = bdl_gates.check_gates_elo(dict(ELO, mae=10.0, bias=0.9, cal_slope=9.0), CONST, True)
    assert not ok and len(r) == 1 and r[0].startswith("G3-bias")        # calibration is not gated for Elo


def test_win_metrics_match_score_ablation():
    from jobs import score_ablation
    rng = np.random.default_rng(1)
    n = 600
    mu = rng.normal(3, 5, n)
    preds = pd.DataFrame({"game_id": [f"g{i}" for i in range(n)], "margin": mu + rng.normal(0, 11, n),
                          "mu": mu, "sigma": np.full(n, 11.5)})
    ours, theirs = bdl_gates.win_metrics(preds), score_ablation.summary(preds)
    for k in ("n", "mae", "win_brier", "cal_slope", "cal_intercept", "winner_accuracy"):
        assert ours[k] == pytest.approx(theirs[k], abs=1e-9), k
    assert ours["bias"] == pytest.approx((preds["margin"] - preds["mu"]).mean(), abs=1e-9)


# ---------------- fixed alpha ----------------
@lru_cache(maxsize=1)
def _rows():
    return synthetic_rows()


def make_conn(*, finished=True, decision="margin_sc", gate=None, active=None, rows=None, extra=()):
    rows = _rows() if rows is None else rows
    result = {"decision": decision} if decision else None
    oneshot = [(NOW, result)] if finished else [(None, None)]
    handlers = list(extra) + [
        H("FROM public.bdl_oneshot", oneshot, ["finished_at", "result"]),
        H("FROM public.bdl_games", rows_handler(rows), LOAD_COLS),
        H("FROM public.bdl_gate_checks", [tuple(gate.values())] if gate else [], list(gate) if gate else None),
        H("SELECT count(*) FROM public.bdl_model_registry", [(0,)]),
        H("FROM public.bdl_model_registry", [active] if active else [], ACTIVE_COLS if active else None),
    ]
    return RecConn(handlers)


ACTIVE_COLS = ["model_name", "model_version", "metrics", "is_active"]


def test_alpha_fixed_not_tuned(monkeypatch):
    import jobs.evaluate as ev
    seen = []
    real = ev.walk_forward

    def spy(df, kind, **kw):
        seen.append((kind, kw.get("ridge_alpha")))
        return real(df, kind, **kw)

    monkeypatch.setattr(train_sc, "walk_forward", spy)
    conn = make_conn(finished=False, decision=None)
    out = train_sc.run(conn, dry_run=True, now=NOW, echo=lambda *a: None)
    assert out["status"] == "dry_run"
    assert seen and {a for k, a in seen if k != "const"} == {10.0}
    src = (ROOT / "jobs" / "train_sc.py").read_text()
    tree = ast.parse(src)
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert "jobs.train" not in imported and "tune_hyperparams" not in src.replace("tune_hyperparams`", "")
    assert "RIDGE_ALPHA_GRID" not in src


# ---------------- G1b fail closed ----------------
@pytest.mark.parametrize("patch,needle", [
    ({"pass": False}, "pass"),
    ({"sc_config_hash": "deadbeef0000"}, "sc_config_hash"),
    ({"run_at": NOW - dt.timedelta(days=9)}, "run_at"),
    ({"espn_max_final_date": dt.date(2026, 12, 10)}, "espn_max_final_date"),
    ({"through_date": dt.date(2026, 12, 10)}, "through_date"),
    ({"threshold": 0.2}, "threshold"),
    ({"hi": 0.11}, "hi"),
])
def test_g1b_row_verdict_fails_closed(patch, needle):
    ok, reasons = bdl_gates.g1b_row_verdict(gate_row(**patch), NOW, config.SC_CONFIG_HASH)
    assert not ok and any(needle in r for r in reasons), reasons


def test_g1b_no_row_and_fresh_pass():
    ok, reasons = bdl_gates.g1b_row_verdict(None, NOW, config.SC_CONFIG_HASH)
    assert not ok and "no bdl_gate_checks row" in reasons[0]
    assert bdl_gates.g1b_row_verdict(gate_row(), NOW, config.SC_CONFIG_HASH) == (True, [])


def _gate_dict(**kw):
    return gate_row(**kw)


def _active(version="2026.12.20-r1", through="2026-12-01"):
    return ("margin_sc", version, {"eval_through_date": through, "n": 1, "win_brier": 0.2, "eval_set_hash": "x"}, True)


@pytest.mark.parametrize("gate_patch", [
    None, {"pass": False}, {"sc_config_hash": "deadbeef0000"}, {"run_at": NOW - dt.timedelta(days=9)},
    {"espn_max_final_date": dt.date(2026, 12, 1)}, {"through_date": dt.date(2026, 12, 1)}])
def test_train_sc_g1b_fail_closed_active_unchanged(monkeypatch, gate_patch):
    monkeypatch.setattr(train_sc, "check_gates_sc", lambda *a, **k: (True, []))
    gate = None if gate_patch is None else _gate_dict(**gate_patch)
    conn = make_conn(gate=gate)
    out = train_sc.run(conn, model="margin_sc", activate=True, now=NOW, echo=lambda *a: None)
    assert out["status"] == "saved_inactive" and not out["promote"]
    assert any(r.startswith("G1b") for r in out["reasons"])
    assert not any("is_active = TRUE" in s for s in conn.sqls())          # nothing activated
    assert not any("is_active = FALSE" in s for s in conn.sqls())         # active version untouched


def test_train_sc_fresh_pass_promotes(monkeypatch):
    monkeypatch.setattr(train_sc, "check_gates_sc", lambda *a, **k: (True, []))
    conn = make_conn(gate=_gate_dict())
    out = train_sc.run(conn, model="margin_sc", activate=True, now=NOW, echo=lambda *a: None)
    assert out["status"] == "activated" and out["promote"], out
    assert any("is_active = TRUE" in s for s in conn.sqls())


def test_train_sc_never_selects_espn_tables(monkeypatch):
    monkeypatch.setattr(train_sc, "check_gates_sc", lambda *a, **k: (True, []))
    conn = make_conn(gate=_gate_dict())
    train_sc.run(conn, model="margin_sc", activate=True, now=NOW, echo=lambda *a: None)
    import re
    for s in conn.sqls():
        for t in re.findall(r"(?:FROM|JOIN|INTO|UPDATE)\s+(?:public\.)?([a-z_0-9]+)", s):
            assert t.startswith("bdl_"), s
    src = (ROOT / "jobs" / "train_sc.py").read_text()
    for word in ("games_v2", "model_registry_v2", "team_game_stats", "load_bundles"):
        assert word not in src


# ---------------- decision enforcement / state ----------------
def test_train_sc_refuses_decision_none_and_wrong_model(monkeypatch):
    monkeypatch.setattr(train_sc, "check_gates_sc", lambda *a, **k: (True, []))
    c1 = make_conn(decision="none", gate=_gate_dict())
    assert train_sc.run(c1, model="margin_sc", now=NOW, echo=lambda *a: None)["status"] == "refused"
    c2 = make_conn(decision="margin_elo", gate=_gate_dict())
    out = train_sc.run(c2, model="margin_sc", now=NOW, echo=lambda *a: None)
    assert out["status"] == "refused" and "decision" in out["reasons"][0]
    for c in (c1, c2):
        assert not any(s.startswith("INSERT") for s in c.sqls())


def test_train_sc_before_confirmation_never_writes():
    conn = make_conn(finished=False, decision=None)
    out = train_sc.run(conn, model="margin_sc", activate=True, now=NOW, echo=lambda *a: None)
    assert out["status"] == "dry_run"
    assert not any(s.startswith(("INSERT", "UPDATE", "DELETE")) for s in conn.sqls())


def test_activate_requires_trained_through_confirm_date(monkeypatch):
    monkeypatch.setattr(train_sc, "check_gates_sc", lambda *a, **k: (True, []))
    short = synthetic_rows(seasons=[("2023-24", dt.date(2023, 10, 24), 100), ("2024-25", dt.date(2024, 10, 22), 100),
                                    ("2025-26", dt.date(2025, 10, 21), 100), ("2026-27", dt.date(2026, 10, 22), 30)])
    assert max(r["game_date_et"] for r in short) < config.SC_CONFIRM_THROUGH
    conn = make_conn(gate=_gate_dict(), rows=short)
    out = train_sc.run(conn, model="margin_sc", activate=True, now=NOW, echo=lambda *a: None)
    assert out["status"] == "refused" and "trained_through" in out["reasons"][0]
    assert not any(s.startswith(("INSERT", "UPDATE")) for s in conn.sqls())


def test_other_flows_cut_to_dev_until_confirmed(monkeypatch):
    import jobs.backtest_bdl as bt
    import jobs.g1b_check as g1
    seen = {}

    def mk(name):
        def spy(df, kind, **kw):
            seen.setdefault(name, []).append(df["season"].max())
            return pd.DataFrame()
        return spy

    monkeypatch.setattr(train_sc, "walk_forward", mk("train_sc"))
    monkeypatch.setattr(bt, "walk_forward", mk("backtest"))
    monkeypatch.setattr(g1, "walk_forward", mk("g1b"))
    train_sc.run(make_conn(finished=False, decision=None), dry_run=True, now=NOW, echo=lambda *a: None)
    bt.run(make_conn(finished=False, decision=None), echo=lambda *a: None)
    fs_fake = pd.DataFrame({"season": ["2023-24", "2025-26", "2026-27"], "game_id": ["a", "b", "c"]})
    monkeypatch.setattr(g1, "load_fs1_table", lambda conn: fs_fake.copy())
    with pytest.raises(ValueError):
        g1.compute(make_conn(finished=False, decision=None), now=NOW)
    for name, seasons in seen.items():
        assert seasons and all(s <= "2024-25" for s in seasons), (name, seasons)
    assert set(seen) >= {"train_sc", "backtest", "g1b"}


# ---------------- promotion guard ----------------
def _preds(offset, n=120, end="2026-12-10"):
    rng = np.random.default_rng(3)
    dates = pd.date_range(end=end, periods=n).date
    mu = rng.normal(3, 4, n)
    return pd.DataFrame({"game_id": [f"bdl:{i}" for i in range(n)], "date": dates,
                         "margin": mu + rng.normal(0, 11, n) + offset, "mu": mu, "sigma": np.full(n, 11.5)})


def _active_metrics(preds, delta=0.0, **kw):
    s = bdl_gates.eval_summary(preds)
    m = dict(s, win_brier=s["win_brier"] - delta)
    m.update(kw)
    return m


def _live_with_brier(cand, through, target_gap):
    """Live rows whose Brier on the new games is the candidate's Brier minus `target_gap` (active better when > 0)."""
    new = cand[cand["date"] > through]
    rows = []
    for g, m, s, mu in zip(new["game_id"], new["margin"], new["sigma"], new["mu"]):
        y = 1.0 if m > 0 else 0.0
        c = float(bdl_gates.margin_to_win_prob(mu, s))
        # the active probability is shifted toward the outcome by k (found by bisection below)
        rows.append((g, m, c, y))
    lo, hi = 0.0, 0.5
    cb = sum((c - y) ** 2 for _g, _m, c, y in rows) / len(rows)
    for _ in range(60):
        k = (lo + hi) / 2
        ab = sum((min(max(c + k * (y - c), 0), 1) - y) ** 2 for _g, _m, c, y in rows) / len(rows)
        if cb - ab < target_gap:
            lo = k
        else:
            hi = k
    k = (lo + hi) / 2
    return [{"bdl_id": int(g.split(":")[1]), "p_home_win": min(max(c + k * (y - c), 0), 1), "margin": m}
            for g, m, c, y in rows]


def _cand_brier(cand, through):
    new = cand[cand["date"] > through]
    return bdl_gates.eval_summary(new)["win_brier"]


def _setup(n_total=320, n_old=100):
    cand = _preds(0, n=n_total, end="2026-12-10")
    through = cand["date"].iloc[n_old - 1]
    act = _active_metrics(cand[cand["date"] <= through])
    return cand, through, act


def test_promotion_guard_new_segment_vs_active_live_brier():
    cand, through, act = _setup()                       # 220 new games >= 200
    assert (cand["date"] > through).sum() == 220
    # tolerance boundary: candidate worse than the active LIVE brier by 0.0019 -> allowed, by 0.0021 -> blocked
    for worse, ok in ((0.0019, True), (0.0021, False), (0.0, True)):
        live = _live_with_brier(cand, through, worse)
        chk = bdl_gates.promotion_check(cand, act, live)
        assert chk["ok"] is ok, (worse, chk)
        assert abs((chk["cand_brier"] - chk["active_brier"]) - worse) < 2e-4
        if not ok:
            assert "promotion" in chk["reason"]
    ok, reason = bdl_gates.promotion_verdict(cand, act, _live_with_brier(cand, through, 0.0021))
    assert not ok and "promotion" in reason


def test_promotion_guard_insufficient_new_games_passes_with_reason():
    cand, through, act = _setup(n_total=250)            # 150 new games
    live = _live_with_brier(cand, through, 0.05)        # even a much better live model: not judged
    chk = bdl_gates.promotion_check(cand, act, live)
    assert chk["ok"] and chk["mode"] == "insufficient_new_games" and chk["n_new"] == 150
    assert "insufficient new games" in chk["reason"]
    # only games with a live-scored prediction count: 220 new games but only 199 live rows -> insufficient
    cand, through, act = _setup()
    chk = bdl_gates.promotion_check(cand, act, _live_with_brier(cand, through, 0.05)[:199])
    assert chk["mode"] == "insufficient_new_games" and chk["n_new"] == 199 and chk["ok"]
    chk = bdl_gates.promotion_check(cand, act, _live_with_brier(cand, through, 0.0)[:200])
    assert chk["mode"] == "compared" and chk["n_new"] == 200
    # no live rows at all (e.g. the view is missing in a dry run)
    assert bdl_gates.promotion_check(cand, act, None)["mode"] == "insufficient_new_games"
    assert bdl_gates.PROMOTION_MIN_NEW == 200


def test_promotion_old_segment_is_not_compared_vacuous_check_removed():
    """The old-set Brier is identical by construction for an expanding window, so it must play no role: a
    candidate whose NEW games are good passes even if the active version stored a (hand-edited) better old Brier."""
    cand, through, act = _setup()
    act = dict(act, win_brier=0.01)                      # absurd stored old-segment Brier
    chk = bdl_gates.promotion_check(cand, act, _live_with_brier(cand, through, 0.0))
    assert chk["ok"] and chk["mode"] == "compared"


def test_promotion_eval_set_hash_detects_config_or_code_change():
    cand, through, act = _setup()
    changed = cand.copy()
    changed.loc[changed.index[5], "game_id"] = "bdl:99999"
    ok, reason = bdl_gates.promotion_verdict(changed, act, _live_with_brier(cand, through, 0.0))
    assert not ok and "eval set" in reason
    ok, reason = bdl_gates.promotion_verdict(changed, act, None, rebaseline=True)
    assert ok and "rebaseline" in reason
    assert bdl_gates.promotion_verdict(cand, None)[0]
    ok, reason = bdl_gates.promotion_verdict(cand, {"win_brier": 0.2})
    assert not ok and "eval set" in reason


def test_train_sc_records_promotion_detail_and_reads_live_view(monkeypatch):
    monkeypatch.setattr(train_sc, "check_gates_sc", lambda *a, **k: (True, []))
    seen = {}
    real = train_sc.promotion_check

    def spy(cand, active, live, **kw):
        seen["live"] = live
        out = real(cand, active, live, **kw)
        seen["out"] = out
        return out

    monkeypatch.setattr(train_sc, "promotion_check", spy)
    live_h = H("FROM public.bdl_v_live_record", [(1, 0.6, 5)], ["bdl_id", "p_home_win", "margin"])
    # the active row carries no eval hash -> mismatch, fail closed; what matters here is the wiring
    conn = make_conn(gate=_gate_dict(), active=_active(), extra=[live_h])
    train_sc.run(conn, model="margin_sc", activate=True, now=NOW, echo=lambda *a: None)
    assert seen["live"] == [{"bdl_id": 1, "p_home_win": 0.6, "margin": 5}]
    sql = [s for s in conn.sqls() if "bdl_v_live_record" in s][0]
    assert "model_version = %s" in sql and "game_date_et > %s" in sql and "NOT score_suspect" in sql
    saved = [p for s, p in conn.calls if s.startswith("INSERT INTO public.bdl_model_registry")][0]
    assert "promotion_detail" in saved[-1]


def test_eval_set_hash_is_order_independent():
    assert bdl_gates.eval_set_hash(["b", "a", "c"]) == bdl_gates.eval_set_hash(["c", "b", "a"])
    assert bdl_gates.eval_set_hash(["a"]) != bdl_gates.eval_set_hash(["b"])
