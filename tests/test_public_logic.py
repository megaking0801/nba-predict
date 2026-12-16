"""Pure logic of the public site: Elo parity with the model, stats, queries against the fake Run."""
from __future__ import annotations

import datetime as dt
import random

import pytest

from jobs.score_features import ScoreFeatureBuilder, bundles_from_rows
from tests import public_fakes as F
from webui.public import elo, model, queries, stats


def _rows(seed=5, n=120):
    rng = random.Random(seed)
    teams = ["BOS", "LAL", "GSW", "WAS", "DEN"]
    out, date = [], dt.date(2024, 10, 22)
    for i in range(n):
        if i == 60:
            date = dt.date(2025, 10, 21)
        home, away = rng.sample(teams, 2)
        margin = rng.choice([-1, 1]) * rng.randint(1, 25)
        out.append({"bdl_id": i + 1, "season": "2024-25" if i < 60 else "2025-26", "season_type": "regular",
                    "game_date_et": date, "home_abbr": home, "away_abbr": away, "margin": margin,
                    "home_score": 100 + max(margin, 0), "away_score": 100 - min(margin, 0),
                    "score_suspect": i in (13, 77), "is_cup_final": False})
        if i % 2:
            date += dt.timedelta(days=1)
    return out


def _games(rows):
    return [model.Game(r["bdl_id"], r["season"], r["season_type"], r["game_date_et"], None,
                       r["home_abbr"], r["away_abbr"], "final", None, r["home_score"], r["away_score"],
                       r["margin"], r["score_suspect"], r["is_cup_final"]) for r in rows]


def test_elo_parity_with_score_feature_builder():
    rows = _rows()
    pre, _series = elo.elo_series(_games(rows))
    b = ScoreFeatureBuilder()
    for bundle in bundles_from_rows(rows):
        b.begin_season(bundle["season"])
        feats = b.emit(bundle["home_abbr"], bundle["away_abbr"], bundle["date"])
        got = pre[int(bundle["game_id"].split(":")[1])]
        assert got == pytest.approx(feats["elo_diff"], abs=1e-9)
        b.update(bundle)


def test_elo_series_per_team_ordered():
    _pre, series = elo.elo_series(_games(_rows()))
    pts = series["BOS"]
    assert pts == sorted(pts, key=lambda p: (p[0], p[1]))
    assert all(len(p) == 4 for p in pts)


def test_season_label_and_et_date():
    assert stats.season_label(2026) == "2026-27" and stats.season_label(2099) == "2099-00"


def test_metrics():
    rows = [model.BtRow(1, "dev_period", "m", 5.0, 0.7, 10, dt.date(2026, 1, 1)),
            model.BtRow(2, "dev_period", "m", -2.0, 0.4, 3, dt.date(2026, 1, 2))]
    m = stats.metrics(rows)
    assert m.n == 2 and m.hit == 0.5
    assert m.brier == pytest.approx(((0.3) ** 2 + (0.6) ** 2) / 2)
    assert m.mae == pytest.approx((5 + 5) / 2)
    assert stats.always_home_hit(rows) == 1.0
    assert stats.metrics([]) is None


def test_model_mode_variants():
    db = F.scenario("sc")
    assert queries.model_mode(queries.registry_active(db.run)) == "sc"
    db.registry = F._registry("elo")
    assert queries.model_mode(queries.registry_active(db.run)) == "elo"
    db.registry = []
    assert queries.model_mode(queries.registry_active(db.run)) == "none"
    db.registry = F._registry("sc", model_name="something_else")
    assert queries.model_mode(queries.registry_active(db.run)) == "none"


def test_query_functions_roundtrip():
    db = F.scenario("sc")
    gs = queries.games_window(db.run, dt.date(2026, 12, 15), dt.date(2026, 12, 17))
    assert {g.bdl_id for g in gs} >= {F.G_FINAL_PRED, F.G_TODAY, F.G_NULL_TIPOFF}
    live = queries.live_window(db.run, "margin_sc", dt.date(2026, 12, 15), dt.date(2026, 12, 17))
    assert {l.game.bdl_id for l in live} >= {F.G_FINAL_PRED, F.G_TODAY}
    assert all(isinstance(l.pred.p_home_win, float) for l in live)
    assert queries.live_season(db.run, "2026-27")
    run_id = queries.backtest_run(db.run, "margin_sc")
    assert run_id == "run-1"
    assert queries.backtest_rows(db.run, run_id)
    assert queries.backtest_coverage(db.run, run_id)
    assert queries.first_live_at(db.run, "margin_sc") is not None
    assert queries.data_updated_at(db.run) is not None
    assert queries.backtest_run(db.run, "nope") is None


