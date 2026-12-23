"""Top block of a team page: can this team still reach the playoffs? One answer, its place on the conference
ladder and what changes it. Pure. Every fact is left out when its data is missing (opening day, long breaks)."""
from __future__ import annotations

import datetime as dt
from typing import List, Optional

from webui.public import pages
from webui.public.model import Game, View
from webui.public.outlook import MIN_MOVE_POINTS, N_SIMS, Outlook, TREND_DAYS, TREND_STEP_DAYS, has_effect, whole_pct
from webui.public.playoffs_page import SPOTS, fmt_odds
from webui.public.render import badge_html, esc, fmt_tipoff, split_pct, team_name
from webui.public.team_meta import TEAM_META

# lowest displayed percent -> the answer; below the last one the season is as good as over
ANSWERS = ((99, "幾乎沒問題"), (80, "機會很大"), (60, "進得去的機會比較大"), (41, "一半一半"),
           (15, "還有救，但不容易"), (3, "只剩一點機會"), (0, "幾乎沒機會了"))
MIN_TREND_RANGE = 0.10


def answer(p: float) -> str:
    return next(text for lo, text in ANSWERS if whole_pct(p) >= lo)


def _taipei(d: dt.date) -> str:
    """A US game day is the next calendar day in Taipei."""
    d += dt.timedelta(days=1)
    return f"{d.month}/{d.day}"


def _fact(k: str, val: str, s: str = "") -> str:
    return f'<div><p class="k">{k}</p><p class="v">{val}</p>' + (f'<p class="s">{s}</p>' if s else "") + "</div>"


def next_game(v: View, abbr: str) -> Optional[Game]:
    """The next game of the season schedule that has not started, however far away."""
    cands = [g for g in v.season_games if g.season == v.current_season and abbr in (g.home, g.away)
             and g.status == "scheduled" and g.game_date_et >= v.today_et
             and (g.tipoff_utc is None or g.tipoff_utc > v.now_utc)]
    return min(cands, key=lambda g: (g.game_date_et, g.tipoff_utc is None, g.tipoff_utc, g.bdl_id), default=None)


def _next_fact(abbr: str, v: View, o: Outlook, g: Optional[Game], page_ids: set) -> str:
    if g is None:
        return ""
    home = g.home == abbr
    when = esc(fmt_tipoff(g.tipoff_utc)) if g.tipoff_utc else f"{_taipei(g.game_date_et)}，時間未定"
    text = ""
    if g.bdl_id in o.swings:
        s = o.swings[g.bdl_id][0 if home else 1]
        if has_effect(s):
            text = f"贏了約 {esc(fmt_odds(s.win))}，輸了約 {esc(fmt_odds(s.lose))}，其他比賽也會影響。"
        else:
            text = "這場輸贏幾乎不影響季後賽機率。"
            lg = next((x for x in v.window_live if x.game.bdl_id == g.bdl_id), None)
            if lg is not None and v.mode != "none" and lg.pred.eligible:
                text += f"{esc(team_name(abbr))}這場勝率 {split_pct(lg.pred.p_home_win)[0 if home else 1]}%。"
    if g.bdl_id in page_ids:
        text += f' <a href="{pages.game_path(g)}">看這場預測</a>'
    return _fact("下一場（台北時間）", f'{when}<br>{"主場" if home else "客場"}打{esc(team_name(g.away if home else g.home))}', text)


def _change_fact(abbr: str, v: View, o: Outlook) -> str:
    if o.prev is None or o.last_day is None:
        return ""
    was, now = whole_pct(o.prev[abbr].playoff), whole_pct(o.now[abbr].playoff)
    label = f"和 {_taipei(o.last_day)} 比賽前比"
    left = f"這天還有 {o.unfinished} 場沒有賽果。" if o.unfinished else ""
    if abs(now - was) < MIN_MOVE_POINTS:
        return _fact(label, "差不多", f"變動不到 {MIN_MOVE_POINTS} 個百分點。{left}")
    played = any(abbr in (g.home, g.away) and g.game_date_et == o.last_day for g in v.season_games)
    why = "" if played else f"{esc(team_name(abbr))}那天沒比賽，是別隊的結果造成的。"
    return _fact(label, f'{"多" if now > was else "少"} {abs(now - was)} 個百分點',
                 f'從 {esc(fmt_odds(o.prev[abbr].playoff))} {"升到" if now > was else "降到"} {esc(fmt_odds(o.now[abbr].playoff))}。{why}{left}')


def _wins_fact(abbr: str, v: View, o: Outlook) -> str:
    x = o.now[abbr]
    total = sum(abbr in (g.home, g.away) and g.season == v.current_season and g.season_type == "regular"
                and not g.is_cup_final for g in v.season_games)
    return _fact("整季預期", f"{x.exp_w:.1f} 勝",
                 f"目前 {x.wins_now} 勝 {x.losses_now} 敗，還剩 {total - x.wins_now - x.losses_now} 場。")


