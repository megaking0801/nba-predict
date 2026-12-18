"""Elo-based playoff / title simulation for the current season (stdlib only, no DB).

Ratings are frozen at the last final (the site Elo from webui.public.elo); every remaining regular-season game
(scheduled, live or score-suspect) is a coin flip with
p = Elo.expected_home_win(home, away). Seeds 1-6 go direct, 7-10 play the play-in
(7v8 -> winner seed 7; 9v10; loser(7v8) v winner(9v10) at loser78's home -> winner seed 8). Series are best-of-7
with the higher seed at home in games 1, 2, 5, 7; the Finals' home court goes to the better regular-season record
of that simulation. Standing ties are broken by a per-simulation random order.
"""
from __future__ import annotations

import copy
import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from jobs.ratings import Elo
from jobs.teams import require_abbr

from webui.public.elo import elo_build
from webui.public.model import Game
from webui.public.team_meta import TEAM_META

_HOME_PATTERN = (True, True, False, False, True, False, True)    # higher seed at home in game k (2-2-1-1-1)


@dataclass(frozen=True)
class TeamOdds:
    wins_now: int
    losses_now: int
    exp_w: float
    playoff: float          # reaches the 8-team conference bracket (incl. via play-in)
    r2: float               # wins the first round
    conf_final: float       # wins the second round
    finals: float           # wins the conference final
    title: float            # wins the Finals


def ratings_now(finals: List[Game], season: Optional[str] = None) -> Elo:
    """Site Elo after the last final (same builder as the Elo trend charts).

    If `season` is given and the last final belongs to an earlier season (opening night, no finals yet),
    apply the between-season regression the same way elo_gaps does.
    """
    elo = elo_build(finals)[0]
    if season is not None and finals:
        last = max(finals, key=lambda g: (g.game_date_et, g.bdl_id))
        if last.season != season:
            elo = copy.deepcopy(elo)
            elo.new_season()
    return elo


def _counts_for_record(g: Game, season: str) -> bool:
    return (g.season == season and g.season_type == "regular" and g.status == "final"
            and not g.is_cup_final and not g.score_suspect and g.margin is not None)


def has_remaining(season_games: List[Game], season: str) -> bool:
    """True while any regular-season game of `season` is still to be played (what simulate() would simulate)."""
    return any(g.season == season and g.season_type == "regular" and not g.is_cup_final
               and not _counts_for_record(g, season) for g in season_games)


def simulate(season_games: List[Game], finals: List[Game], season: str, ratings: Elo,
             n: int = 10000, seed: int = 0) -> Dict[str, TeamOdds]:
    teams = sorted(TEAM_META)
    idx = {t: i for i, t in enumerate(teams)}
    nt = len(teams)
    w0, l0 = [0] * nt, [0] * nt
    for g in finals:
        if _counts_for_record(g, season):
            h, a = idx[require_abbr(g.home)], idx[require_abbr(g.away)]
            if g.margin > 0:
                w0[h] += 1
                l0[a] += 1
            else:
                w0[a] += 1
                l0[h] += 1
    rem: List[Tuple[int, int, float]] = []
    for g in season_games:
        # Every regular-season game not already in the record is still to be played: scheduled, live
        # (ingest maps in-progress and postponed games to 'live') and score-suspect finals.
        if (g.season == season and g.season_type == "regular" and not g.is_cup_final
                and not _counts_for_record(g, season)):
            h, a = idx[require_abbr(g.home)], idx[require_abbr(g.away)]
            rem.append((h, a, ratings.expected_home_win(teams[h], teams[a])))

    p_home = [[ratings.expected_home_win(teams[h], teams[a]) if h != a else 0.5 for a in range(nt)]
              for h in range(nt)]
    series_memo: Dict[Tuple[int, int], float] = {}

    def series_p(hi: int, lo: int) -> float:
        """P(higher seed `hi` wins a best-of-7 against `lo`); exact DP over the 2-2-1-1-1 pattern."""
        key = (hi, lo)
        v = series_memo.get(key)
        if v is None:
            ph, pa = p_home[hi][lo], 1.0 - p_home[lo][hi]
            dist = {(0, 0): 1.0}
            for k in range(7):
                p = ph if _HOME_PATTERN[k] else pa
                nd: Dict[Tuple[int, int], float] = {}
                for (a, b), pr in dist.items():
                    if a == 4 or b == 4:
                        nd[(a, b)] = nd.get((a, b), 0.0) + pr
                    else:
                        nd[(a + 1, b)] = nd.get((a + 1, b), 0.0) + pr * p
                        nd[(a, b + 1)] = nd.get((a, b + 1), 0.0) + pr * (1.0 - p)
                dist = nd
            v = sum(pr for (a, _), pr in dist.items() if a == 4)
            series_memo[key] = v
        return v

    conf_teams: Dict[str, List[int]] = {}
    for t in teams:
        conf_teams.setdefault(TEAM_META[t][0], []).append(idx[t])
    confs = list(conf_teams.values())

    rng = random.Random(seed)
    rnd = rng.random
    sum_w = [0] * nt
    c_playoff = [0] * nt
    c_r2, c_cf, c_fin, c_title = [0] * nt, [0] * nt, [0] * nt, [0] * nt

    def play(hi: int, lo: int) -> int:
        return hi if rnd() < series_p(hi, lo) else lo

    for _ in range(n):
        wins = w0[:]
        for h, a, p in rem:
            if rnd() < p:
                wins[h] += 1
            else:
                wins[a] += 1
        for i in range(nt):
            sum_w[i] += wins[i] - w0[i]
        tie = [rnd() for _ in range(nt)]
        champs = []
        for members in confs:
            order = sorted(members, key=lambda i: (-wins[i], tie[i]))
            s = order[:6]
            s7, s8, s9, s10 = order[6:10]
            w78 = s7 if rnd() < p_home[s7][s8] else s8
            l78 = s8 if w78 == s7 else s7
            w910 = s9 if rnd() < p_home[s9][s10] else s10
            seed8 = l78 if rnd() < p_home[l78][w910] else w910
            bracket = s + [w78, seed8]                    # seeds 1..8
            for i in bracket:
                c_playoff[i] += 1
            r1 = [play(bracket[0], bracket[7]), play(bracket[3], bracket[4]),
                  play(bracket[2], bracket[5]), play(bracket[1], bracket[6])]
            rank = {t: k for k, t in enumerate(bracket)}
            for i in r1:
                c_r2[i] += 1
            hi = lambda a, b: (a, b) if rank[a] < rank[b] else (b, a)   # noqa: E731
            sf = [play(*hi(r1[0], r1[1])), play(*hi(r1[2], r1[3]))]
            for i in sf:
                c_cf[i] += 1
            champ = play(*hi(sf[0], sf[1]))
            c_fin[champ] += 1
            champs.append(champ)
        a, b = champs
        if wins[a] < wins[b] or (wins[a] == wins[b] and rnd() < 0.5):   # fresh draw for an even record
            a, b = b, a
        winner = a if rnd() < series_p(a, b) else b
        c_title[winner] += 1

    return {t: TeamOdds(wins_now=w0[i], losses_now=l0[i], exp_w=w0[i] + sum_w[i] / n,
                        playoff=c_playoff[i] / n, r2=c_r2[i] / n, conf_final=c_cf[i] / n,
                        finals=c_fin[i] / n, title=c_title[i] / n)
            for t, i in idx.items()}
