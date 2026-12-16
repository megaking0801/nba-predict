"""Score-only features (public flow): no leakage, season change before emit, suspect games, pd."""
from __future__ import annotations

import datetime as dt
import json
import random
from pathlib import Path

import pytest

from jobs import ingest_bdl
from jobs.config import CONFIG
from jobs.features import FeatureBuilder, shrunk
from jobs.score_features import (SC1_FEATURES, SC2_FEATURES, ScoreFeatureBuilder,
                                 build_score_table, bundles_from_rows)

TEAMS = ["BOS", "LAL", "GSW", "WAS"]
SAMPLE = json.loads((Path(__file__).resolve().parent / "fixtures" / "bdl" / "games_sample.json").read_text())


def make_bundles(seed=3, per_season=40, suspect_at=(17,)):
    rng = random.Random(seed)
    out, i = [], 0
    for season, start in (("2023-24", dt.date(2023, 10, 24)), ("2024-25", dt.date(2024, 10, 22))):
        date = start
        for k in range(per_season):
            home, away = rng.sample(TEAMS, 2)
            margin = rng.choice([-1, 1]) * rng.randint(1, 25)
            suspect = i in suspect_at
            out.append({"game_id": f"g{i}", "season": season, "season_type": "regular", "date": date,
                        "home_abbr": home, "away_abbr": away,
                        "margin": None if suspect else margin, "neutral_site": False,
                        "team_stats": {}, "player_stats": []})
            i += 1
            if k % 2 == 1:
                date += dt.timedelta(days=rng.choice([1, 1, 2]))
    return out


def prefix_emit(bundles, i):
    b = ScoreFeatureBuilder()
    for x in bundles[:i]:
        b.update(x)
    b.begin_season(bundles[i]["season"])
    g = bundles[i]
    return b.emit(g["home_abbr"], g["away_abbr"], g["date"])


def test_point_in_time_golden_including_new_season_and_suspect():
    bundles = make_bundles()
    table = build_score_table(bundles).set_index("game_id")
    assert "g17" not in table.index                      # suspect game: no training row
    first_of_s2 = next(i for i, b in enumerate(bundles) if b["season"] == "2024-25")
    for i in (0, 1, 16, 18, 30, first_of_s2, first_of_s2 + 1, len(bundles) - 1):
        feats = prefix_emit(bundles, i)
        row = table.loc[bundles[i]["game_id"]]
        for col in SC2_FEATURES:
            assert feats[col] == row[col], (i, col)


def test_season_change_happens_before_the_first_emit():
    bundles = make_bundles()
    table = build_score_table(bundles)
    first = table[table["season"] == "2024-25"].iloc[0]
    assert first["games_played_min"] == 0 and first["rest_diff"] == 0.0
    assert not first["eligible"]


def test_sc1_matches_featurebuilder_except_first_game_of_a_season():
    bundles = make_bundles(suspect_at=())
    fb, sb = FeatureBuilder(), ScoreFeatureBuilder()
    seasons_seen = set()
    for b in bundles:
        sb.begin_season(b["season"])
        f1 = fb.emit(b["home_abbr"], b["away_abbr"], b["date"])
        f2 = sb.emit(b["home_abbr"], b["away_abbr"], b["date"])
        first = b["season"] not in seasons_seen
        seasons_seen.add(b["season"])
        if not first:
            assert {k: f1[k] for k in SC1_FEATURES} == {k: f2[k] for k in SC1_FEATURES}, b["game_id"]
        fb.update(b)
        sb.update(b)


def test_suspect_game_counts_for_rest_but_not_elo_or_pd():
    b0 = {"game_id": "a", "season": "2024-25", "season_type": "regular", "date": dt.date(2024, 11, 1),
          "home_abbr": "BOS", "away_abbr": "LAL", "margin": None, "neutral_site": False,
          "team_stats": {}, "player_stats": []}
    sb = ScoreFeatureBuilder()
    elo_before = sb.elo.diff("BOS", "LAL")
    sb.update(b0)
    assert sb.elo.diff("BOS", "LAL") == elo_before
    assert sb.team("BOS").gp == 1 and len(sb.team("BOS").pd) == 0
    f = sb.emit("BOS", "WAS", dt.date(2024, 11, 2))
    assert f["home_b2b"] == 1.0


def test_pd_values_and_season_prior():
    cfg = CONFIG
    sb = ScoreFeatureBuilder()
    mk = lambda gid, season, d, h, a, m: {"game_id": gid, "season": season, "season_type": "regular",
                                          "date": d, "home_abbr": h, "away_abbr": a, "margin": m,
                                          "neutral_site": False, "team_stats": {}, "player_stats": []}
    games = [mk("1", "2023-24", dt.date(2023, 11, 1), "BOS", "LAL", 10),
             mk("2", "2023-24", dt.date(2023, 11, 3), "LAL", "BOS", 4),
             mk("3", "2023-24", dt.date(2023, 11, 5), "BOS", "GSW", -6)]
    for g in games:
        sb.update(g)
    bos = [10.0, -4.0, -6.0]
    f = sb.emit("BOS", "WAS", dt.date(2023, 11, 7))
    assert f["pd10_diff"] == pytest.approx(shrunk(bos, cfg.SHRINK_K_SHORT, 0.0) - 0.0)
    assert f["pd30_diff"] == pytest.approx(shrunk(bos, cfg.SHRINK_K_LONG, 0.0) - 0.0)
    sb.begin_season("2024-25")
    prev = shrunk(bos, cfg.SHRINK_K_LONG, 0.0)
    assert sb.team("BOS").prev_final_pd30 == pytest.approx(prev)
    assert sb.team("WAS").prev_final_pd30 is None          # no games: prior not re-weighted
    f2 = sb.emit("BOS", "WAS", dt.date(2024, 10, 22))
    assert f2["pd10_diff"] == 0.0
    assert f2["pd30_diff"] == pytest.approx(prev * cfg.PREV_SEASON_PRIOR_W)


def test_postponed_game_orders_by_played_date_end_to_end():
    """parse_game -> bdl rows -> bundles: the postponed game (original date 2021-01-18,
    played 2021-05-14) must come after games played in between."""
    late = ingest_bdl.parse_game(SAMPLE["postponed_later"])
    mid = ingest_bdl.parse_game(dict(SAMPLE["postponed_later"], id=1, date="2021-03-01",
                                     datetime="2021-03-02T00:00:00.000Z", home="BOS", away="LAL"))
    rows = sorted([late, mid], key=lambda r: (r["game_date_et"], r["bdl_id"]))
    bundles = bundles_from_rows(rows)
    assert [b["game_id"] for b in bundles] == ["bdl:1", f"bdl:{late['bdl_id']}"]
    table = build_score_table(bundles)
    assert list(table["date"]) == [dt.date(2021, 3, 1), dt.date(2021, 5, 14)]


def test_suspect_row_from_db_has_no_margin():
    r = ingest_bdl.parse_game(SAMPLE["ot_tie"])
    b = bundles_from_rows([r])[0]
    assert b["margin"] is None and b["home_score"] is None