def _more_fact(abbr: str, o: Outlook) -> str:
    """How far a safe team may go; for the others the range of the last weeks when there was one."""
    x = o.now[abbr]
    if whole_pct(x.playoff) >= ANSWERS[0][0]:
        return _fact("能走多遠", f"進第二輪 {esc(fmt_odds(x.r2))}", f"奪冠機率 {esc(fmt_odds(x.title))}。")
    trend = o.trend.get(abbr, [])
    if not trend:
        return ""
    hi, lo = max(trend, key=lambda t: t[1]), min(trend, key=lambda t: t[1])
    if hi[1] - lo[1] < MIN_TREND_RANGE:
        return ""
    full = (trend[-1][0] - trend[0][0]).days >= TREND_DAYS
    return _fact("最近六週" if full else "開季以來",
                 f"最高 {esc(fmt_odds(hi[1]))}，最低 {esc(fmt_odds(lo[1]))}",
                 f"最高在 {_taipei(hi[0])}，最低在 {_taipei(lo[0])}。每 {TREND_STEP_DAYS} 天算一次。")


def _ranked(abbr: str, o: Outlook) -> List[str]:
    """The conference in the order of the /playoffs/ table."""
    conf = TEAM_META[abbr][0]
    return sorted((t for t in o.now if TEAM_META[t][0] == conf),
                  key=lambda t: (-o.now[t].playoff, -o.now[t].exp_w, t))


def _ladder(abbr: str, o: Outlook, opponent: Optional[str]) -> str:
    """The rungs between the team and the cut line plus two on each side; the other teams in one line each."""
    order = _ranked(abbr, o)
    me = order.index(abbr) + 1
    lo, hi = max(1, min(me, SPOTS) - 2), min(len(order), max(me, SPOTS + 1) + 2)
    other = SPOTS + 1 if me <= SPOTS else SPOTS                     # the place just across the line
    gap = o.now[abbr].exp_w - o.now[order[other - 1]].exp_w
    name = esc(team_name(abbr))
    dist = (f"{name}和第 {other} 名預期勝場差不多" if abs(gap) < 1
            else f'{name}預估比第 {other} 名{"多" if gap > 0 else "少"}約 {abs(gap):.0f} 勝')
    rows = []
    for i, t in enumerate(order[lo - 1:hi], lo):
        who = esc(team_name(t)) if t == abbr else f'<a class="rl" href="{pages.team_path(t)}">{esc(team_name(t))}</a>'
        tag = '<span class="tg">下一場對手</span>' if t == opponent else ""
        cls = " ".join(c for c in ("me" if t == abbr else "", "in" if i <= SPOTS else "") if c)
        rows.append(f'<li class="{cls}"><span class="r n">{i}</span>{badge_html(t)}'
                    f'<span class="w"><span>{who}</span>{tag}</span><b class="p n">{esc(fmt_odds(o.now[t].playoff))}</b></li>')
        if i == SPOTS:
            rows.append(f'<li class="ct"><b>線以上是最可能進的 {SPOTS} 隊</b><span>{dist}</span></li>')

    def names(ts: List[str]) -> str:
        return "、".join(esc(team_name(t)) for t in ts)

    above = f'<p class="lad-r">{"第 1 名" if lo == 2 else f"前 {lo - 1} 名"}：{names(order[:lo - 1])}</p>' if lo > 1 else ""
    below = f'<p class="lad-r">再下面：{names(order[hi:])}</p>' if hi < len(order) else ""
    return (f'<section class="to-l"><h2>{esc(TEAM_META[abbr][0])}預估名次</h2><p class="cap">依進季後賽機率排，不是目前排名。</p>'
            f'{above}<ol class="lad">{"".join(rows)}</ol>{below}</section>')


def summary(abbr: str, o: Outlook) -> str:
    """First sentence of the meta description: the playoff chance as a count, since descriptions carry no percentage."""
    n = round(o.now[abbr].playoff * N_SIMS)
    how = "每一次都進季後賽" if n == N_SIMS else "沒有一次進季後賽" if n == 0 else f"有 {n:,} 次進季後賽"
    return f"把剩下的賽程模擬 {N_SIMS:,} 次，{team_name(abbr)}{how}。"


def block(abbr: str, v: View, o: Outlook, page_ids: set) -> str:
    name, x = esc(team_name(abbr)), o.now[abbr]
    n = round(x.playoff * N_SIMS)
    how = ("每一次都進季後賽" if n == N_SIMS else "沒有一次進季後賽" if n == 0
           else f'有 <span class="n">{n:,}</span> 次進季後賽')
    g = next_game(v, abbr)
    opponent = (g.away if g.home == abbr else g.home) if g is not None else None
    facts = _next_fact(abbr, v, o, g, page_ids) + _change_fact(abbr, v, o) + _wins_fact(abbr, v, o) + _more_fact(abbr, o)
    return (f'<div class="to-h">{badge_html(abbr)}<h1>{name}進得了季後賽嗎？</h1></div>'
            f'<div class="to"><div class="to-a"><p class="ans">{answer(x.playoff)}</p><p class="hg n">{esc(fmt_odds(x.playoff))}</p>'
            f'<p class="cap">把剩下的賽程模擬 <span class="n">{N_SIMS:,}</span> 次，{name}{how}。</p></div>'
            f'{_ladder(abbr, o, opponent)}<div class="to-f"><div class="fs">{facts}</div>'
            '<p class="tlim">只用比分和賽程推算，沒算傷兵。<a href="/playoffs/">看 30 隊的機率</a></p></div></div>')
