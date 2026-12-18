"""Pure functions: time zones, record counts, team tables, backtest metrics. No DB, no HTML."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from webui.public.model import BtRow, Game, LiveGame

ET = ZoneInfo("America/New_York")
TAIPEI = ZoneInfo("Asia/Taipei")


def season_label(start_year: int) -> str:
    return f"{start_year}-{(start_year + 1) % 100:02d}"


def et_date(now_utc: dt.datetime) -> dt.date:
    return now_utc.astimezone(ET).date()


def taipei(ts: dt.datetime) -> dt.datetime:
    return ts.astimezone(TAIPEI)


# ---------------------------------------------------------------- record (home page)
@dataclass(frozen=True)
class Record:
    n_final: int        # N: final games in the window (no suspect score, no cup final)
    n_scored: int       # M: of those, with a counted pre-game prediction
    right: int
    wrong: int


def record(games: Sequence[Game], live: Sequence[LiveGame], active_model: str,
           lo: dt.date, hi: dt.date) -> Record:
    counted = {g.bdl_id for g in games
               if lo <= g.game_date_et <= hi and g.status == "final"
               and not g.score_suspect and not g.is_cup_final}
    right = wrong = 0
    for lg in live:
        g = lg.game
        if (g.bdl_id in counted and lg.pred.model_name == active_model and lg.pred.eligible
                and lg.counted
                and lg.correct_now is not None):
            if lg.correct_now:
                right += 1
            else:
                wrong += 1
    return Record(len(counted), right + wrong, right, wrong)


def verdict(lg: Optional[LiveGame]) -> Optional[bool]:
    """猜中 / 猜錯 only for a final game with a counted, eligible prediction and a trustworthy score
    (the same rules as the record: no suspect score, no cup final)."""
    if lg is None or not lg.pred.eligible:
        return None
    g = lg.game
    if (g.status == "final" and not g.score_suspect and not g.is_cup_final and lg.counted
            and lg.correct_now is not None):
        return bool(lg.correct_now)
    return None


# ---------------------------------------------------------------- team / game tables
def team_record(finals: Sequence[Game], abbr: str, season: str) -> Tuple[int, int]:
    w = l = 0
    for g in finals:
        if (g.season == season and g.season_type == "regular" and not g.is_cup_final
                and g.status == "final" and not g.score_suspect and g.margin is not None
                and abbr in (g.home, g.away)):
            home_won = g.margin > 0
            if (g.home == abbr) == home_won:
                w += 1
            else:
                l += 1
    return w, l


def _order(g: Game):
    return (g.game_date_et, g.bdl_id)


def last_n(finals: Sequence[Game], abbr: str, n: int = 10) -> List[Game]:
    rows = [g for g in finals if g.status == "final" and abbr in (g.home, g.away)]
    return sorted(rows, key=_order, reverse=True)[:n]


def h2h(finals: Sequence[Game], season: str, a: str, b: str) -> List[Game]:
    rows = [g for g in finals if g.season == season and g.status == "final"
            and {g.home, g.away} == {a, b}]
    return sorted(rows, key=_order)


# ---------------------------------------------------------------- backtest metrics
@dataclass(frozen=True)
class Metrics:
    n: int
    hit: float
    brier: float
    mae: float


def metrics(rows: Sequence[BtRow]) -> Optional[Metrics]:
    if not rows:
        return None
    n = len(rows)
    hit = sum((r.p_home_win > 0.5) == (r.margin > 0) for r in rows) / n
    brier = sum((r.p_home_win - (1.0 if r.margin > 0 else 0.0)) ** 2 for r in rows) / n
    mae = sum(abs(r.pred_margin - r.margin) for r in rows) / n
    return Metrics(n, hit, brier, mae)


def always_home_hit(rows: Sequence[BtRow]) -> Optional[float]:
    if not rows:
        return None
    return sum(r.margin > 0 for r in rows) / len(rows)
