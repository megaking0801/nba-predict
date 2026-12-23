"""Winning and losing streaks (data only). Pure: finals -> streaks, no DB, no HTML. Regular season; the games that
count are those of the standings (standings.counts), so a cup final neither extends nor ends a streak."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Tuple

from jobs.teams import require_abbr

from webui.public.model import Game
from webui.public.standings import counts
from webui.public.team_meta import TEAM_META


@dataclass(frozen=True)
class Streak:
    abbr: str
    season: str
    won: bool
    games: Tuple[Game, ...]             # oldest first

    @property
    def n(self) -> int:
        return len(self.games)


def season_streaks(finals: Iterable[Game], season: str) -> Dict[str, List[Streak]]:
    """Every streak of every team in one season, oldest first; the last one is the current one."""
    runs: Dict[str, List[Tuple[bool, List[Game]]]] = {t: [] for t in TEAM_META}
    for g in sorted((g for g in finals if counts(g, season)), key=lambda x: (x.game_date_et, x.bdl_id)):
        for t, won in ((require_abbr(g.home), g.margin > 0), (require_abbr(g.away), g.margin < 0)):
            if runs[t] and runs[t][-1][0] == won:
                runs[t][-1][1].append(g)
            else:
                runs[t].append((won, [g]))
    return {t: [Streak(t, season, w, tuple(gs)) for w, gs in rs] for t, rs in runs.items()}


def current(streaks: Dict[str, List[Streak]]) -> List[Streak]:
    """The running streak of each team: longest winning first, longest losing last."""
    now = [s[-1] for s in streaks.values() if s]
    return sorted(now, key=lambda s: (-s.n if s.won else s.n, s.abbr))


def longest(streaks: Dict[str, List[Streak]], won: bool) -> List[Streak]:
    """The longest streak(s) of a season, ties included."""
    pool = [s for ss in streaks.values() for s in ss if s.won == won]
    top = max((s.n for s in pool), default=0)
    return [s for s in pool if s.n == top]
