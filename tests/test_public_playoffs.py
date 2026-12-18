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
    # simulated: scheduled day 9, the score-suspect final, the postponed game; not the cup final,
    # the playoff game or last season's game
    assert abs((o["BOS"].exp_w - 1) + (o["NYK"].exp_w - 0) - 3) < 1e-9


def test_live_and_suspect_games_are_simulated_not_dropped():
    fin, rem = schedule(10, 8)
    live = [mk(g.home, g.away, 20, status="live") for g in rem[:15]]
    sus = mk("BOS", "NYK", 21, margin=0, suspect=True)
    o = sim(fin + [sus], rem + live)
    for t in TEAMS:
        left = sum(1 for g in rem + live + [sus] if t in (g.home, g.away))
        assert o[t].exp_w > o[t].wins_now or left == 0
        assert o[t].wins_now + o[t].losses_now == 10
    total_left = len(rem) + len(live) + 1
    assert abs(sum(x.exp_w - x.wins_now for x in o.values()) - total_left) < 1e-9


def test_ratings_now_regresses_at_new_season():
    last = [mk("BOS", "NYK", -200, margin=30, season="2025-26") for _ in range(5)]
    stale = playoffs.ratings_now(last)
    fresh = playoffs.ratings_now(last, season=SEASON)
    assert abs(fresh.ratings["BOS"] - 1500) < abs(stale.ratings["BOS"] - 1500)
    assert playoffs.ratings_now(last, season="2025-26").ratings == stale.ratings


# ---------------------------------------------------------------- rating uncertainty (sigma_full)
def test_sigma_zero_reproduces_frozen_output_exactly():
    # numbers produced by the pre-sigma implementation (HEAD before this change), same schedule and seed
    fin, rem = schedule(10, 8)
    o = playoffs.simulate(fin + rem, fin, SEASON, playoffs.ratings_now(fin), n=300, seed=3)
    assert (o["BOS"].title, o["BOS"].playoff, o["BOS"].exp_w) == (0.006666666666666667, 0.27, 8.3)
    assert (o["NYK"].title, o["NYK"].playoff, o["NYK"].exp_w) == (0.023333333333333334, 0.39, 8.79)
    assert (o["OKC"].title, o["OKC"].playoff) == (0.0, 0.4166666666666667)
    assert o == playoffs.simulate(fin + rem, fin, SEASON, playoffs.ratings_now(fin), n=300, seed=3, sigma_full=0.0)


def test_sigma_positive_sums_monotone_and_deterministic():
    fin, rem = schedule(10, 8)
    r = playoffs.ratings_now(fin)
    o = playoffs.simulate(fin + rem, fin, SEASON, r, n=400, seed=2, sigma_full=80.0)
    assert o == playoffs.simulate(fin + rem, fin, SEASON, r, n=400, seed=2, sigma_full=80.0)
    for conf in {m[0] for m in TEAM_META.values()}:
        assert abs(sum(o[t].playoff for t in TEAMS if TEAM_META[t][0] == conf) - 8) < 1e-9
    assert abs(sum(x.title for x in o.values()) - 1) < 1e-9
    assert abs(sum(x.finals for x in o.values()) - 2) < 1e-9
    assert abs(sum(x.conf_final for x in o.values()) - 4) < 1e-9
    assert abs(sum(x.r2 for x in o.values()) - 8) < 1e-9
    for x in o.values():
        assert x.title <= x.finals <= x.conf_final <= x.r2 <= x.playoff <= 1 + 1e-12
    assert abs(sum(x.exp_w - x.wins_now for x in o.values()) - len(rem)) < 1e-9


def test_sigma_lowers_dominant_team_but_keeps_it_favourite():
    fin, rem = schedule(10, 8)
    e = Elo()
    e.ratings = {t: 1500.0 for t in TEAMS}
    e.ratings["BOS"] = 1800.0
    frozen = playoffs.simulate(fin + rem, fin, SEASON, e, n=1500, seed=5)
    noisy = playoffs.simulate(fin + rem, fin, SEASON, e, n=1500, seed=5, sigma_full=80.0)
    assert noisy["BOS"].title < frozen["BOS"].title
    assert max(noisy, key=lambda t: noisy[t].title) == "BOS"


def test_fast_prob_equals_elo_expected_home_win():
    e = Elo()
    e.ratings = {"BOS": 1633.2, "NYK": 1481.7}
    for h, a in (("BOS", "NYK"), ("NYK", "BOS"), ("BOS", "BOS")):
        assert abs(playoffs.fast_home_win(e.get(h), e.get(a), e.hca) - e.expected_home_win(h, a)) < 1e-12


