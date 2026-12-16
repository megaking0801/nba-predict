"""Serving side of margin_sc: upcoming-game features (no leakage, train/serve parity, postponed games),
predict_bdl writes, run_public gating. Fakes only."""
from __future__ import annotations

import ast
import datetime as dt
import re
from functools import lru_cache
from pathlib import Path

import pandas as pd
import pytest

from jobs import bdl_model, config, predict_bdl, run_public, score_features
from jobs.model import fit_ridge, serialize
from jobs.score_features import (SC1_FEATURES, ScoreFeatureBuilder, build_score_table, bundles_from_rows,
                                 replay_and_emit_upcoming)
from tests.sc_fakes import (H, LOAD_COLS, RecConn, UPCOMING_COLS, rows_handler, synthetic_rows,
                            team_list, upcoming_handler, upcoming_row)

ROOT = Path(__file__).resolve().parents[1]
UTC = dt.timezone.utc
TODAY = dt.date(2026, 12, 16)
NOW = dt.datetime(2026, 12, 16, 15, 0, tzinfo=UTC)
FUTURE = dt.datetime(2026, 12, 17, 0, 30, tzinfo=UTC)
T = team_list()


@lru_cache(maxsize=1)
def _finals():
    return synthetic_rows(seasons=[("2025-26", dt.date(2025, 10, 21), 30), ("2026-27", dt.date(2026, 10, 22), 55)])


def finals():
    return [dict(r) for r in _finals()]


def sched(i, date, h, a, tipoff=FUTURE, **kw):
    return upcoming_row(i, date, T[h], T[a], tipoff=tipoff, **kw)


def key(r):
    return (r["game_date_et"], r["bdl_id"])


def placeholder_bundle(r):
    return {"game_id": f"bdl:{r['bdl_id']}", "season": r["season"], "season_type": r["season_type"],
            "date": r["game_date_et"], "home_abbr": r["home_abbr"], "away_abbr": r["away_abbr"],
            "margin": None, "neutral_site": False, "is_cup_final": r["is_cup_final"],
            "team_stats": {}, "player_stats": []}


def reference(final_rows, upcoming, target):
    """Independent re-implementation: prior games (finals + placeholders) sorted by (date, id)."""
    items = [(r, False) for r in final_rows] + [(r, True) for r in upcoming if r["game_date_et"] >= TODAY]
    prior = sorted([i for i in items if key(i[0]) < key(target)], key=lambda i: key(i[0]))
    b = ScoreFeatureBuilder()
    for r, is_ph in prior:
        b.update(placeholder_bundle(r) if is_ph else bundles_from_rows([r])[0])
    b.begin_season(target["season"])
    f = b.emit(target["home_abbr"], target["away_abbr"], target["game_date_et"])
    return {k: f[k] for k in SC1_FEATURES}


def by_id(preds):
    return {p["bdl_id"]: p for p in preds}


# ---------------- features ----------------
def test_no_leakage_prediction_rows():
    f = finals()
    up = [sched(90001, TODAY, 0, 1), sched(90002, TODAY, 2, 3), sched(90003, dt.date(2026, 12, 17), 0, 2),
          sched(90004, dt.date(2026, 12, 17), 1, 3)]
    later = {"bdl_id": 90020, "season": "2026-27", "season_type": "regular", "game_date_et": dt.date(2026, 12, 18),
             "home_abbr": T[0], "away_abbr": T[5], "margin": 5, "home_score": 105, "away_score": 100,
             "score_suspect": False, "is_cup_final": False}
    preds, skipped = replay_and_emit_upcoming(f + [later], up, NOW, TODAY)
    assert not skipped and len(preds) == 4
    for t in up:
        assert by_id(preds)[t["bdl_id"]]["features"] == reference(f + [later], up, t)
    # scramble everything that comes AFTER each target: the rows must not change
    later2 = dict(later, margin=-30, home_score=80, away_score=110)
    preds2, _ = replay_and_emit_upcoming(f + [later2], up, NOW, TODAY)
    assert [p["features"] for p in preds2] == [p["features"] for p in preds]


