"""Season outlook shared by the fan pages: playoff odds now, before the last game day, over recent weeks, and
after a win or a loss in today's and tomorrow's games. Everything comes from webui.public.playoffs.simulate.
Pure: View -> Outlook, no DB, no clock, same data -> same numbers. Injuries are not part of the simulation.

Going back in time: the state of day D counts only finals dated D or earlier (ET); every later game is put back
to unplayed, so a later score cannot change an earlier point. Ratings are rebuilt from the same finals; before a
team's first game that is its carried-over rating. The schedule itself is today's schedule: a postponed game, or a
game added after the cup group stage, sits on its current date at every point.

Simulation noise (standard error at a 50% chance, the worst case): `now` and `prev` 0.5 points each, so 0.7 for
their difference; a trend point 0.7; a swing is a difference of runs that share their random numbers (measured
in docs/handoff/2026-12-23-growth-plan.md). MIN_MOVE_POINTS is above all of them.

A swing counts the result of that one game and the rating change it brings at a typical margin, so it is what the
next build would show if nothing else happened. The other games of the day move the odds as well.
"""
from __future__ import annotations

import copy
import datetime as dt
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Sequence, Tuple

from jobs.ratings import Elo
from jobs.teams import require_abbr

from webui.public.model import Game, View
from webui.public.playoffs import TeamOdds, estimate_sigma_full, has_remaining, ratings_now, simulate
from webui.public.standings import counts, data_date
from webui.public.team_meta import TEAM_META

N_SIMS = 10000              # `now` (the /playoffs/ table) and `prev`
TREND_SIMS = 5000           # each earlier trend point
SWING_SIMS = 4000           # each of the two runs (win, loss) per upcoming game
TYPICAL_MARGIN = 12         # points; gives the average Elo change of 2021-22 to 2025-26 games
TREND_DAYS = 42
TREND_STEP_DAYS = 3
MIN_MOVE_POINTS = 3         # a smaller change is not worth listing
MAX_MOVERS = 6


@dataclass(frozen=True)
class Swing:
    win: float              # chance to reach the playoffs after winning this game by a typical margin
    lose: float             # ... after losing it


@dataclass(frozen=True)
class Outlook:
    now: Dict[str, TeamOdds]                          # the same numbers as the /playoffs/ table
    prev: Optional[Dict[str, TeamOdds]]               # before the games of `last_day`; None before the first final
    last_day: Optional[dt.date]                       # latest ET game day with a counted regular-season final
    trend: Dict[str, List[Tuple[dt.date, float]]]     # playoff chance after the games of that ET day; ends prev, now
    swings: Dict[int, Tuple[Swing, Swing]]            # bdl_id -> (home team, away team)
    unfinished: int = 0                               # regular-season games of `last_day` without a usable result


@dataclass(frozen=True)
class Mover:
    team: str
    before: int             # whole percent, as displayed
    after: int
    points: int             # after - before


# ---------------------------------------------------------------- simulation inputs
def sim_seed(v: View) -> int:
    """One seed per data date (ET), shared by every run of a build."""
    return int(data_date(v).strftime("%Y%m%d"))


def _run(season_games: List[Game], finals: List[Game], v: View, sigma: float, n: int,
         ratings: Optional[Elo] = None, forced: Optional[Dict[int, bool]] = None) -> Dict[str, TeamOdds]:
    if ratings is None:
        ratings = ratings_now(finals, season=v.current_season)
    return simulate(season_games, finals, v.current_season, ratings, n=n, seed=sim_seed(v), sigma_full=sigma,
                    forced=forced)


def current_odds(v: View, sigma: Optional[float] = None) -> Optional[Dict[str, TeamOdds]]:
    """The numbers of the /playoffs/ table; None when no regular-season game is left."""
    if not has_remaining(v.season_games, v.current_season):
        return None
    if sigma is None:
        sigma = estimate_sigma_full(v.all_final, v.current_season)
    return _run(v.season_games, v.all_final, v, sigma, N_SIMS)