def test_series_win_fast_matches_enumeration():
    for ph, pa in ((0.7, 0.55), (0.5, 0.5), (0.9, 0.2)):
        tot = 0.0
        for bits in itertools.product((0, 1), repeat=7):       # play all 7 games; the clincher is all that matters
            pr = 1.0
            for k, w in enumerate(bits):
                p = ph if playoffs._HOME_PATTERN[k] else pa
                pr *= p if w else 1 - p
            tot += pr if sum(bits) >= 4 else 0.0
        assert abs(playoffs.series_win_fast(ph, pa) - tot) < 1e-12


def _synthetic_finals(drift, seasons=5, rounds=82, seed=1):
    """30 teams whose true strength random-walks with `drift` Elo points of sd per season; margins follow the
    strength gap; one playoff game closes each season (marks it complete)."""
    rng = random.Random(seed)
    s = {t: rng.gauss(0, 60) for t in TEAMS}
    step = drift / rounds ** 0.5
    out, gid, day = [], 0, dt.date(2015, 10, 20)
    for k in range(seasons):
        season = f"{2015 + k}-{16 + k}"
        for r in range(rounds + 1):
            order = TEAMS[:]
            rng.shuffle(order)
            for i in range(0, 30, 2):
                h, a = order[i], order[i + 1]
                mg = round((s[h] - s[a] + 70) / 28 + 12 * rng.gauss(0, 1)) or 1
                gid += 1
                out.append(Game(bdl_id=gid, season=season, season_type="playoffs" if r == rounds else "regular",
                                game_date_et=day + dt.timedelta(days=r), tipoff_utc=None, home=h, away=a,
                                status="final", status_raw=None, home_score=100 + max(mg, 0),
                                away_score=100 + max(-mg, 0), margin=mg, score_suspect=False, is_cup_final=False))
                if r == rounds:
                    break
            for t in TEAMS:
                s[t] += rng.gauss(0, step)
        day += dt.timedelta(days=300)
    return out


def test_estimate_sigma_full_rises_with_injected_drift():
    # Elo lags a fast-moving true strength and its own estimation error is a floor, so the estimate is a
    # monotone but compressed read of the injected drift (not equal to it).
    est = {d: playoffs.estimate_sigma_full(_synthetic_finals(d), "2099-00") for d in (0, 100, 300)}
    assert est[0] < est[100] < est[300]
    assert est[300] > 1.8 * est[0]
    assert est[0] < 60


def test_fit_sigma_full_recovers_known_parameters_and_removes_game_noise():
    sf, n = 70.0, 30
    parts = {}
    for s in ("a", "b", "c"):
        # observed^2 = drift^2 + game noise^2 ; simulated (game noise only) = 40^2
        parts[s] = {p: (n * ((sf * (1 - p) ** 0.5) ** 2 + 40.0 ** 2), n * 40.0 ** 2, n) for p in playoffs.SIGMA_CHECKPOINTS}
    assert abs(playoffs.fit_sigma_full(parts) - sf) < 1e-9
    assert abs(playoffs.fit_sigma_full(parts, exclude=("a",)) - sf) < 1e-9
    assert playoffs.fit_sigma_full(parts, exclude=("a", "b")) == 0.0            # < 2 seasons left
    noise_only = {s: {p: (n * 40.0 ** 2, n * 45.0 ** 2, n) for p in playoffs.SIGMA_CHECKPOINTS} for s in ("a", "b")}
    assert playoffs.fit_sigma_full(noise_only) == 0.0                           # clamped at 0


def test_estimate_sigma_full_needs_two_past_seasons():
    f = _synthetic_finals(50.0, seasons=3)
    assert playoffs.estimate_sigma_full(f, "2017-18") > 0.0           # 2015-16 and 2016-17 are complete past seasons
    assert playoffs.estimate_sigma_full(f[:-1], "2099-00") > 0.0      # (2017-18 lacks its playoff game: not complete)
    assert playoffs.estimate_sigma_full(_synthetic_finals(50.0, seasons=2), "2016-17") == 0.0   # one season left
    assert playoffs.estimate_sigma_full([], "2099-00") == 0.0


def test_estimate_sigma_full_ignores_tiny_past_seasons():
    # a past season with a playoff game but only 3 regular-season games used to raise KeyError and break the build
    tiny = [mk("BOS", "NYK", -300 + d, season="2024-25") for d in range(3)]
    tiny.append(mk("BOS", "NYK", -290, season="2024-25", st="playoffs"))
    assert playoffs.estimate_sigma_full(tiny, SEASON) == 0.0