def test_serve_train_parity():
    f = finals()
    x = {"bdl_id": 90001, "season": "2026-27", "season_type": "regular", "game_date_et": TODAY,
         "home_abbr": T[0], "away_abbr": T[1], "margin": 7, "home_score": 107, "away_score": 100,
         "score_suspect": False, "is_cup_final": False}
    table = build_score_table(bundles_from_rows(f + [x])).set_index("game_id")
    preds, _ = replay_and_emit_upcoming(f, [sched(90001, TODAY, 0, 1)], NOW, TODAY)
    row = table.loc["bdl:90001"]
    p = preds[0]
    assert {k: row[k] for k in SC1_FEATURES} == p["features"]
    assert row["games_played_min"] == p["games_played_min"]


def test_placeholder_ordering():
    f = finals()
    d17 = dt.date(2026, 12, 17)
    p1 = sched(90001, TODAY, 0, 1)
    p2 = sched(90002, TODAY, 6, 7)
    f2 = {"bdl_id": 90003, "season": "2026-27", "season_type": "regular", "game_date_et": TODAY,
          "home_abbr": T[4], "away_abbr": T[5], "margin": 9, "home_score": 109, "away_score": 100,
          "score_suspect": False, "is_cup_final": False}
    target = sched(90005, d17, 0, 6)
    target2 = sched(90006, d17, 4, 2)
    preds, skipped = replay_and_emit_upcoming(f + [f2], [p1, p2, target, target2], NOW, TODAY)
    assert not skipped
    got = by_id(preds)
    assert got[90005]["features"] == reference(f + [f2], [p1, p2, target, target2], target)
    assert got[90006]["features"] == reference(f + [f2], [p1, p2, target, target2], target2)
    assert got[90005]["features"]["home_b2b"] == 1.0 and got[90005]["features"]["away_b2b"] == 1.0
    # same sequence as a training table where the placeholder games HAD results: only elo_diff differs
    played = [dict(f2)] + [{"bdl_id": r["bdl_id"], "season": "2026-27", "season_type": "regular",
                            "game_date_et": r["game_date_et"], "home_abbr": r["home_abbr"],
                            "away_abbr": r["away_abbr"], "margin": 4, "home_score": 104, "away_score": 100,
                            "score_suspect": False, "is_cup_final": False} for r in (p1, p2)]
    played.append({"bdl_id": 90005, "season": "2026-27", "season_type": "regular", "game_date_et": d17,
                   "home_abbr": T[0], "away_abbr": T[6], "margin": 3, "home_score": 103, "away_score": 100,
                   "score_suspect": False, "is_cup_final": False})
    table = build_score_table(bundles_from_rows(sorted(f + played, key=key))).set_index("game_id")
    row = table.loc["bdl:90005"]
    for k in SC1_FEATURES:
        if k != "elo_diff":
            assert row[k] == got[90005]["features"][k], k
    assert row["games_played_min"] == got[90005]["games_played_min"]
    assert row["elo_diff"] != got[90005]["features"]["elo_diff"]          # the missing results are not invented


def test_postponed_game_skips_team():
    f = finals()
    stale = sched(80001, dt.date(2026, 12, 12), 0, 8, tipoff=dt.datetime(2026, 12, 12, 23, 0, tzinfo=UTC))
    t1, t2 = sched(90001, TODAY, 0, 1), sched(90002, TODAY, 2, 3)
    preds, skipped = replay_and_emit_upcoming(f, [stale, t1, t2], NOW, TODAY)
    assert [p["bdl_id"] for p in preds] == [90002]
    assert [s["bdl_id"] for s in skipped] == [90001] and "stale" in skipped[0]["reason"]
    assert str(80001) in skipped[0]["reason"]
    # the other team of the stale game (T[8]) is blocked too
    t3 = sched(90003, TODAY, 8, 9)
    preds, skipped = replay_and_emit_upcoming(f, [stale, t3], NOW, TODAY)
    assert not preds and skipped[0]["bdl_id"] == 90003
    # rescheduled into the future: it is a placeholder after t1, predictions resume with correct features
    moved = dict(stale, game_date_et=dt.date(2026, 12, 17), tipoff_utc=FUTURE + dt.timedelta(days=1))   # a reschedule moves tipoff too
    preds, skipped = replay_and_emit_upcoming(f, [moved, t1, t2], NOW, TODAY)
    assert not skipped and by_id(preds)[90001]["features"] == reference(f, [moved, t1, t2], t1)
    assert by_id(preds)[90001]["features"] == reference(f, [], t1)        # moved game is after t1: no effect


