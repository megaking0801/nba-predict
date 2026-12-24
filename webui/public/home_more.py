"""Home page, between the game to watch and the list of games: today's guess-the-team question, up to two facts and the
streak run game, each leading to its page. Pure: View -> HTML. What is not news is left out: no question, a streak under three games, no
team whose record clearly flatters it. The card carries the questions of the next two days, like the game page."""
from __future__ import annotations

import datetime as dt
import json
from typing import List

from webui.public import guess, overrated, streaks
from webui.public.guess_page import AHEAD, GUESS_PATH
from webui.public.model import View
from webui.public.overrated import OVERRATED_PATH
from webui.public.playoffs import has_remaining
from webui.public.render import badge_html, esc, team_name
from webui.public.run_page import NAME, RUN_PATH
from webui.public.stats import taipei
from webui.public.streaks_page import STREAKS_PATH, names, word

MIN_STREAK = 3

SCRIPT = ('<script id="more-js">(function(){var P=__DAYS__,d=Math.floor((Date.now()+288e5)/864e5),a=document.getElementById("hm-g");'
          'P.forEach(function(x){if(x.d===d){a.children[0].textContent=x.t;a.children[1].innerHTML=x.q}})})();</script>')


def _title(p: guess.Puzzle) -> str:
    return f"每日猜球隊，第 {p.number} 題"


def _question(p: guess.Puzzle) -> str:
    return f"{p.clues[0]}。是哪一隊？"


def _game(v: View) -> str:
    today = taipei(v.now_utc).date()
    now = guess.puzzle(v, today)
    if now is None:
        return ""
    ps = [now] + [p for p in (guess.puzzle(v, today + dt.timedelta(days=k)) for k in range(1, AHEAD + 1)) if p is not None]
    days = [dict(d=(p.day - dt.date(1970, 1, 1)).days, t=_title(p), q=_question(p)) for p in ps]
    data = json.dumps(days, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return (f'<a class="hm-g" id="hm-g" href="{GUESS_PATH}"><span>{_title(now)}</span><b>{_question(now)}</b><em>開始猜</em></a>'
            + SCRIPT.replace("__DAYS__", data))


def _fact(path: str, abbr: str, head: str, more: str) -> str:
    return f'<a href="{path}">{badge_html(abbr)}<span><b>{esc(head)}</b>{esc(more)}</span></a>'


def _facts(v: View) -> List[str]:
    out = []
    season = v.current_season
    now = streaks.current(streaks.season_streaks(v.all_final, season))
    if now and has_remaining(v.season_games, season):
        top = max(s.n for s in now)
        best = [s for s in now if s.n == top and s.won] or [s for s in now if s.n == top]
        if top >= MIN_STREAK:
            head = f"{names(best)}{'都是' if len(best) > 1 else ''} {word(top, best[0].won)}"
            out.append(_fact(STREAKS_PATH, best[0].abbr, head, "看 30 隊連勝連敗榜"))
    if overrated.has_overrated(v):
        r = overrated.rows(v.all_final, season)[0]
        if r.gap >= overrated.BIG:
            out.append(_fact(OVERRATED_PATH, r.abbr, f"照得失分，{team_name(r.abbr)}該有 {r.expected:.0f} 勝，不是 {r.w} 勝", "看誰的戰績被高估"))
    return out


def _run() -> str:
    return f'<a class="run-in" href="{RUN_PATH}"><b>{NAME}</b><span>選五個球星，連贏 10 支真實的 NBA 球隊</span><em>開始玩</em></a>'


def block(v: View) -> str:
    game, facts = _game(v), _facts(v)
    cls = "hm" if game and facts else "hm one"
    side = f'<div class="hm-f">{"".join(facts)}</div>' if facts else ""
    return f'<section class="{cls}"><h2 class="vh">小遊戲與今天的話題</h2>{game}{side}{_run()}</section>'
