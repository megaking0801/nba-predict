"""Conference order by the official NBA rules (nba.com/standings, "Play-In and Playoff Tie-Break Procedures", read
2026-12-23), and the play-in chances of the teams now in places 7 to 10. Pure: finals -> order, no DB.

Rank by winning percentage. Equal teams, first criterion that separates them:
  two teams      head-to-head, division winner, division record (same division only), conference record, record against
                 the postseason-eligible teams of the own conference, of the other conference, point differential
  three or more  division winner, head-to-head among them, division record (all in one division only), conference
                 record, record against the eligible teams of the own conference, point differential
Teams still level after a criterion start again from the top of the list for their number. Division winners are
settled first, without the division-winner criterion. Eligible = a record level with or better than the 10th best of
the conference. The league draws lots when nothing separates teams; here they stay in alphabetical order.

The rules are written for a finished season. During the season a criterion is skipped when one of the teams has no
game that counts for it, a team without a game is no division winner, and point differential is per game."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Callable, Dict, FrozenSet, Iterable, List, Optional, Tuple

from jobs.ratings import Elo
from jobs.teams import require_abbr

from webui.public.model import Game
from webui.public.team_meta import EAST, TEAM_META, WEST

DRAW = "抽籤"
Criterion = Tuple[str, Callable[[str], Optional[Fraction]]]


@dataclass(frozen=True)
class Tie:
    teams: Tuple[str, ...]      # level on winning percentage, in the order they end up in
    by: str                     # the criterion that first separated them; DRAW when none does


@dataclass(frozen=True)
class Seeding:
    order: Dict[str, List[str]]         # conference -> 15 teams
    ties: Dict[str, List[Tie]]          # conference -> its ties, best place first


class _Results:
    def __init__(self, finals: Iterable[Game]):
        self.games: Dict[str, List[Tuple[str, int]]] = {t: [] for t in TEAM_META}      # (opponent, own margin)
        for g in finals:
            h, a = require_abbr(g.home), require_abbr(g.away)
            self.games[h].append((a, g.margin))
            self.games[a].append((h, -g.margin))

    def pct(self, t: str, against: Optional[FrozenSet[str]] = None) -> Optional[Fraction]:
        ms = [m for o, m in self.games[t] if against is None or o in against]
        return Fraction(sum(m > 0 for m in ms), len(ms)) if ms else None

    def diff(self, t: str) -> Optional[Fraction]:
        ms = [m for _, m in self.games[t]]
        return Fraction(sum(ms), len(ms)) if ms else None


def _criteria(teams: List[str], r: _Results, winners: Optional[FrozenSet[str]],
              eligible: Dict[str, FrozenSet[str]]) -> List[Criterion]:
    conf, div, _ = TEAM_META[teams[0]]
    other = WEST if conf == EAST else EAST
    group = frozenset(teams)
    h2h = ("對戰成績", lambda t: r.pct(t, group))
    win = [("分組第一", lambda t: Fraction(t in winners))] if winners is not None else []
    same = all(TEAM_META[t][1] == div for t in teams)
    divs = [("分組戰績", lambda t: r.pct(t, frozenset(x for x in TEAM_META if TEAM_META[x][1] == div)))] if same else []
    rest = [("分區戰績", lambda t: r.pct(t, frozenset(x for x in TEAM_META if TEAM_META[x][0] == conf))),
            ("對本區前 10 名的戰績", lambda t: r.pct(t, eligible[conf]))]
    last = [("得失分差", r.diff)]
    if len(teams) == 2:
        return [h2h] + win + divs + rest + [("對另一區前 10 名的戰績", lambda t: r.pct(t, eligible[other]))] + last
    return win + [h2h] + divs + rest + last


def _split(teams: List[str], r: _Results, winners, eligible) -> Tuple[List[str], str]:
    """(teams in order, the criterion that made the first cut)."""
    if len(teams) == 1:
        return teams, ""
    for name, value in _criteria(teams, r, winners, eligible):
        vals = {t: value(t) for t in teams}
        if None in vals.values() or len(set(vals.values())) == 1:
            continue
        out: List[str] = []
        for x in sorted(set(vals.values()), reverse=True):
            out += _split([t for t in teams if vals[t] == x], r, winners, eligible)[0]
        return out, name
    return sorted(teams), DRAW


def _ranked(teams: List[str], r: _Results, winners, eligible) -> Tuple[List[str], List[Tie]]:
    pct = {t: r.pct(t) or Fraction(0) for t in teams}
    order: List[str] = []
    ties: List[Tie] = []
    for x in sorted(set(pct.values()), reverse=True):
        group, by = _split([t for t in teams if pct[t] == x], r, winners, eligible)
        order += group
        if len(group) > 1:
            ties.append(Tie(tuple(group), by))
    return order, ties


def seeding(finals: Iterable[Game]) -> Seeding:
    """`finals`: only the games that count for the record (standings.counts)."""
    r = _Results(finals)
    confs = {c: [t for t in sorted(TEAM_META) if TEAM_META[t][0] == c] for c in (EAST, WEST)}
    eligible = {}
    for c, ts in confs.items():
        cut = sorted((r.pct(t) or Fraction(0) for t in ts), reverse=True)[9]
        eligible[c] = frozenset(t for t in ts if (r.pct(t) or Fraction(0)) >= cut)
    divisions: Dict[str, List[str]] = {}
    for t in sorted(TEAM_META):
        divisions.setdefault(TEAM_META[t][1], []).append(t)
    firsts = [_ranked(ts, r, None, eligible)[0][0] for ts in divisions.values()]
    winners = frozenset(t for t in firsts if r.games[t])
    done = {c: _ranked(ts, r, winners, eligible) for c, ts in confs.items()}
    return Seeding({c: o for c, (o, _) in done.items()}, {c: t for c, (_, t) in done.items()})


def play_in_chances(four: List[str], elo: Elo, won: Optional[Dict[FrozenSet[str], str]] = None) -> Dict[str, float]:
    """Chance to reach the playoffs for the teams in places 7, 8, 9, 10: 7 hosts 8 (winner in), 9 hosts 10 (loser
    out), then the loser of the first hosts the winner of the second. `won`: pair -> winner of the games already
    played; with all three played every chance is exactly 1 or 0."""
    s7, s8, s9, s10 = four

    def p(home: str, away: str) -> float:
        winner = (won or {}).get(frozenset((home, away)))
        return elo.expected_home_win(home, away) if winner is None else float(winner == home)

    a, b = p(s7, s8), p(s9, s10)
    last7 = b * p(s7, s9) + (1 - b) * p(s7, s10)
    last8 = b * p(s8, s9) + (1 - b) * p(s8, s10)
    return {s7: a + (1 - a) * last7, s8: (1 - a) + a * last8,
            s9: b * (a * (1 - p(s8, s9)) + (1 - a) * (1 - p(s7, s9))),
            s10: (1 - b) * (a * (1 - p(s8, s10)) + (1 - a) * (1 - p(s7, s10)))}