def test_stale_game_of_an_older_season_does_not_block():
    f = finals()
    old = sched(80001, dt.date(2026, 6, 1), 0, 8, season="2025-26")
    preds, skipped = replay_and_emit_upcoming(f, [old, sched(90001, TODAY, 0, 1)], NOW, TODAY)
    assert not skipped and len(preds) == 1


def test_only_future_scheduled_targets():
    f = finals()
    live = sched(91001, TODAY, 0, 1, status="live", tipoff=NOW - dt.timedelta(hours=1))
    started = sched(91002, TODAY, 2, 3, tipoff=NOW - dt.timedelta(minutes=5))
    future = sched(91003, TODAY, 4, 5)
    null_tip = sched(91004, dt.date(2026, 12, 17), 6, 7, tipoff=None)
    preds, skipped = replay_and_emit_upcoming(f, [live, started, future, null_tip], NOW, TODAY)
    assert sorted(p["bdl_id"] for p in preds) == [91003, 91004] and not skipped


def test_opening_night_season_reset():
    f = synthetic_rows(seasons=[("2025-26", dt.date(2025, 10, 21), 40)])
    opener_day = dt.date(2026, 10, 22)
    t = sched(95001, opener_day, 0, 1, season="2026-27", tipoff=dt.datetime(2026, 10, 22, 23, 0, tzinfo=UTC))
    preds, _ = replay_and_emit_upcoming(f, [t], dt.datetime(2026, 10, 22, 12, 0, tzinfo=UTC), opener_day)
    p = preds[0]
    assert p["games_played_min"] == 0 and p["features"]["rest_diff"] == 0.0 and not p["eligible"]
    assert p["features"]["home_b2b"] == 0.0 and p["features"]["away_b2b"] == 0.0


def test_eligible_follows_training_warmup():
    f = finals()
    preds, _ = replay_and_emit_upcoming(f, [sched(90001, TODAY, 0, 1)], NOW, TODAY)
    assert preds[0]["games_played_min"] >= config.CONFIG.MIN_GP_OTHER_SEASONS and preds[0]["eligible"]


def test_upcoming_sql_reads_only_bdl_games():
    sql = " ".join(score_features.UPCOMING_SQL.split())
    assert re.findall(r"(?:FROM|JOIN)\s+([\w.]+)", sql) == ["public.bdl_games"]
    for col in ("tipoff_utc", "status", "bdl_id", "is_cup_final"):
        assert col in sql
    assert "status <> 'final'" in sql


# ---------------- predict_bdl ----------------
@lru_cache(maxsize=1)
def _serving_payload():
    tbl = build_score_table(bundles_from_rows(finals()))
    el = tbl[tbl["eligible"]]
    model = fit_ridge(el[SC1_FEATURES].values, el["margin"].values, alpha=10.0)
    return serialize(bdl_model.build_payload(model, SC1_FEATURES, 11.8, "ridge", dt.date(2026, 12, 15), {}))


REG_COLS = ["model_name", "model_version", "config_hash", "payload_base64", "metrics"]


def pred_conn(upcoming, *, active=True, finals_rows=None):
    reg = [("margin_sc", "2026.12.16-r1", config.SC_CONFIG_HASH, _serving_payload(), {})] if active else []
    return RecConn([
        H("FROM public.bdl_model_registry", reg, REG_COLS),
        H("status <> 'final'", upcoming_handler(upcoming), UPCOMING_COLS),
        H("status = 'final'", rows_handler(finals_rows if finals_rows is not None else finals()), LOAD_COLS),
    ])


def inserts(conn):
    return [(s, p) for s, p in conn.calls if s.startswith("INSERT INTO public.bdl_predictions")]


