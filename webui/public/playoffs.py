"""Elo-based playoff / title simulation for the current season (stdlib only, no DB).

Ratings are frozen at the last final (the site Elo from webui.public.elo); every remaining regular-season game
(scheduled, live or score-suspect) is a coin flip with
p = Elo.expected_home_win(home, away). Seeds 1-6 go direct, 7-10 play the play-in
(7v8 -> winner seed 7; 9v10; loser(7v8) v winner(9v10) at loser78's home -> winner seed 8). Series are best-of-7
with the higher seed at home in games 1, 2, 5, 7; the Finals' home court goes to the better regular-season record
of that simulation. Standing ties are broken by a per-simulation random order.

Rating uncertainty (`sigma_full` > 0): each simulation draws an end-of-season offset e ~ N(0, sigma^2) per team,
sigma = sigma_full * sqrt(share of regular-season games still to play). Remaining regular-season games use
rating + e/2 (mean of a random-walk bridge), the play-in and playoffs rating + e. `estimate_sigma_full` sizes
sigma_full from past seasons' Elo drift. sigma_full = 0 (the default) is the frozen-rating model.
"""
from __future__ import annotations

import copy
import math
import random
import statistics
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


def fast_home_win(rating_home: float, rating_away: float, hca: float) -> float:
    """Home win probability from two ratings: the formula of jobs.ratings.Elo.expected_home_win."""
    return 1.0 / (1.0 + 10.0 ** (-(rating_home + hca - rating_away) / 400.0))


_SERIES_STATES = tuple(tuple((a, k - a) for a in range(max(0, k - 3), min(3, k) + 1)) for k in range(7))


def series_win_fast(ph: float, pa: float) -> float:
    """P(higher seed wins a best-of-7), 2-2-1-1-1 (ph: its home games, pa: its road games); a 4x4 grid DP."""
    f = [[0.0] * 4 for _ in range(4)]
    f[0][0] = 1.0
    win = 0.0
    for k in range(7):
        p = ph if _HOME_PATTERN[k] else pa
        for a, b in _SERIES_STATES[k]:
            pr = f[a][b]
            if a == 3:
                win += pr * p
            else:
                f[a + 1][b] += pr * p
            if b < 3:
                f[a][b + 1] += pr * (1.0 - p)
    return win


