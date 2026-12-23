"""One team's season schedule in Taiwan time (data only). Pure: View -> rows, no DB, no HTML."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from jobs.ratings import Elo
from jobs.teams import require_abbr

from webui.public.model import Game, View
from webui.public.render import split_pct
from webui.public.stats import taipei
from webui.public.team_meta import TEAM_META


@dataclass(frozen=True)
class Item:
    game: Game
    day: dt.date                    # Taipei date (ET date when the tip-off time is unknown)
    clock: Optional[str]            # Taipei "HH:MM"
    home: bool
    opp: str
    won: Optional[bool]             # None: not played, or the score is not trusted
    p: Optional[float]              # chance to win a game that has not started
    pct: Optional[int]              # the same, rounded like the game page (the two teams add up to 100)
    published: bool                 # p is the prediction on the game page, not an estimate from today's ratings
    second_night: bool              # the team also played the day before

    @property
    def upcoming(self) -> bool:
        return self.p is not None


def published(v: View) -> Dict[int, float]:
    """Home win chance of the games that have a public prediction (the number on their page)."""
    return {lg.game.bdl_id: lg.pred.p_home_win for lg in v.window_live if lg.pred.eligible} if v.mode != "none" else {}


def not_started(g: Game, v: View) -> bool:
    return g.status == "scheduled" and (g.tipoff_utc > v.now_utc if g.tipoff_utc else g.game_date_et >= v.today_et)


def home_chance(g: Game, preds: Dict[int, float], elo: Elo) -> float:
    """The published prediction, or today's ratings for a later game. Replayed on 2016-17 to 2025-26 (without 2019-20):
    ratings frozen 61 to 130 days before a game picked 63.4% of the winners, 0 to 2 days before 63.7%."""
    p = preds.get(g.bdl_id)
    return elo.expected_home_win(require_abbr(g.home), require_abbr(g.away)) if p is None else p


def taipei_day(g: Game) -> dt.date:
    return taipei(g.tipoff_utc).date() if g.tipoff_utc else g.game_date_et


def items(v: View, abbr: str, elo: Elo) -> List[Item]:
    preds = published(v)
    mine = sorted((g for g in v.season_games if g.season == v.current_season
                   and abbr in (require_abbr(g.home), require_abbr(g.away))),
                  key=lambda g: (g.game_date_et, g.bdl_id))
    out, before = [], None
    for g in mine:
        h, a = require_abbr(g.home), require_abbr(g.away)
        home = h == abbr
        t = taipei(g.tipoff_utc) if g.tipoff_utc else None
        ahead = not_started(g, v)
        ph = home_chance(g, preds, elo) if ahead else None
        ok = g.status == "final" and g.margin is not None and not g.score_suspect
        out.append(Item(g, taipei_day(g), t.strftime("%H:%M") if t else None, home, a if home else h,
                        ((g.margin > 0) == home) if ok else None, None if ph is None else (ph if home else 1 - ph),
                        None if ph is None else split_pct(ph)[0 if home else 1],
                        ahead and g.bdl_id in preds,
                        before is not None and (g.game_date_et - before).days == 1))
        before = g.game_date_et
    return out


def hardest_first(v: View, elo: Elo) -> List[Tuple[str, float]]:
    """Teams by how hard the rest of their regular season is: the average chance an average team would have to lose
    those games, home court included."""
    base = sum(elo.get(t) for t in TEAM_META) / len(TEAM_META)
    loss: Dict[str, List[float]] = {t: [] for t in TEAM_META}
    for g in v.season_games:
        if g.season == v.current_season and g.season_type == "regular" and g.status == "scheduled":
            h, a = require_abbr(g.home), require_abbr(g.away)
            loss[h].append(1.0 / (1.0 + 10.0 ** ((base + elo.hca - elo.get(a)) / 400.0)))
            loss[a].append(1.0 / (1.0 + 10.0 ** ((base - elo.hca - elo.get(h)) / 400.0)))
    return sorted(((t, sum(x) / len(x)) for t, x in loss.items() if x), key=lambda y: (-y[1], y[0]))
