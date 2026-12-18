"""season_schedule: the full current-season schedule (any status) for the public build."""
from __future__ import annotations

import pytest

from tests import public_fakes as F
from webui.public import build, queries
from webui.public.model import Game

NOW = F.NOW


def test_season_schedule_returns_scheduled_and_final_games_of_the_season():
    db = F.scenario("sc")
    games = queries.season_schedule(db.run, F.SEASON)
    assert games and all(isinstance(g, Game) for g in games)
    assert all(g.season == F.SEASON for g in games)
    statuses = {g.status for g in games}
    assert {"final", "scheduled"} <= statuses
    ids = {g.bdl_id for g in games}
    assert F.G_TODAY in ids and F.G_FINAL_PRED in ids           # scheduled and final both present
    assert F.G_NULL_TIPOFF in ids                                # unknown tipoff still listed
    assert not any(g.season == F.PREV for g in games)            # previous season excluded


def test_season_schedule_is_ordered_by_date_then_tipoff_nulls_last():
    db = F.scenario("sc")
    games = queries.season_schedule(db.run, F.SEASON)
    keys = [(g.game_date_et, g.tipoff_utc is None, g.tipoff_utc, g.bdl_id) for g in games]
    same_day = [k for k in keys if k[0] == keys[0][0]]
    assert same_day == sorted(same_day, key=lambda k: (k[1], k[2] or 0, k[3]))
    assert [k[0] for k in keys] == sorted(k[0] for k in keys)


def test_season_schedule_sql_is_a_tagged_single_select():
    db = F.scenario("sc")
    queries.season_schedule(db.run, F.SEASON)
    assert db.calls[-1] == "season_schedule"
    seen = []

    def spy(sql, params=()):
        seen.append((sql, params))
        return db.run(sql, params)

    queries.season_schedule(spy, F.SEASON)
    sql, params = seen[0]
    assert sql.lstrip().startswith("-- q:season_schedule")
    body = sql.split("\n", 1)[1]
    assert body.lstrip().upper().startswith("SELECT")
    assert "%" not in body.replace("%s", "")
    assert params == (F.SEASON,)


def test_load_view_fills_season_games():
    db = F.scenario("sc")
    v = build.load_view(db.run, NOW)
    assert "season_schedule" in db.calls
    assert v.season_games == queries.season_schedule(db.run, F.SEASON)
    assert {g.status for g in v.season_games} >= {"final", "scheduled"}


@pytest.mark.parametrize("mode", ["sc", "elo", "none"])
def test_load_view_season_games_independent_of_model_mode(mode):
    db = F.scenario(mode)
    v = build.load_view(db.run, NOW)
    assert len(v.season_games) > 0