def simulate(season_games: List[Game], finals: List[Game], season: str, ratings: Elo,
             n: int = 10000, seed: int = 0, sigma_full: float = 0.0,
             forced: Optional[Dict[int, bool]] = None) -> Dict[str, TeamOdds]:
    """Odds per team. `forced` (optional) fixes remaining games by bdl_id: True = the home team wins. Runs that pass
    it, {} included, use the same random numbers for the same season, so that the difference between two of them
    carries far less noise than two independent runs."""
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
    fixed: List[Tuple[int, bool]] = []            # (index in rem, home team wins)
    for g in season_games:
        # Every regular-season game not already in the record is still to be played: scheduled, live
        # (ingest maps in-progress and postponed games to 'live') and score-suspect finals.
        if (g.season == season and g.season_type == "regular" and not g.is_cup_final
                and not _counts_for_record(g, season)):
            h, a = idx[require_abbr(g.home)], idx[require_abbr(g.away)]
            if forced and g.bdl_id in forced:
                fixed.append((len(rem), forced[g.bdl_id]))
            rem.append((h, a, ratings.expected_home_win(teams[h], teams[a])))

    p_home = [[ratings.expected_home_win(teams[h], teams[a]) if h != a else 0.5 for a in range(nt)]
              for h in range(nt)]
    series_memo: Dict[Tuple[int, int], float] = {}
    use_sig = sigma_full > 0.0
    n_rem = len(rem)
    n_played = sum(w0)
    f_left = n_rem / (n_rem + n_played) if (n_rem + n_played) else 0.0
    sig = sigma_full * math.sqrt(f_left)
    base = [ratings.get(t) for t in teams]
    c_hca = 10.0 ** (ratings.hca / 400.0)
    qp = [0.0] * nt           # 10^(rating_playoff/400) of the current simulation (sigma > 0 only)
    cq = [0.0] * nt           # c_hca * qp

    def p_home_po(h: int, a: int) -> float:
        """P(home wins) for the play-in / playoffs: the frozen matrix, or this simulation's offset ratings."""
        return cq[h] / (cq[h] + qp[a]) if use_sig else p_home[h][a]

    def series_p(hi: int, lo: int) -> float:
        """P(higher seed `hi` wins a best-of-7 against `lo`); exact DP over the 2-2-1-1-1 pattern."""
        key = (hi, lo)
        v = series_memo.get(key)
        if v is None:
            ph, pa = p_home_po(hi, lo), 1.0 - p_home_po(lo, hi)
            if use_sig:
                v = series_win_fast(ph, pa)
            else:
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
        if use_sig:
            off = [rng.gauss(0.0, sig) for _ in range(nt)]
            qr = [c_hca * 10.0 ** ((base[i] + off[i] / 2.0) / 400.0) for i in range(nt)]
            qa = [10.0 ** ((base[i] + off[i] / 2.0) / 400.0) for i in range(nt)]
            won = [rnd() < qr[h] / (qr[h] + qa[a]) for h, a, _p in rem]
            qp[:] = [10.0 ** ((base[i] + off[i]) / 400.0) for i in range(nt)]
            cq[:] = [c_hca * x for x in qp]
            series_memo.clear()
        else:
            won = [rnd() < p for _h, _a, p in rem]
        for k, home_won in fixed:
            won[k] = home_won
        for (h, a, _p), home_won in zip(rem, won):
            wins[h if home_won else a] += 1
        for i in range(nt):
            sum_w[i] += wins[i] - w0[i]
        tie = [rnd() for _ in range(nt)]
        champs = []
        for members in confs:
            order = sorted(members, key=lambda i: (-wins[i], tie[i]))
            s = order[:6]
            s7, s8, s9, s10 = order[6:10]
            w78 = s7 if rnd() < p_home_po(s7, s8) else s8
            l78 = s8 if w78 == s7 else s7
            w910 = s9 if rnd() < p_home_po(s9, s10) else s10
            seed8 = l78 if rnd() < p_home_po(l78, w910) else w910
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
        # fresh draw for an even record; with `forced` it is always drawn, so that every season uses equally many
        coin = rnd() if forced is not None or wins[a] == wins[b] else 1.0
        if wins[a] < wins[b] or (wins[a] == wins[b] and coin < 0.5):
            a, b = b, a
        winner = a if rnd() < series_p(a, b) else b
        c_title[winner] += 1

    return {t: TeamOdds(wins_now=w0[i], losses_now=l0[i], exp_w=w0[i] + sum_w[i] / n,
                        playoff=c_playoff[i] / n, r2=c_r2[i] / n, conf_final=c_cf[i] / n,
                        finals=c_fin[i] / n, title=c_title[i] / n)
            for t, i in idx.items()}


# ---------------------------------------------------------------- rating-drift estimate
SIGMA_CHECKPOINTS = (0.2, 0.35, 0.5, 0.65, 0.8)
_MARGIN_SD = 12.0          # NBA game-margin spread used to turn an Elo win probability into simulated margins
_SIM_REPS = 8

# per season, per checkpoint: (sum of squared observed rating changes, same for simulated, team count)
SigmaParts = Dict[str, Dict[float, Tuple[float, float, int]]]


def _regular(g: Game) -> bool:
    return g.season_type == "regular" and not g.is_cup_final


_MIN_SEASON_GAMES = 500          # a past season counts only with a full-size regular season (2019-20 had 971)


