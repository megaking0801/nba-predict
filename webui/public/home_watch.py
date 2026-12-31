"""Home page headline block: the one game most worth watching on the focus day, both teams face to face, with the
playoff chance of each after a win and after a loss. Pure. No candidate -> no block (the caller keeps the plain
headline). Without playoff odds, or when no game moves them, it names the closest game and claims nothing more."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from jobs.score_features import OFF_MARKERS          # postponed games are stored as 'live'; the raw status tells

from webui.public import day_words, pages
from webui.public.model import Game, LiveGame, View
from webui.public.outlook import Outlook, Swing, TYPICAL_MARGIN, has_effect, watch_game
from webui.public.playoffs_page import fmt_odds
from webui.public.render import badge_html, coin_flip, esc, split_pct, team_name, track_html

NOTE = f"贏或輸以 {TYPICAL_MARGIN} 分差試算，其他比賽的結果也會影響機率。沒有計入傷兵。"


@dataclass(frozen=True)
class Watch:
    lg: LiveGame
    matters: bool           # the result moves the playoff chance of at least one of the two teams
    n: int                  # dated games on that Taipei day, without postponed ones
    only: bool              # it is the one game of the day, and no listed game lacks a tip-off time
    started: bool           # some game of the day is already under way or over
    word: str               # 今天 / 明天 / a date


def pick(v: View, games: List[Game], live_by_id: Dict[int, LiveGame], day, outlook: Optional[Outlook]) -> Optional[Watch]:
    """Only games of `day` that have not started and have a prediction can be picked."""
    if v.mode == "none" or day is None:
        return None
    games = [g for g in games if not any(m in (g.status_raw or "").lower() for m in OFF_MARKERS)]
    of_day = [g for g in games if g.tipoff_utc and pages._day(g) == day]
    cands = [(g, live_by_id[g.bdl_id].pred.p_home_win) for g in of_day
             if pages._unstarted(g, v.now_utc) and g.bdl_id in live_by_id and live_by_id[g.bdl_id].pred.eligible]
    swings = outlook.swings if outlook is not None else {}
    moving = [c for c in cands if any(has_effect(s) for s in swings.get(c[0].bdl_id, ()))]
    g = watch_game(moving, outlook) if moving else watch_game(cands, None)
    if g is None:
        return None
    return Watch(live_by_id[g.bdl_id], bool(moving), len(of_day),
                 len(of_day) == 1 and all(x.tipoff_utc for x in games),
                 any(not pages._unstarted(x, v.now_utc) for x in of_day), pages._day_word(day, v))


def _day(w: Watch) -> str:
    return day_words.tag(pages._day(w.lg.game), w.word)


def _headline(w: Watch) -> str:
    g = w.lg.game
    pair = f'<span class="nb">{esc(team_name(g.away))}對{esc(team_name(g.home))}</span>'
    word = _day(w)
    if w.only:
        return f"{word}只有一場：{pair}"
    rest = "接下來" if w.started else ""
    return f'{word}{rest}{"最值得看" if w.matters else "勝率最接近"}：{pair}'


def _effect(abbr: str, now: float, s: Swing, cls: str) -> str:
    head = (f'<p class="d-now">{esc(team_name(abbr))}現在有 <span class="n">{esc(fmt_odds(now))}</span> 機會進季後賽</p>')
    if not has_effect(s):
        return f'<div class="d-e {cls}">{head}<p class="d-flat">這場輸贏影響很小</p></div>'
    return (f'<div class="d-e {cls}">{head}<dl class="d-wl"><div><dt>贏這場</dt><dd class="n">{esc(fmt_odds(s.win))}</dd></div>'
            f'<div class="lo"><dt>輸這場</dt><dd class="n">{esc(fmt_odds(s.lose))}</dd></div></dl></div>')


def block(w: Watch, outlook: Optional[Outlook], linked: bool) -> str:
    """h1, the line with the time, and the face-to-face tile."""
    g, p = w.lg.game, w.lg.pred.p_home_win
    ph, pa = split_pct(p)
    even = coin_flip(p)

    def side(abbr: str, where: str, cls: str) -> str:
        return (f'<div class="d-t {cls}">{badge_html(abbr)}<p class="d-n">{esc(team_name(abbr))}'
                f'<span class="sd">{where}</span></p></div>')

    def pct(own: int, other: int) -> str:
        cls = "n lo" if own < other and not even else "n"
        return f'<b class="{cls}">{own}%</b>'

    effects = note = ""
    if w.matters:
        home_s, away_s = outlook.swings[g.bdl_id]
        effects = (_effect(g.away, outlook.now[g.away].playoff, away_s, "a")
                   + _effect(g.home, outlook.now[g.home].playoff, home_s, "h"))
        note = f"<span>{NOTE}</span>"
    link = f'<a href="{pages.game_path(g)}">這場的完整預測</a>' if linked else ""
    foot = f'<div class="d-f">{note}{link}</div>' if note or link else ""
    count = "" if w.only else f'，{_day(w)}共 <span class="n">{w.n}</span> 場'
    return (f'<h1>{_headline(w)}</h1>'
            f'<p class="when">台北時間 <span class="n">{esc(pages._clock(g))}</span> 開打{count}</p>'
            f'<article class="duel{"" if effects else " flat"}">{side(g.away, "客場", "a")}'
            f'<div class="d-c"><p class="d-k">這場的勝率</p><p class="d-p">{pct(pa, ph)}{pct(ph, pa)}</p>'
            f'{track_html(p, team_name(g.away), team_name(g.home), True)}</div>'
            f'{side(g.home, "主場", "h")}{effects}{foot}</article>')