# ---------------- G: the site presents the model predict serves ----------------
def test_site_and_predict_pick_the_same_model_when_two_rows_are_active():
    import re
    from jobs import bdl_model
    db = F.scenario("sc")
    sc_row, = F._registry("sc")
    elo_row, = F._registry("elo", activated_at=sc_row["activated_at"] + dt.timedelta(hours=5))   # newer, but not sc
    db.registry = [elo_row, sc_row]
    assert queries.registry_active(db.run).model_name == "margin_sc"                # sc wins even if elo is newer
    assert queries.model_mode(queries.registry_active(db.run)) == "sc"
    db.registry = [elo_row]
    assert queries.registry_active(db.run).model_name == "margin_elo"
    # the SQL texts carry the same rule as predict's SERVING_SQL and the DB view bdl_v_model_mode
    src = open(queries.__file__, encoding="utf-8").read()
    body = " ".join(re.search(r'-- q:registry_active(.*?)""", \(', src, re.S).group(1).split())
    assert "FROM public.bdl_v_active_model" in body
    assert "WHERE a.model_name IN (%s, %s)" in body and "ORDER BY (a.model_name = %s) DESC" in body
    serving = " ".join(bdl_model.SERVING_SQL.split())
    assert "model_name IN (%s, %s)" in serving and "ORDER BY (model_name = %s) DESC LIMIT 1" in serving
    from jobs import bdl_schema
    view = " ".join(next(s for s in bdl_schema.BDL_SC_STATEMENTS if "bdl_v_model_mode" in s).split())
    assert "ORDER BY (model_name = 'margin_sc') DESC LIMIT 1" in view


def test_single_active_model_design_deactivates_all_before_activating(monkeypatch):
    from jobs import bdl_model
    from tests.sc_fakes import RecConn
    conn = RecConn()
    payload = {"config_hash": "x", "model": None}
    monkeypatch.setattr(bdl_model, "serialize", lambda p: "payload")
    bdl_model.save_model(conn, "margin_elo", "v1", payload, feature_set="elo1", feature_names=["elo_diff"],
                         ridge_alpha=10.0, trained_rows=1, trained_through=dt.date(2026, 12, 15),
                         eval_through_date=dt.date(2026, 12, 15), metrics={}, gates={}, activate=True)
    sqls = conn.sqls()
    i_all = next(i for i, s in enumerate(sqls) if s == bdl_model.DEACTIVATE_SQL)
    i_on = next(i for i, s in enumerate(sqls) if s.startswith("UPDATE public.bdl_model_registry SET is_active = TRUE"))
    assert "WHERE is_active" in sqls[i_all] and "model_name" not in sqls[i_all] and i_all < i_on


# ---------------- A: only same-ET-day predictions are counted ----------------
def test_record_counts_only_predictions_made_on_the_game_day():
    day = dt.date(2026, 12, 14)
    g = [model.Game(i, "2026-27", "regular", day, None, "BOS", "LAL", "final", None, 110, 100, 10, False, False)
         for i in (1, 2, 3)]
    pred = model.Pred("margin_sc", "v", None, 3.0, 11.0, 0.6, True, True)
    live = [model.LiveGame(g[0], pred, True, True, True),
            model.LiveGame(g[1], pred, True, True, False),        # predicted the day before: shown, not counted
            model.LiveGame(g[2], pred, True, False)]              # default counted=True
    r = stats.record(g, live, "margin_sc", day, day)
    assert (r.n_final, r.n_scored, r.right, r.wrong) == (3, 2, 1, 1)


def test_live_queries_read_the_display_view_with_counted_flag():
    db = F.scenario("sc")
    live = queries.live_window(db.run, "margin_sc", dt.date(2026, 12, 15), dt.date(2026, 12, 17))
    assert live and all(l.counted for l in live)                 # fake rows carry no flag -> default True
    for r in db.live:
        r["counted"] = False
    assert not any(l.counted for l in queries.live_season(db.run, "2026-27"))