def sigma_parts(finals: List[Game], skip_season: Optional[str] = None, reps: int = _SIM_REPS,
                seed: int = 0) -> SigmaParts:
    """Per complete past season (one that has playoff games) and checkpoint p: how much the site Elo of each
    team moved between the checkpoint (p of the regular-season games played) and the end of the regular season,
    and how much it would move from game randomness alone if the true strength stayed at the checkpoint
    rating (the remaining real schedule simulated `reps` times with margins ~ N(mu(p_win), 12))."""
    fin = sorted(finals, key=lambda x: (x.game_date_et, x.bdl_id))
    regs: Dict[str, List[int]] = {}
    complete = set()
    for g in fin:
        if _regular(g):
            regs.setdefault(g.season, []).append(g.bdl_id)
        elif g.season_type != "regular":
            complete.add(g.season)
    want = {}                                    # season -> {game count after which to snapshot: label}
    for s, ids in regs.items():
        if s in complete and s != skip_season and len(ids) >= _MIN_SEASON_GAMES:
            want[s] = {max(1, round(p * len(ids))): p for p in SIGMA_CHECKPOINTS}
            want[s][len(ids)] = 1.0
    elo = Elo()
    season = None
    seen = 0
    snaps: Dict[str, Dict[float, Dict[str, float]]] = {}
    rest: Dict[str, Dict[float, List[Tuple[str, str]]]] = {}
    sched: Dict[str, List[Tuple[str, str]]] = {}
    for g in fin:
        if g.season != season:
            if season is not None:
                elo.new_season()
            season, seen = g.season, 0
        home, away = require_abbr(g.home), require_abbr(g.away)
        if g.margin is not None and not g.score_suspect:
            elo.update(home, away, int(g.margin))
        if _regular(g) and season in want:
            seen += 1
            sched.setdefault(season, []).append((home, away))
            p = want[season].get(seen)
            if p is not None:
                snaps.setdefault(season, {})[p] = dict(elo.ratings)
                rest.setdefault(season, {})[p] = []          # filled below once the schedule is complete
    rng = random.Random(seed)
    nd = statistics.NormalDist()
    out: SigmaParts = {}
    for s, by_p in snaps.items():
        end = by_p[1.0]
        games = sched[s]
        out[s] = {}
        for p in SIGMA_CHECKPOINTS:
            chk = by_p[p]
            k = max(1, round(p * len(games)))
            left = games[k:]
            teams = sorted(set(chk) & set(end))
            obs = sum((end[t] - chk[t]) ** 2 for t in teams)
            e0 = Elo()
            e0.ratings = dict(chk)
            mu = [_MARGIN_SD * nd.inv_cdf(min(max(e0.expected_home_win(h, a), 1e-6), 1 - 1e-6)) for h, a in left]
            sim = 0.0
            for _ in range(reps):
                e = Elo()
                e.ratings = dict(chk)
                for (h, a), m in zip(left, mu):
                    mg = int(round(m + _MARGIN_SD * rng.gauss(0.0, 1.0)))
                    e.update(h, a, mg if mg != 0 else 1)
                sim += sum((e.get(t) - chk[t]) ** 2 for t in teams)
            out[s][p] = (obs, sim / reps, len(teams))
    return out


def fit_sigma_full(parts: SigmaParts, exclude: Tuple[str, ...] = ()) -> float:
    """sigma_full from sigma_parts: sigma_extra(p) = sqrt(max(0, sigma_obs^2 - sigma_sim^2)) (the part of the
    observed rating movement that game randomness alone does not produce), pooled over seasons, fitted as
    sigma_extra(p) ~ sigma_full * sqrt(1 - p) by least squares through the origin. 0.0 with < 2 seasons."""
    seasons = [s for s in parts if s not in exclude]
    if len(seasons) < 2:
        return 0.0
    num = den = 0.0
    for p in SIGMA_CHECKPOINTS:
        n = sum(parts[s][p][2] for s in seasons)
        obs = sum(parts[s][p][0] for s in seasons) / n
        sim = sum(parts[s][p][1] for s in seasons) / n
        x = math.sqrt(1.0 - p)
        num += x * math.sqrt(max(0.0, obs - sim))
        den += x * x
    return num / den


def estimate_sigma_full(finals: List[Game], current_season: str) -> float:
    """Rating drift (Elo points over a whole season) from every complete season before `current_season`."""
    return fit_sigma_full(sigma_parts(finals, skip_season=current_season))
