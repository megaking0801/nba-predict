"""Season outlook (webui/public/outlook.py): synthetic schedules only, no DB. Small simulation counts
(tests/conftest.py) except where the page numbers themselves are compared (full_sims)."""
from __future__ import annotations

import datetime as dt
import random
from dataclasses import replace

import pytest

from tests.public_fakes import TEAMS
from webui.public import outlook as O
from webui.public import playoffs, playoffs_page
from webui.public.model import Game, View
from webui.public.playoffs import TeamOdds
from webui.public.team_meta import EAST, TEAM_META

UTC = dt.timezone.utc
SEASON, PREV = "2026-27", "2025-26"
OPEN = dt.date(2026, 10, 20)
TODAY = dt.date(2026, 11, 24)
NOW = dt.datetime(2026, 11, 24, 15, 0, tzinfo=UTC)          # ET 11-24 10:00


def day(n):
    return OPEN + dt.timedelta(days=n)


def tip(d):
    return dt.datetime.combine(d + dt.timedelta(days=1), dt.time(0, 30), tzinfo=UTC)     # 19:30 ET


def mk(gid, home, away, d, margin=None, season=SEASON, st="regular", status=None, suspect=False, cup=False):
    final = margin is not None
    return Game(bdl_id=gid, season=season, season_type=st, game_date_et=d, tipoff_utc=tip(d), home=home, away=away,
                status=status or ("final" if final else "scheduled"), status_raw=None,
                home_score=100 + margin if final else None, away_score=100 if final else None, margin=margin,
                score_suspect=suspect, is_cup_final=cup)


def view(games, today=TODAY, now=NOW):
    return View(now_utc=now, today_et=today, current_season=SEASON, mode="sc", updated_at=now,
                all_final=sorted((g for g in games if g.status == "final"), key=lambda g: (g.game_date_et, g.bdl_id)),
                season_games=[g for g in games if g.season == SEASON])


def season(rounds=60, today=TODAY, seed=1):
    """One round (15 games) per day; days before `today` are final. A few finals of the season before."""
    rng = random.Random(seed)
    out, gid = [], 1000
    for r in range(4):
        t = TEAMS[:]
        rng.shuffle(t)
        for i in range(0, 30, 2):
            gid += 1
            out.append(mk(gid, t[i], t[i + 1], dt.date(2026, 4, 1 + r), rng.choice([-20, -5, 6, 18]), season=PREV))
    for r in range(rounds):
        t = TEAMS[:]
        rng.shuffle(t)
        for i in range(0, 30, 2):
            gid += 1
            m = rng.choice([-14, -9, -3, 4, 8, 13])
            out.append(mk(gid, t[i], t[i + 1], day(r), m if day(r) < today else None))
    return out


@pytest.fixture(scope="module")
def games():
    return season()


# ---------------------------------------------------------------- simulate(forced=...)
@pytest.mark.parametrize("sigma", [0.0, 80.0])
def test_forced_games_change_only_what_depends_on_them(games, sigma):
    v = view(games)
    a = (v.season_games, v.all_final, SEASON, playoffs.ratings_now(v.all_final, season=SEASON))
    plain = playoffs.simulate(*a, n=400, seed=3, sigma_full=sigma)
    done = v.all_final[-1].bdl_id
    base = playoffs.simulate(*a, n=400, seed=3, sigma_full=sigma, forced={})
    # a finished game and an unknown id: no effect
    assert playoffs.simulate(*a, n=400, seed=3, sigma_full=sigma, forced={done: True, -1: False}) == base
    assert all(abs(base[t].playoff - plain[t].playoff) < 0.15 for t in TEAMS)
    g = O.upcoming(v)[0]
    won = playoffs.simulate(*a, n=400, seed=3, sigma_full=sigma, forced={g.bdl_id: True})
    lost = playoffs.simulate(*a, n=400, seed=3, sigma_full=sigma, forced={g.bdl_id: False})
    assert won[g.home].exp_w - lost[g.home].exp_w == pytest.approx(1.0)
    assert lost[g.away].exp_w - won[g.away].exp_w == pytest.approx(1.0)
    for t in TEAMS:                                          # every other game has the same result in all runs
        if t not in (g.home, g.away):
            assert won[t].exp_w == lost[t].exp_w == base[t].exp_w


# ---------------------------------------------------------------- now / prev
def test_now_is_the_playoffs_page_simulation(games, full_sims, monkeypatch):
    monkeypatch.setattr(O, "TREND_DAYS", 0)
    monkeypatch.setattr(O, "SWING_SIMS", 100)
    v = view(games)
    o = O.compute_outlook(v)
    assert O.N_SIMS == playoffs_page.N_SIMS == 10000
    assert o.now == playoffs_page.run_simulation(v)
    assert o.now == playoffs.simulate(v.season_games, v.all_final, SEASON,
                                      playoffs.ratings_now(v.all_final, season=SEASON), n=10000, seed=20261124,
                                      sigma_full=playoffs.estimate_sigma_full(v.all_final, SEASON))


