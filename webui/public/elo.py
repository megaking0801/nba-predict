"""Elo trend computed on this site's own data (bdl final scores).

Uses the same `jobs.ratings.Elo` class (K, home edge, carry-over) that the model's `elo_diff` uses, applied
in the same order as `ScoreFeatureBuilder`: season change first, emit (pre-game diff), then update.
A score_suspect game (margin None) updates nothing. tests/test_public_logic.py checks parity.
"""
from __future__ import annotations

import copy
import datetime as dt
from typing import Dict, List, Tuple

from jobs.ratings import Elo
from jobs.teams import require_abbr

from webui.public.model import Game

Point = Tuple[dt.date, int, float, str]      # (game date ET, bdl_id, rating after the game, season)


def elo_series(finals: List[Game]) -> Tuple[Dict[int, float], Dict[str, List[Point]]]:
    _, pre, series = elo_build(finals)
    return pre, series


def elo_build(finals: List[Game]) -> Tuple[Elo, Dict[int, float], Dict[str, List[Point]]]:
    """Like elo_series, but also returns the Elo object as it stands after the last final."""
    elo = Elo()
    pre: Dict[int, float] = {}
    series: Dict[str, List[Point]] = {}
    season = None
    for g in sorted(finals, key=lambda x: (x.game_date_et, x.bdl_id)):
        home, away = require_abbr(g.home), require_abbr(g.away)
        if g.season != season:
            if season is not None:
                elo.new_season()
            season = g.season
        pre[g.bdl_id] = elo.diff(home, away)
        if g.margin is not None and not g.score_suspect:
            elo.update(home, away, int(g.margin))
        for abbr in (home, away):
            series.setdefault(abbr, []).append((g.game_date_et, g.bdl_id, elo.get(abbr), g.season))
    return elo, pre, series


def elo_gaps(finals: List[Game], targets: List[Game]) -> Dict[int, float]:
    """Pre-game site Elo gap (home minus away) for each target game, point in time: a target only sees finals
    dated strictly before its own ET date, so neither its own score nor any later game can leak in. A target
    in a season later than the last final seen gets the season carry-over applied to a copy."""
    elo = Elo()
    out: Dict[int, float] = {}
    season = None
    fin = sorted(finals, key=lambda x: (x.game_date_et, x.bdl_id))
    tg = sorted(targets, key=lambda x: (x.game_date_et, x.bdl_id))
    i = 0

    def emit(t: Game) -> None:
        e = elo
        if season is not None and t.season != season:
            e = copy.deepcopy(elo)
            e.new_season()
        out[t.bdl_id] = e.diff(require_abbr(t.home), require_abbr(t.away))

    for g in fin:
        while i < len(tg) and tg[i].game_date_et <= g.game_date_et:
            emit(tg[i])
            i += 1
        home, away = require_abbr(g.home), require_abbr(g.away)
        if g.season != season:
            if season is not None:
                elo.new_season()
            season = g.season
        if g.margin is not None and not g.score_suspect:
            elo.update(home, away, int(g.margin))
    while i < len(tg):
        emit(tg[i])
        i += 1
    return out
