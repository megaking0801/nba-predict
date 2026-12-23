"""Daily archive pages: /daily/YYYY-MM-DD/ (one per Taipei day of the season with an eligible prediction)
and the /daily/ index. Pure: View -> Page."""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Dict, List, Optional

from webui.public import seo, site
from webui.public.context import Context
from webui.public.model import Game, LiveGame, View
from webui.public.pages import _day, _game_row, _verdict, game_path
from webui.public.render import breadcrumb, coin_flip, esc, note_list, split_pct, team_name
from webui.public.stats import record


def daily_path(day: dt.date) -> str:
    return f"/daily/{day.isoformat()}/"


def _first_rows(v: View) -> Dict[int, LiveGame]:
    """One prediction row per game of the season, the first one (the one the game page shows)."""
    out: Dict[int, LiveGame] = {}
    for lg in v.page_live:
        if lg.game.season == v.current_season:
            out.setdefault(lg.game.bdl_id, lg)
    return out


def _season_games(v: View) -> Dict[dt.date, List[Game]]:
    seen: Dict[int, Game] = {}
    sources = (v.window_games, [lg.game for lg in v.page_live], v.all_final)
    for src in sources:
        for g in src:
            if g.season == v.current_season and g.tipoff_utc is not None:   # no tip-off time: no reliable Taipei day
                seen.setdefault(g.bdl_id, g)
    by_day: Dict[dt.date, List[Game]] = defaultdict(list)
    for g in seen.values():
        by_day[_day(g)].append(g)
    return by_day


def daily_days(v: View) -> List[dt.date]:
    """Taipei days of the current season with at least one eligible prediction, oldest first."""
    if v.mode == "none":
        return []
    return sorted({_day(lg.game) for lg in v.page_live
                   if lg.game.season == v.current_season and lg.pred.eligible
                   and lg.game.tipoff_utc is not None})


def _order(g: Game):
    return (g.tipoff_utc is None, g.tipoff_utc, g.bdl_id)


def _m_d(d: dt.date) -> str:
    return f"{d.month}/{d.day}"


def _notes(v: View, day_games: List[Game], rows: Dict[int, LiveGame], rec) -> List[tuple]:
    notes = [(str(len(day_games)), f"這天共 {len(day_games)} 場比賽。")]
    best, best_dev = None, 0
    for g in day_games:
        lg = rows.get(g.bdl_id)
        if lg is None or not lg.pred.eligible or coin_flip(lg.pred.p_home_win):
            continue
        dev = abs(split_pct(lg.pred.p_home_win)[0] - 50)
        if dev > best_dev:
            best, best_dev = lg, dev
    if best is not None:
        ph, pa = split_pct(best.pred.p_home_win)
        g = best.game
        home_fav = ph > 50
        notes.append((f"{max(ph, pa)}%",
                      f"勝率差距最大的是{team_name(g.away)}對{team_name(g.home)}，"
                      f"{team_name(g.home if home_fav else g.away)}{'主場' if home_fav else '客場'} {max(ph, pa)}%。"))
    if rec is not None and rec.n_scored > 0:
        notes.append((f"{rec.right}–{rec.wrong}", f"賽前預測猜中 {rec.right} 場、猜錯 {rec.wrong} 場。"))
    return notes


def _summary(states: List[str]) -> str:
    right, wrong, na = states.count("on"), states.count("off"), states.count("na")
    word = {"on": "猜中", "off": "猜錯", "na": "未計入"}
    squares = "".join(f'<i class="{st}"></i>' for st in states)
    legend = ('<span><i class="on"></i>猜中</span><span><i></i>猜錯</span>'
              + ('<span><i class="na"></i>未計入</span>' if na else ""))
    return (f'<div class="ysum"><p class="ys-t"><span class="n">{len(states)}</span> 場：'
            f'<span class="ys-k">猜中 <b class="n">{right}</b></span>、<span class="ys-k">猜錯 <b class="n">{wrong}</b></span></p>'
            f'<div class="ys-r"><div class="sqs" role="img" aria-label="依下方順序：{esc("、".join(word[x] for x in states))}">'
            f'{squares}</div><p class="lg">{legend}</p></div></div>')