def test_deterministic(games):
    assert O.compute_outlook(view(games)) == O.compute_outlook(view(games))


def test_prev_is_the_state_before_the_last_game_day(games):
    v = view(games)
    o = O.compute_outlook(v)
    assert o.last_day == TODAY - dt.timedelta(days=1)
    # a view in which that day has not been played gives the same numbers (same data date -> same seed)
    before = [mk(g.bdl_id, g.home, g.away, g.game_date_et) if g.game_date_et == o.last_day else g for g in games]
    assert o.prev == O.current_odds(view(before))
    assert sum(x.wins_now for x in o.now.values()) - sum(x.wins_now for x in o.prev.values()) == 15


def test_last_day_skips_days_without_a_counted_final(games):
    d = O.compute_outlook(view(games)).last_day
    extra = [mk(1, "BOS", "NYK", TODAY, 9, cup=True), mk(2, "LAL", "DEN", TODAY, 70, suspect=True)]
    v = view(games + extra)
    o = O.compute_outlook(v)
    assert o.last_day == d
    # the cup final moves the ratings (as on the rest of the site) but not a record; neither is in `prev`
    assert 1 in {g.bdl_id for g in O.as_of(v, TODAY)[1]}
    assert 1 not in {g.bdl_id for g in O.as_of(v, d)[1]}
    assert o.now["BOS"].wins_now == O.compute_outlook(view(games)).now["BOS"].wins_now


# ---------------------------------------------------------------- trend
def test_trend_shape(games):
    o = O.compute_outlook(view(games))
    assert set(o.trend) == set(TEAMS)
    days = [d for d, _ in o.trend["BOS"]]
    assert days == sorted(days) and days[-1] == o.last_day == TODAY - dt.timedelta(days=1)
    assert days[-2] == o.last_day - dt.timedelta(days=1)                       # `prev`
    steps = days[:-2] + days[-1:]
    assert {(b - a).days for a, b in zip(steps, steps[1:])} == {O.TREND_STEP_DAYS}
    assert OPEN - dt.timedelta(days=1) <= days[0] and (o.last_day - days[0]).days <= O.TREND_DAYS
    for t in TEAMS:
        assert [d for d, _ in o.trend[t]] == days
        assert o.trend[t][-1][1] == o.now[t].playoff
        assert all(0.0 <= p <= 1.0 for _, p in o.trend[t])


def test_no_leakage_a_later_score_leaves_earlier_points_unchanged(games):
    cut = TODAY - dt.timedelta(days=10)
    flipped = [replace(g, margin=-g.margin * 3, home_score=100 - g.margin * 3)
               if g.season == SEASON and g.margin is not None and g.game_date_et > cut else g for g in games]
    a, b = O.compute_outlook(view(games)), O.compute_outlook(view(flipped))
    early = [d for d, _ in a.trend["BOS"] if d <= cut]
    assert len(early) >= 5
    for t in TEAMS:
        assert [x for x in a.trend[t] if x[0] <= cut] == [x for x in b.trend[t] if x[0] <= cut]
    assert a.now != b.now and any(a.trend[t] != b.trend[t] for t in TEAMS)     # the change does reach later points


def test_as_of_puts_later_games_back_to_unplayed(games):
    cut = TODAY - dt.timedelta(days=5)
    extra = [mk(1, "BOS", "NYK", TODAY, 70, suspect=True), mk(2, "LAL", "DEN", TODAY, status="live"),
             mk(3, "MIA", "ORL", cut, 70, suspect=True)]
    sg, fin = O.as_of(view(games + extra), cut)
    assert len(sg) == sum(g.season == SEASON for g in games) + 3                # no game disappears
    assert max(g.game_date_et for g in fin) == cut
    for g in sg:
        if g.game_date_et > cut:
            assert (g.status, g.margin, g.home_score, g.away_score, g.score_suspect) == ("scheduled", None, None, None, False)
    assert next(g for g in sg if g.bdl_id == 3).score_suspect                   # known on that day: stays as it is


def test_days_without_games_repeat_the_same_number(games):
    # data date 6 days after the last final: the points in between are exactly `now`, not a noisy copy
    v = view(games, today=TODAY + dt.timedelta(days=5), now=NOW + dt.timedelta(days=5))
    o = O.compute_outlook(v)
    for t in TEAMS:
        assert len({p for d, p in o.trend[t] if d >= o.last_day}) == 1