def as_of(v: View, day: dt.date) -> Tuple[List[Game], List[Game]]:
    """(season_games, finals) as they stood after the games of ET day `day`: later games are unplayed."""
    finals = [g for g in v.all_final if g.game_date_et <= day]
    games = [g if g.game_date_et <= day or g.status == "scheduled" else
             replace(g, status="scheduled", status_raw=None, home_score=None, away_score=None, margin=None,
                     score_suspect=False)
             for g in v.season_games]
    return games, finals


def _trend_days(end: dt.date, first_day: Optional[dt.date]) -> List[dt.date]:
    """Every TREND_STEP_DAYS back from `end` (excluded), oldest first; not before the eve of the first final."""
    if first_day is None:
        return []
    days = (end - dt.timedelta(days=k) for k in range(TREND_STEP_DAYS, TREND_DAYS + 1, TREND_STEP_DAYS))
    return sorted(d for d in days if d >= first_day - dt.timedelta(days=1))


# ---------------------------------------------------------------- win / loss split
def upcoming(v: View) -> List[Game]:
    """Regular-season games of ET today and tomorrow that have not started (an unknown tip-off counts as not
    started). The cup final is left out: it does not count for the record."""
    days = (v.today_et, v.today_et + dt.timedelta(days=1))
    return [g for g in v.season_games
            if g.season == v.current_season and g.season_type == "regular" and not g.is_cup_final
            and g.status == "scheduled" and g.game_date_et in days
            and (g.tipoff_utc is None or g.tipoff_utc > v.now_utc)]


def _after(elo: Elo, g: Game, home_won: bool) -> Elo:
    """Ratings after `g` ends with a typical margin."""
    out = copy.deepcopy(elo)
    out.update(require_abbr(g.home), require_abbr(g.away), TYPICAL_MARGIN if home_won else -TYPICAL_MARGIN)
    return out


def _swings(v: View, now: Dict[str, TeamOdds], sigma: float) -> Dict[int, Tuple[Swing, Swing]]:
    """Per game two runs, home win and home loss: the game is fixed and both ratings are updated, as the next build
    will do. Only the difference to a base run with the same random numbers is used, added to `now`, so the
    current chance always lies between the two."""
    games = upcoming(v)
    if not games:
        return {}
    elo = ratings_now(v.all_final, season=v.current_season)

    def run(ratings: Elo, forced: Dict[int, bool]) -> Dict[str, TeamOdds]:
        return _run(v.season_games, v.all_final, v, sigma, SWING_SIMS, ratings=ratings, forced=forced)

    base = run(elo, {})
    out = {}
    for g in games:
        won, lost = (run(_after(elo, g, r), {g.bdl_id: r}) for r in (True, False))

        def swing(t: str, good: Dict[str, TeamOdds], bad: Dict[str, TeamOdds]) -> Swing:
            up = max(0.0, good[t].playoff - base[t].playoff)        # the wrong sign is noise
            down = max(0.0, base[t].playoff - bad[t].playoff)
            return Swing(min(1.0, now[t].playoff + up), max(0.0, now[t].playoff - down))

        out[g.bdl_id] = (swing(require_abbr(g.home), won, lost), swing(require_abbr(g.away), lost, won))
    return out