def _day_page(v: View, day: dt.date, day_games: List[Game], rows: Dict[int, LiveGame], page_ids: set,
              ctx: Optional[Context], prev: Optional[dt.date], nxt: Optional[dt.date]) -> seo.Page:
    games = sorted(day_games, key=_order)
    active = v.registry.model_name if v.registry else ""
    day_rows = [lg for lg in v.page_live if lg.game.bdl_id in {g.bdl_id for g in games}]
    rec = record(games, day_rows, active, dt.date.min, dt.date.max)
    states = []
    for g in games:
        ver = _verdict(rows.get(g.bdl_id))
        states.append("na" if ver is None else ("on" if ver else "off"))
    tiles = "".join(_game_row(g, rows.get(g.bdl_id), g.bdl_id in page_ids, v.mode, None) for g in games)
    crumbs = [("首頁", "/"), ("每日紀錄", "/daily/"), (_m_d(day), None)]
    nav = []
    if prev:
        nav.append(f'<a href="{daily_path(prev)}">前一天 {_m_d(prev)}</a>')
    if nxt:
        nav.append(f'<a href="{daily_path(nxt)}">後一天 {_m_d(nxt)}</a>')
    wd = site.WEEKDAYS_ZH[day.weekday()]
    body = (breadcrumb(*crumbs)
            + f"<h1>{day.month} 月 {day.day} 日 NBA 勝率預測與結果</h1>"
            + f'<p class="meta">{_m_d(day)}（{esc(wd)}），台北時間，共 {len(games)} 場</p>'
            + _summary(states) + note_list(_notes(v, games, rows, rec), "h")
            + f'<h2 style="margin-top:40px">當日 {len(games)} 場</h2>'
            + f'<div class="games dgrid">{tiles}</div>'
            + (f'<nav class="daynav" aria-label="前後一天">{"".join(nav)}</nav>' if nav else ""))
    desc = f"{day.month} 月 {day.day} 日 NBA {len(games)} 場比賽的賽前勝率預測與賽後結果"
    desc += f"，賽前預測猜中 {rec.right} 場、猜錯 {rec.wrong} 場。" if rec.n_scored else "。"
    return seo.Page(daily_path(day), f"{day.month} 月 {day.day} 日 NBA 勝率預測與結果｜{site.SITE_NAME}",
                    desc, body, lastmod=day, crumbs=crumbs)


def _index_page(days: List[dt.date], counts: Dict[dt.date, int]) -> seo.Page:
    crumbs = [("首頁", "/"), ("每日紀錄", None)]
    months: Dict[tuple, List[dt.date]] = defaultdict(list)
    for d in days:
        months[(d.year, d.month)].append(d)
    parts = [breadcrumb(*crumbs), "<h1>每日紀錄</h1>",
             '<p class="meta">每個比賽日（台北時間）的賽前預測、比賽結果與猜中、猜錯場數，新的在前。</p>']
    for (y, m) in sorted(months, reverse=True):
        items = "".join(
            f'<li><a href="{daily_path(d)}">{_m_d(d)}（{esc(site.WEEKDAYS_ZH[d.weekday()])}）'
            f'<span class="muted"> {counts[d]} 場</span></a></li>'
            for d in sorted(months[(y, m)], reverse=True))
        parts.append(f'<h2 class="mo">{y} 年 {m} 月</h2><ul class="teams">{items}</ul>')
    return seo.Page("/daily/", f"NBA 逐日預測與比賽結果：猜中猜錯全部公開｜{site.SITE_NAME}",
                    "每個比賽日的 NBA 賽前勝率預測、比賽結果與猜中猜錯場數紀錄。", "".join(parts),
                    lastmod=max(days), crumbs=crumbs)


def daily_pages(v: View, page_ids: set, ctx: Optional[Context] = None) -> List[seo.Page]:
    days = daily_days(v)
    if not days:
        return []
    by_day = _season_games(v)
    rows = _first_rows(v)
    out = []
    for i, d in enumerate(days):
        out.append(_day_page(v, d, by_day[d], rows, page_ids, ctx,
                             days[i - 1] if i else None, days[i + 1] if i + 1 < len(days) else None))
    out.append(_index_page(days, {d: len(by_day[d]) for d in days}))
    return out