# ---------------------------------------------------------------- season edges
def test_before_the_first_game():
    o = O.compute_outlook(view(season(today=OPEN), today=OPEN, now=dt.datetime(2026, 10, 20, 15, tzinfo=UTC)))
    assert o.prev is None and o.last_day is None and O.movers(o) == []
    assert all(s == [(OPEN, o.now[t].playoff)] for t, s in o.trend.items())
    assert len(o.swings) == 30                                                  # opening day and the day after
    assert all(x.wins_now == x.losses_now == 0 for x in o.now.values())


def test_after_opening_day_prev_uses_the_carried_over_ratings():
    today = day(1)
    v = view(season(today=today), today=today, now=dt.datetime(2026, 10, 21, 15, tzinfo=UTC))
    o = O.compute_outlook(v)
    assert o.last_day == OPEN and all(x.wins_now == 0 for x in o.prev.values())
    _, fin = O.as_of(v, OPEN - dt.timedelta(days=1))
    assert {g.season for g in fin} == {PREV}
    assert playoffs.ratings_now(fin, season=SEASON).ratings != playoffs.ratings_now(fin).ratings      # regressed
    assert [d for d, _ in o.trend["BOS"]] == [OPEN - dt.timedelta(days=1), OPEN]


def test_no_finals_at_all():
    gs = [g for g in season(today=OPEN) if g.season == SEASON]
    o = O.compute_outlook(view(gs, today=OPEN, now=dt.datetime(2026, 10, 20, 15, tzinfo=UTC)))
    assert o.prev is None and len(o.now) == 30


def test_none_when_no_regular_season_game_is_left():
    done = [g for g in season() if g.status == "final"]
    assert O.compute_outlook(view(done)) is None
    assert O.compute_outlook(view(done + [mk(1, "BOS", "NYK", TODAY, st="playoffs")])) is None
    assert O.compute_outlook(view([])) is None
    # an unresolved regular-season game does not keep the projection alive once the play-in has started
    stuck = done + [mk(1, "BOS", "NYK", TODAY, status="live")]
    assert O.compute_outlook(view(stuck)) is not None
    assert O.compute_outlook(view(stuck + [mk(2, "MIA", "ORL", TODAY, 4, st="playin")])) is None
    assert playoffs_page.run_simulation(view(done)) is None


# ---------------------------------------------------------------- swings
def test_swings_cover_only_unstarted_regular_games_of_today_and_tomorrow(games):
    base = {g.bdl_id for g in games if g.game_date_et in (TODAY, TODAY + dt.timedelta(days=1))}
    started = replace(mk(1, "BOS", "NYK", TODAY), tipoff_utc=NOW - dt.timedelta(minutes=5))
    no_time = replace(mk(2, "BOS", "NYK", TODAY), tipoff_utc=None)
    extra = [started, no_time, mk(3, "LAL", "DEN", TODAY, status="live"), mk(4, "LAL", "DEN", TODAY, 5),
             mk(5, "LAL", "DEN", TODAY, cup=True), mk(6, "LAL", "DEN", TODAY, st="playoffs"),
             mk(7, "LAL", "DEN", TODAY + dt.timedelta(days=2))]
    assert set(O.compute_outlook(view(games + extra)).swings) == base | {2}


def test_swing_sign_and_total_probability(games, monkeypatch):
    monkeypatch.setattr(O, "SWING_SIMS", 1500)
    v = view([g for g in games if g.game_date_et <= TODAY or g.game_date_et > TODAY + dt.timedelta(days=1)])
    o = O.compute_outlook(v)
    r = playoffs.ratings_now(v.all_final, season=SEASON)
    by_id = {g.bdl_id: g for g in v.season_games}
    wide = 0
    assert len(o.swings) == 15
    for i, (h, a) in o.swings.items():
        g = by_id[i]
        p = r.expected_home_win(g.home, g.away)
        for sw, q, t in ((h, p, g.home), (a, 1 - p, g.away)):
            assert 0.0 <= sw.lose <= o.now[t].playoff <= sw.win <= 1.0
            assert abs(q * sw.win + (1 - q) * sw.lose - o.now[t].playoff) < 0.05       # typical margin, few sims
            wide += sw.win - sw.lose > 0.03
    assert wide > 10


def test_swing_is_what_the_next_build_shows(games, monkeypatch):
    """Let one upcoming game end by the typical margin: the new odds agree with the swing within noise."""
    monkeypatch.setattr(O, "N_SIMS", 6000)
    monkeypatch.setattr(O, "SWING_SIMS", 3000)
    v = view([g for g in games if g.game_date_et <= TODAY or g.game_date_et > TODAY + dt.timedelta(days=1)])
    sigma = playoffs.estimate_sigma_full(v.all_final, SEASON)
    now = O.current_odds(v, sigma)
    g = max(O.upcoming(v), key=lambda x: -abs(now[x.home].playoff - 0.5))
    monkeypatch.setattr(O, "upcoming", lambda _v: [g])
    win = O._swings(v, now, sigma)[g.bdl_id][0].win
    after = [mk(x.bdl_id, x.home, x.away, x.game_date_et, O.TYPICAL_MARGIN) if x is g else x for x in games
             if x.game_date_et <= TODAY or x.game_date_et > TODAY + dt.timedelta(days=1)]
    assert O.current_odds(view(after), sigma)[g.home].playoff == pytest.approx(win, abs=0.035)