def test_predict_writes_one_row_per_target_with_hash_and_paper():
    up = [sched(90001, TODAY, 0, 1), sched(90002, TODAY, 2, 3, tipoff=None)]
    conn = pred_conn(up)
    out = predict_bdl.predict(conn, now_utc=NOW)
    ins = inserts(conn)
    assert out["written"] == 2 and len(ins) == 2
    sql, params = ins[0]
    assert "ON CONFLICT (bdl_id, model_version, pred_day_et, features_hash) DO NOTHING" in sql
    cols = re.search(r"\(([^)]*)\) VALUES", sql).group(1).replace("\n", "").split(",")
    row = dict(zip([c.strip() for c in cols], params))
    assert row["is_paper"] is True and row["pred_day_et"] == TODAY and row["model_name"] == "margin_sc"
    assert 0 < row["p_home_win"] < 1 and len(row["features_hash"]) == 64
    assert conn.commits >= 1
    assert {p[0] for _, p in ins} == {90001, 90002}                    # tipoff NULL is written (not counted by the view)


def test_same_day_rerun_idempotent_but_changed_features_append():
    up = [sched(90001, TODAY, 0, 1), sched(90002, TODAY, 2, 3)]

    def keys(finals_rows=None):
        conn = pred_conn(up, finals_rows=finals_rows)
        predict_bdl.predict(conn, now_utc=NOW)
        out = []
        for sql, params in inserts(conn):
            cols = [c.strip() for c in re.search(r"\(([^)]*)\) VALUES", sql).group(1).split(",")]
            r = dict(zip(cols, params))
            out.append((r["bdl_id"], r["model_version"], r["pred_day_et"], r["features_hash"]))
        return set(out)

    a, b = keys(), keys()
    assert a == b and len(a) == 2                                    # same inputs -> same unique key -> DO NOTHING
    changed = finals()
    last = max((r for r in changed if T[0] in (r["home_abbr"], r["away_abbr"])), key=key)
    last["margin"] += 11                                             # a score correction for a target team
    c = keys(changed)
    assert len(c - a) >= 1 and len(c & a) >= 1                       # new row for the changed one, other untouched


def test_decision_none_or_no_active_model_writes_nothing():
    conn = pred_conn([sched(90001, TODAY, 0, 1)], active=False)
    out = predict_bdl.predict(conn, now_utc=NOW)
    assert out["written"] == 0 and not inserts(conn)


def test_stale_state_games_are_logged_not_written(capsys):
    stale = sched(80001, dt.date(2026, 12, 12), 0, 8)
    conn = pred_conn([stale, sched(90001, TODAY, 0, 1), sched(90002, TODAY, 2, 3)])
    out = predict_bdl.predict(conn, now_utc=NOW)
    assert out["written"] == 1 and [s["bdl_id"] for s in out["skipped"]] == [90001]
    assert "90001" in capsys.readouterr().out


def test_paper_default_true():
    assert bdl_model.bdl_is_paper(environ={}) is True
    assert bdl_model.bdl_is_paper(environ={"PAPER_MODE": "1"}) is True
    assert bdl_model.bdl_is_paper(environ={"PAPER_MODE": "0"}) is False
    assert bdl_model.bdl_is_paper(environ={"PAPER_MODE": "false"}) is True      # only "0" turns paper off


# ---------------- run_public ----------------
def test_run_public_skips_predict_if_ingest_failed_or_stale():
    calls = []
    ok = lambda name: (lambda: calls.append(name))

    def boom():
        calls.append("ingest")
        raise RuntimeError("bdl down")

    fresh = lambda: NOW - dt.timedelta(hours=1)
    stale = lambda: NOW - dt.timedelta(hours=7)
    assert run_public.run(ingest=boom, settle=ok("settle"), predict=ok("predict"), latest_fetch=fresh, now=NOW) == 1
    assert calls == ["ingest", "settle"]
    calls.clear()
    assert run_public.run(ingest=ok("ingest"), settle=ok("settle"), predict=ok("predict"), latest_fetch=stale, now=NOW) == 1
    assert calls == ["ingest", "settle"]
    calls.clear()
    assert run_public.run(ingest=ok("ingest"), settle=ok("settle"), predict=ok("predict"), latest_fetch=lambda: None, now=NOW) == 1
    assert "predict" not in calls
    calls.clear()
    assert run_public.run(ingest=ok("ingest"), settle=ok("settle"), predict=ok("predict"), latest_fetch=fresh, now=NOW) == 0
    assert calls == ["ingest", "settle", "predict"]


def test_run_public_steps_are_independent():
    calls = []

    def bad_settle():
        calls.append("settle")
        raise RuntimeError("x")

    code = run_public.run(ingest=lambda: calls.append("ingest"), settle=bad_settle,
                          predict=lambda: calls.append("predict"), latest_fetch=lambda: NOW, now=NOW)
    assert code == 1 and calls == ["ingest", "settle", "predict"]