# ---------------------------------------------------------------- entry point
def compute_outlook(v: View) -> Optional[Outlook]:
    """None when no regular-season game of the current season is left to play. A play-in or playoff final also ends
    it: a regular-season game that was never resolved must not keep the projection alive."""
    if (not has_remaining(v.season_games, v.current_season)
            or any(g.season == v.current_season and g.season_type != "regular" for g in v.all_final)):
        return None
    sigma = estimate_sigma_full(v.all_final, v.current_season)      # past seasons only: the same for every point
    now = current_odds(v, sigma)
    played = [g.game_date_et for g in v.all_final if counts(g, v.current_season)]
    first_day, last_day = (min(played), max(played)) if played else (None, None)
    # odds by number of finals seen: days without a new final share one state, hence one set of numbers
    seen: Dict[int, Dict[str, TeamOdds]] = {len(v.all_final): now}

    def odds_after(day: dt.date, n: int) -> Dict[str, TeamOdds]:
        games, finals = as_of(v, day)
        if len(finals) not in seen:
            seen[len(finals)] = _run(games, finals, v, sigma, n)
        return seen[len(finals)]

    prev = odds_after(last_day - dt.timedelta(days=1), N_SIMS) if last_day is not None else None
    end = last_day if last_day is not None else data_date(v)       # no result after it, so the odds are of that day
    points = [(d, odds_after(d, TREND_SIMS)) for d in _trend_days(end, first_day)]
    if prev is not None:                                           # so that the trend covers the change pages report
        points.append((last_day - dt.timedelta(days=1), prev))
    points.append((end, now))
    trend = {t: [(d, o[t].playoff) for d, o in points] for t in sorted(TEAM_META)}
    left = sum(g.game_date_et == last_day and g.season == v.current_season and g.season_type == "regular"
               and not g.is_cup_final and not counts(g, v.current_season) for g in v.season_games)
    return Outlook(now=now, prev=prev, last_day=last_day, trend=trend, swings=_swings(v, now, sigma), unfinished=left)


# ---------------------------------------------------------------- helpers for the pages
def whole_pct(p: float) -> int:
    """Whole percent with the rounding of the odds tables, so that differences agree with what is displayed."""
    return int(p * 100 + 0.5)


def has_effect(s: Swing) -> bool:
    """Whether winning or losing makes a visible difference, in displayed whole points."""
    return whole_pct(s.win) - whole_pct(s.lose) >= MIN_MOVE_POINTS


def movers(outlook: Outlook, min_points: int = MIN_MOVE_POINTS, limit: int = MAX_MOVERS) -> List[Mover]:
    """Teams whose playoff chance moved by at least `min_points` whole points over `last_day`, biggest first."""
    if outlook.prev is None:
        return []
    out = []
    for t, o in outlook.now.items():
        before, after = whole_pct(outlook.prev[t].playoff), whole_pct(o.playoff)
        if abs(after - before) >= min_points:
            out.append(Mover(t, before, after, after - before))
    raw = {m.team: abs(outlook.now[m.team].playoff - outlook.prev[m.team].playoff) for m in out}
    out.sort(key=lambda m: (-abs(m.points), -raw[m.team], m.team))
    return out[:limit]


def watch_score(p_home: float, swing: Tuple[Swing, Swing]) -> float:
    """(win-loss gap of both teams added up) x (1 - |2p - 1|): a lot at stake and an open result."""
    home, away = swing
    return ((home.win - home.lose) + (away.win - away.lose)) * (1.0 - abs(2.0 * p_home - 1.0))


def watch_game(candidates: Sequence[Tuple[Game, float]], outlook: Optional[Outlook]) -> Optional[Game]:
    """The most worthwhile game among (game, home win probability) pairs. The caller passes only games that have
    not started and have a prediction. Highest watch_score wins; when no candidate has a swing, the game closest
    to 50/50. Ties go to the earlier tip-off (unknown last), then the lower id."""
    def start(g: Game):
        return (g.tipoff_utc is None, g.tipoff_utc.timestamp() if g.tipoff_utc else 0.0, g.bdl_id)

    swings = outlook.swings if outlook is not None else {}
    scored = [(g, watch_score(p, swings[g.bdl_id])) for g, p in candidates if g.bdl_id in swings]
    if not scored:
        scored = [(g, -abs(2.0 * p - 1.0)) for g, p in candidates]
    return min(scored, key=lambda x: (-x[1], start(x[0])))[0] if scored else None
