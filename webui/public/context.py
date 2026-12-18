"""Pre-game background facts for a game, computed only from finals dated strictly before the game's ET date.

Point in time by construction: nothing from the game itself or any later game is read. Facts are plain
statements (never reasons or picks); a fact that cannot be computed is skipped. No model internals.
"""
from __future__ import annotations

import bisect
from typing import Dict, List, Sequence, Tuple

from webui.public.elo import elo_gaps
from webui.public.model import Game
from webui.public.render import team_name
from webui.public.stats import team_record

MAX_REST_DAYS = 10          # longer gaps (all-star break, new season) are not worth stating
MIN_LAST_N = 5



def _fmt_wl(r) -> str:
    """W–L with word joiners so a line never breaks inside the record (e.g. "5–" / "3")."""
    return f"{r[0]}\u2060–\u2060{r[1]}"

def _wl(games: Sequence[Game], abbr: str):
    w = l = 0
    for g in games:
        if g.margin is None or g.score_suspect:
            continue
        if (g.margin > 0) == (g.home == abbr):
            w += 1
        else:
            l += 1
    return w, l


class Context:
    def __init__(self, finals: Sequence[Game], targets: Sequence[Game]):
        self.by_team: Dict[str, List[Game]] = {}
        for g in sorted((x for x in finals if x.status == "final"), key=lambda x: (x.game_date_et, x.bdl_id)):
            for ab in (g.home, g.away):
                self.by_team.setdefault(ab, []).append(g)
        self.dates = {ab: [g.game_date_et for g in gs] for ab, gs in self.by_team.items()}
        self.gaps = elo_gaps(list(finals), list(targets))

    def prior(self, abbr: str, g: Game) -> List[Game]:
        """The team's finals dated strictly before g's ET date."""
        gs = self.by_team.get(abbr, [])
        return gs[:bisect.bisect_left(self.dates.get(abbr, []), g.game_date_et)]

    def facts(self, g: Game) -> List[str]:
        """Ordered facts: Elo gap, back-to-back, last N, season record, rest days."""
        return [t for _, t in self.facts_by_family(g)]

    def facts_by_family(self, g: Game) -> List[Tuple[str, str]]:
        """Same facts as facts(), each tagged with its family key (elo, b2b, form, season, rest)."""
        h, a = g.home, g.away
        hn, an = team_name(h), team_name(a)
        ph, pa = self.prior(h, g), self.prior(a, g)
        out: List[Tuple[str, str]] = []
        gap = self.gaps.get(g.bdl_id)
        if gap is not None and (ph or pa):
            n = int(round(abs(gap)))
            out.append(("elo", "兩隊 Elo 幾乎相同" if n == 0 else f"{hn if gap > 0 else an} Elo 高 {n} 分"))
        rest: Dict[str, int] = {}
        for ab, pr in ((a, pa), (h, ph)):
            if pr:
                d = (g.game_date_et - pr[-1].game_date_et).days
                if 1 <= d <= MAX_REST_DAYS:
                    rest[ab] = d
        b2b = [team_name(ab) for ab in (a, h) if rest.get(ab) == 1]
        if b2b:
            out.append(("b2b", "；".join(f"{n}連兩天出賽" for n in b2b)))
        la, lh = pa[-10:], ph[-10:]
        wa, wh = _wl(la, a), _wl(lh, h)
        k = min(sum(wa), sum(wh))
        if k >= MIN_LAST_N:
            wa, wh = _wl(pa[-k:], a), _wl(ph[-k:], h)
            out.append(("form", f"近 {k} 場：{an} {_fmt_wl(wa)}，{hn} {_fmt_wl(wh)}"))
        ra, rh = team_record(pa, a, g.season), team_record(ph, h, g.season)
        if sum(ra) and sum(rh):
            out.append(("season", f"本季戰績：{an} {_fmt_wl(ra)}，{hn} {_fmt_wl(rh)}"))
        if len(rest) == 2 and not b2b:
            out.append(("rest", f"休息天數：{an} {rest[a] - 1} 天，{hn} {rest[h] - 1} 天"))
        return out