def test_run_public_has_no_training_or_research_steps():
    tree = ast.parse((ROOT / "jobs" / "run_public.py").read_text())
    mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    for bad in ("jobs.train_sc", "jobs.sc_confirm", "jobs.backtest_bdl", "jobs.g1b_check", "jobs.train",
                "jobs.run_daily"):
        assert bad not in mods


# ---------------- review fixes B / C ----------------
D17 = dt.date(2026, 12, 17)


def _final_row(i, date, h, a, margin=4):
    return {"bdl_id": i, "season": "2026-27", "season_type": "regular", "game_date_et": date,
            "home_abbr": T[h], "away_abbr": T[a], "margin": margin, "home_score": 100 + margin,
            "away_score": 100, "score_suspect": False, "is_cup_final": False}


@pytest.mark.parametrize("raw", ["Postponed", "POSTPONED", "Canceled", "cancelled", "Suspended - rain"])
@pytest.mark.parametrize("status", ["live", "scheduled"])
def test_postponed_today_is_not_a_placeholder_train_serve_parity(raw, status):
    f = finals()
    # BOS-NYK (T0, T1) postponed today; LAL (T2) hosts BOS (T0) tomorrow. T0/T1/T2 did not play on TODAY.
    assert not any(r["game_date_et"] == TODAY for r in f)
    off = sched(90001, TODAY, 0, 1, status=status, tipoff=None, status_raw=raw)
    target = sched(90002, D17, 2, 0)
    preds, skipped = replay_and_emit_upcoming(f, [off, target], NOW, TODAY)
    assert not skipped and [p["bdl_id"] for p in preds] == [90002]    # the postponed game is not a target either
    got = preds[0]
    assert got["features"]["away_b2b"] == 0.0
    # what the training row will see once it is played: the postponed game is simply not in the sequence
    table = build_score_table(bundles_from_rows(f + [_final_row(90002, D17, 2, 0)])).set_index("game_id")
    row = table.loc["bdl:90002"]
    assert {k: row[k] for k in SC1_FEATURES} == got["features"]
    assert row["games_played_min"] == got["games_played_min"]


def test_in_progress_game_today_still_counts_for_tomorrow():
    f = finals()
    live = sched(90001, TODAY, 0, 1, status="live", tipoff=NOW - dt.timedelta(hours=1), status_raw="Q3 4:12")
    preds, skipped = replay_and_emit_upcoming(f, [live, sched(90002, D17, 2, 0)], NOW, TODAY)
    assert not skipped and preds[0]["features"]["away_b2b"] == 1.0


def test_scheduled_long_past_tipoff_is_not_a_placeholder_and_blocks():
    f = finals()
    old = sched(90001, TODAY, 0, 1, tipoff=NOW - dt.timedelta(hours=5))       # should be final by now
    t = sched(90002, D17, 2, 0)
    preds, skipped = replay_and_emit_upcoming(f, [old, t], NOW, TODAY)
    assert not preds and skipped[0]["bdl_id"] == 90002 and skipped[0]["blocked_teams"] == [T[0]]
    recent = sched(90001, TODAY, 0, 1, tipoff=NOW - dt.timedelta(hours=3))
    preds, skipped = replay_and_emit_upcoming(f, [recent, t], NOW, TODAY)
    assert not skipped and preds[0]["features"]["away_b2b"] == 1.0


def test_postponed_in_the_past_does_not_block():
    f = finals()
    off = sched(80001, dt.date(2026, 12, 12), 0, 8, status="live", status_raw="Postponed")
    preds, skipped = replay_and_emit_upcoming(f, [off, sched(90001, TODAY, 0, 1)], NOW, TODAY)
    assert not skipped and len(preds) == 1


def test_stale_blocks_only_within_seven_days():
    f = finals()
    t = sched(90001, TODAY, 0, 1)
    seven = sched(80001, TODAY - dt.timedelta(days=7), 0, 8)
    ignored = []
    preds, skipped = replay_and_emit_upcoming(f, [seven, t], NOW, TODAY, ignored=ignored)
    assert not preds and skipped[0]["bdl_id"] == 90001 and not ignored       # exactly 7 days: still blocks
    eight = sched(80001, TODAY - dt.timedelta(days=8), 0, 8)
    ignored = []
    preds, skipped = replay_and_emit_upcoming(f, [eight, t], NOW, TODAY, ignored=ignored)
    assert len(preds) == 1 and not skipped
    assert [i["bdl_id"] for i in ignored] == [80001] and "ignored" in ignored[0]["reason"]


