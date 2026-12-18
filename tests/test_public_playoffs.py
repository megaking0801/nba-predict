"""Playoff simulation core (webui/public/playoffs.py): synthetic schedules only, no DB."""
from __future__ import annotations

import datetime as dt
import itertools
import random

from jobs.ratings import Elo
from webui.public import playoffs
from webui.public.model import Game
from webui.public.team_meta import TEAM_META
from tests.public_fakes import TEAMS

SEASON = "2026-27"
D0 = dt.date(2026, 10, 25)
_id = itertools.count(1)


def mk(home, away, day, status="final", margin=5, season=SEASON, st="regular", suspect=False, cup=False):
    final = status == "final"
    return Game(bdl_id=next(_id), season=season, season_type=st, game_date_et=D0 + dt.timedelta(days=day),
                tipoff_utc=None, home=home, away=away, status=status, status_raw=None,
                home_score=100 + margin if final else None, away_score=100 if final else None,
                margin=margin if final else None, score_suspect=suspect, is_cup_final=cup)


def schedule(n_played, n_left, seed=1):
    """Each round: a random pairing of the 30 teams. n_played rounds final, n_left rounds scheduled."""
    rng = random.Random(seed)
    fin, rem = [], []
    for r in range(n_played + n_left):
        t = TEAMS[:]
        rng.shuffle(t)
        for i in range(0, 30, 2):
            if r < n_played:
                fin.append(mk(t[i], t[i + 1], r, margin=rng.choice([-9, -3, 4, 11])))
            else:
                rem.append(mk(t[i], t[i + 1], r, status="scheduled"))
    return fin, rem


def sim(fin, rem, ratings=None, n=400, seed=0):
    return playoffs.simulate(fin + rem, fin, SEASON, ratings or Elo(), n=n, seed=seed)


def test_same_seed_identical_different_seed_differs():
    fin, rem = schedule(10, 8)
    assert sim(fin, rem, seed=3) == sim(fin, rem, seed=3)
    assert sim(fin, rem, seed=3) != sim(fin, rem, seed=4)


def test_sums_and_monotone():
    fin, rem = schedule(10, 8)
    o = sim(fin, rem, ratings=playoffs.ratings_now(fin))
    assert set(o) == set(TEAMS)
    for conf in {m[0] for m in TEAM_META.values()}:
        assert abs(sum(o[t].playoff for t in TEAMS if TEAM_META[t][0] == conf) - 8) < 1e-9
    assert abs(sum(x.title for x in o.values()) - 1) < 1e-9
    assert abs(sum(x.finals for x in o.values()) - 2) < 1e-9
    assert abs(sum(x.conf_final for x in o.values()) - 4) < 1e-9
    assert abs(sum(x.r2 for x in o.values()) - 8) < 1e-9
    for x in o.values():
        assert x.title <= x.finals <= x.conf_final <= x.r2 <= x.playoff <= 1 + 1e-12


def test_dominant_team_wins_title():
    fin, rem = schedule(10, 8)
    e = Elo()
    e.ratings = {t: 1500.0 for t in TEAMS}
    e.ratings["BOS"] = 1900.0
    assert sim(fin, rem, ratings=e)["BOS"].title > 0.5


def test_exp_w_bounds():
    fin, rem = schedule(10, 8)
    o = sim(fin, rem)
    for t in TEAMS:
        left = sum(1 for g in rem if t in (g.home, g.away))
        assert o[t].wins_now <= o[t].exp_w <= o[t].wins_now + left
        assert o[t].wins_now + o[t].losses_now == 10


def test_no_remaining_games_deterministic():
    fin, _ = schedule(10, 0)
    o = sim(fin, [], n=50)
    for t in TEAMS:
        assert o[t].exp_w == o[t].wins_now
    # standings are fixed: strictly top-6 -> 1, strictly below the 10th -> 0; play-in/ties may be fractional
    for conf in {m[0] for m in TEAM_META.values()}:
        ts = sorted((t for t in TEAMS if TEAM_META[t][0] == conf), key=lambda t: -o[t].wins_now)
        w = [o[t].wins_now for t in ts]
        for k, t in enumerate(ts):
            if w[k] > w[6]:
                assert o[t].playoff == 1.0
            if w[k] < w[9]:
                assert o[t].playoff == 0.0
            assert 0.0 <= o[t].playoff <= 1.0


def test_cup_suspect_and_other_season_ignored():
    fin = [mk("BOS", "NYK", 0), mk("BOS", "NYK", 1, cup=True), mk("BOS", "NYK", 2, suspect=True),
           mk("BOS", "NYK", 3, st="playoffs"), mk("BOS", "NYK", 4, season="2025-26")]
    rem = [mk("BOS", "NYK", 9, status="scheduled"), mk("BOS", "NYK", 10, status="scheduled", cup=True),
           mk("BOS", "NYK", 11, status="postponed")]
    o = sim(fin, rem, n=20)
    assert (o["BOS"].wins_now, o["BOS"].losses_now) == (1, 0)
    assert (o["NYK"].wins_now, o["NYK"].losses_now) == (0, 1)
    assert o["BOS"].exp_w <= 2