def test_unfinished_games_of_the_last_day_are_counted(games):
    late = [mk(1, "BOS", "NYK", TODAY, 5), mk(2, "LAL", "DEN", TODAY, status="live")]
    o = O.compute_outlook(view([g for g in games if g.game_date_et != TODAY] + late))
    assert o.last_day == TODAY and o.unfinished == 1
    assert O.compute_outlook(view(games)).unfinished == 0


# ---------------------------------------------------------------- page helpers
def _odds(p):
    return TeamOdds(0, 0, 41.0, p, 0.0, 0.0, 0.0, 0.0)


def _outlook(before, after, swings=None):
    return O.Outlook({t: _odds(p) for t, p in after.items()},
                     before and {t: _odds(p) for t, p in before.items()}, None, {}, swings or {})


def test_movers_use_displayed_whole_points():
    before = {"BOS": 0.404, "NYK": 0.406, "LAL": 0.50, "DEN": 0.50, "MIA": 0.004}
    after = {"BOS": 0.434, "NYK": 0.434, "LAL": 0.30, "DEN": 0.529, "MIA": 0.004}
    ms = O.movers(_outlook(before, after))
    # BOS 40 -> 43 is listed, NYK 41 -> 43 is not, though the raw changes are 3.0 and 2.8 points
    assert ms == [O.Mover("LAL", 50, 30, -20), O.Mover("BOS", 40, 43, 3), O.Mover("DEN", 50, 53, 3)]
    assert all(m.after - m.before == m.points for m in ms)
    assert O.movers(_outlook(before, after), min_points=4) == ms[:1]
    assert O.movers(_outlook(before, after), limit=2) == ms[:2]
    assert O.movers(_outlook(None, after)) == [] and O.movers(_outlook(after, after)) == []


def test_whole_pct_agrees_with_the_odds_table():
    for k in range(5, 995):
        p = k / 1000
        assert f"{O.whole_pct(p)}%" == playoffs_page.fmt_odds(p)


def test_threshold_is_above_the_simulation_noise(full_sims):
    diff_se = (0.25 / O.N_SIMS * 2) ** 0.5
    trend_se = (0.25 / O.TREND_SIMS) ** 0.5
    assert max(diff_se, trend_se) * 100 * 3 < O.MIN_MOVE_POINTS


def test_watch_game():
    d = TODAY
    a, b, c = mk(1, "BOS", "NYK", d), mk(2, "LAL", "DEN", d), mk(3, "MIA", "ORL", d)
    flat, wide = O.Swing(0.5, 0.5), O.Swing(0.6, 0.4)
    o = _outlook(None, {}, {1: (wide, wide), 2: (wide, flat), 3: (flat, flat)})
    assert O.watch_score(0.5, (wide, wide)) == pytest.approx(0.4)
    assert O.watch_score(0.75, (wide, wide)) == pytest.approx(0.2)
    assert O.watch_score(0.25, (wide, wide)) == pytest.approx(0.2)
    assert O.watch_game([(c, 0.5), (b, 0.5), (a, 0.6)], o) is a
    assert O.watch_game([(c, 0.5), (b, 0.5), (a, 0.9)], o) is b                 # lopsided game loses
    # ties: earlier tip-off, unknown last, then id
    later = replace(a, tipoff_utc=a.tipoff_utc + dt.timedelta(hours=1))
    unknown = replace(a, bdl_id=0, tipoff_utc=None)
    tied = _outlook(None, {}, {i: (wide, wide) for i in (0, 1, 2)})
    assert O.watch_game([(unknown, 0.5), (later, 0.5), (b, 0.5)], tied) is b
    # no swings at all: closest to even; a game without a swing is not mixed with scored ones
    assert O.watch_game([(a, 0.7), (b, 0.45), (c, 0.56)], None) is b
    assert O.watch_game([(a, 0.7), (b, 0.45)], _outlook(None, {})) is b
    assert O.watch_game([(a, 0.7), (b, 0.5)], _outlook(None, {}, {1: (wide, wide)})) is a
    assert O.watch_game([], o) is None and O.watch_game([], None) is None


def test_conference_odds_add_up_at_every_trend_point(games):
    o = O.compute_outlook(view(games))
    east = [t for t in TEAMS if TEAM_META[t][0] == EAST]
    for k in range(len(o.trend["BOS"])):
        assert sum(o.trend[t][k][1] for t in east) == pytest.approx(8.0)