def test_predict_returns_skip_counts_and_logs_ignored(capsys):
    stale = sched(80001, dt.date(2026, 12, 12), 0, 8)
    ancient = sched(80002, dt.date(2026, 11, 1), 4, 5)
    conn = pred_conn([stale, ancient, sched(90001, TODAY, 0, 1), sched(90002, TODAY, 2, 3),
                      sched(90003, TODAY, 4, 5), sched(90004, TODAY, 8, 9)])
    out = predict_bdl.predict(conn, now_utc=NOW)
    assert out["written"] == 2 and out["n_skipped"] == 2 and out["n_targets"] == 4
    assert out["skipped_teams"] == sorted([T[0], T[8]])
    text = capsys.readouterr().out
    assert "ignored stale 80002" in text


def test_run_public_degraded_exit_code():
    ok = lambda: None
    fresh = lambda: NOW - dt.timedelta(hours=1)

    def go(res):
        return run_public.run(ingest=ok, settle=ok, predict=lambda: res, latest_fetch=fresh, now=NOW)

    assert go(None) == 0 and go({"n_skipped": 0, "n_targets": 10, "skipped_teams": []}) == 0
    assert go({"n_skipped": 1, "n_targets": 10, "skipped_teams": ["A"]}) == 0       # 1 team, 10%
    assert go({"n_skipped": 2, "n_targets": 10, "skipped_teams": ["A"]}) == 0       # exactly 20% is not "> 20%"
    assert go({"n_skipped": 3, "n_targets": 10, "skipped_teams": ["A"]}) == run_public.EXIT_DEGRADED == 4
    assert go({"n_skipped": 2, "n_targets": 40, "skipped_teams": ["A", "B"]}) == 4   # 2+ teams
    # a hard failure keeps exit code 1 (ingest failed -> predict never runs)
    def boom():
        raise RuntimeError("x")
    assert run_public.run(ingest=boom, settle=ok, predict=lambda: {"n_skipped": 9, "n_targets": 9,
                          "skipped_teams": ["A", "B"]}, latest_fetch=fresh, now=NOW) == 1


def test_run_public_logs_why_degraded(capsys):
    run_public.run(ingest=lambda: None, settle=lambda: None,
                   predict=lambda: {"n_skipped": 3, "n_targets": 10, "skipped_teams": ["A", "B"]},
                   latest_fetch=lambda: NOW, now=NOW)
    assert "DEGRADED" in capsys.readouterr().out


# ---------------- review fix H: backtest coverage excludes score_suspect games ----------------
def test_backtest_n_final_excludes_score_suspect():
    from jobs import backtest_bdl
    rows = synthetic_rows()
    for i in (3, 200, 2000):
        rows[i]["score_suspect"] = True                  # bdl stored the regulation score of a tie
    bundles = bundles_from_rows(rows)
    built = backtest_bdl.build(build_score_table(bundles), bundles)
    by = {(c[0], c[1]): c for c in built["coverage"]}
    usable = {}
    for b in bundles:
        seg = backtest_bdl.segment_of(b["season"], b["date"])
        if seg and b["margin"] is not None:
            usable[seg] = usable.get(seg, 0) + 1
    suspect = {}
    for r in rows:
        seg = backtest_bdl.segment_of(r["season"], r["game_date_et"])
        if seg and r["score_suspect"]:
            suspect[seg] = suspect.get(seg, 0) + 1
    assert sum(suspect.values()) == 3
    for seg in ("dev_period", "untouched"):
        for model in (config.SC_MODEL_NAME, config.ELO_MODEL_NAME):
            n_final = by[(seg, model)][2]
            assert n_final == usable[seg]
            assert n_final + suspect.get(seg, 0) == sum(1 for r in rows if backtest_bdl.segment_of(r["season"], r["game_date_et"]) == seg)
            assert by[(seg, model)][4] <= n_final
    assert built["n_suspect"] == suspect
