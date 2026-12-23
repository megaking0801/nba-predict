"""Streak page (/streaks/): who is winning or losing in a row right now, and the longest streak of each season.
Pure: View -> Page. Regular season, by the rules of the standings (streaks.py)."""
from __future__ import annotations

from typing import Dict, List, Tuple

from webui.public import seo, site
from webui.public.model import View
from webui.public.playoffs import has_remaining
from webui.public.render import badge_html, breadcrumb, esc, team_name
from webui.public.standings import counts, data_date
from webui.public.streaks import Streak, current, longest, season_streaks

STREAKS_PATH = "/streaks/"
MIN_SEASON_GAMES = 500              # a past season counts only with a full-size regular season in the data
# longest streaks within one regular season, all years: (team, games, season)
# https://en.wikipedia.org/wiki/List_of_NBA_longest_winning_streaks and ..._losing_streaks, read 2026-12-24
ALL_TIME = {True: ("LAL", 33, "1971-72"), False: ("DET", 28, "2023-24")}


def word(n: int, won: bool) -> str:
    kind = "勝" if won else "敗"
    return f"{n} 連{kind}" if n > 1 else f"1 {kind}"


def _names(ss: List[Streak]) -> str:
    names = list(dict.fromkeys(team_name(s.abbr) for s in ss))
    if len(names) > 3:
        return f"{len(names)} 隊"
    return names[0] if len(names) == 1 else "、".join(names[:-1]) + "和" + names[-1]


def headline(now: List[Streak], over: bool) -> str:
    """The longest running streak on each side; ties are all named (or counted)."""
    out = []
    for won in (True, False):
        side = [s for s in now if s.won == won]
        if side:
            top = max(s.n for s in side)
            ss = [s for s in side if s.n == top]
            out.append(f"{_names(ss)}{'都是' if len(ss) > 1 else '以' if over else '正在'} {word(top, won)}"
                       + ("作收" if over and len(ss) == 1 else ""))
    return ("例行賽結束時，" if over else "") + "；".join(out) + "。"


def _bars(now: List[Streak]) -> str:
    top = max(s.n for s in now)
    rows = []
    for s in now:
        w = s.n / top * 50
        rows.append(f'<li class="{"w" if s.won else "l"}"><a class="nm" href="/team/{s.abbr.lower()}/">{badge_html(s.abbr)}'
                    f'<b>{esc(team_name(s.abbr))}</b></a><span class="stk-x"><i style="width:{w:.1f}%"></i>'
                    f'<em style="{"left" if s.won else "right"}:{50 + w:.1f}%">{word(s.n, s.won)}</em></span></li>')
    return f'<ol class="stk">{"".join(rows)}</ol>'


def _span(s: Streak) -> str:
    a, b = s.games[0].game_date_et, s.games[-1].game_date_et
    return f"{a.month}/{a.day} 到 {b.month}/{b.day}"


def _season_best(streaks: Dict[str, List[Streak]]) -> str:
    out = []
    for won in (True, False):
        ss = longest(streaks, won)
        if ss and ss[0].n > 1:
            when = f"（{_span(ss[0])}，美東）" if len(ss) == 1 else ""
            out.append(f"最長連{'勝' if won else '敗'}是{esc(_names(ss))}的 {ss[0].n} 場{when}")
    return f'<h2>本季最長</h2><p>{"；".join(out)}。</p>' if out else ""


def _history(v: View, this_season: Dict[str, List[Streak]]) -> Tuple[str, Dict[bool, Tuple[str, int, str]]]:
    """The table of past seasons and the all-time records (a longer one in our own data replaces the constant)."""
    per = {s: season_streaks(v.all_final, s) for s in sorted({g.season for g in v.all_final}, reverse=True)
           if s != v.current_season and sum(counts(g, s) for g in v.all_final) >= MIN_SEASON_GAMES}
    best = dict(ALL_TIME)
    rows = []
    for s, st in list(per.items()) + [(v.current_season, this_season)]:
        cells = []
        for won in (True, False):
            ss = longest(st, won)
            if ss and ss[0].n > best[won][1]:
                best[won] = (ss[0].abbr, ss[0].n, s)
            cells.append(f'{esc(_names(ss))} <b class="n">{ss[0].n}</b>' if ss else "—")
        if s != v.current_season:
            rows.append(f'<tr><td class="n">{esc(s)}</td><td>{cells[0]}</td><td>{cells[1]}</td></tr>')
    if not rows:
        return "", best
    return ('<h2>各季最長連勝與連敗</h2><p class="meta">例行賽，單一球季內。</p><div class="scroll"><table class="bt"><caption class="vh">各季最長連勝與連敗</caption>'
            '<thead><tr><th scope="col">球季</th><th scope="col">最長連勝</th><th scope="col">最長連敗</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'), best


def streaks_page(v: View) -> seo.Page:
    season = v.current_season
    st = season_streaks(v.all_final, season)
    now = current(st)
    crumbs = [("首頁", "/"), ("連勝連敗", None)]
    parts = [breadcrumb(*crumbs), f'<h1>NBA 連勝連敗榜 <span class="nb">{esc(season)}</span></h1>']
    if now:
        last = max(s.games[-1].game_date_et for s in now)
        over = not has_remaining(v.season_games, season)
        parts += [f'<p class="bk-l">{esc(headline(now, over))}</p>',
                  f'<p class="meta bk-m">例行賽，計至 {last.month}/{last.day}（美東）的比賽{"" if over else "，每天更新"}。</p>', _bars(now),
                  _season_best(st)]
    else:
        parts.append('<p class="bk-l">本季例行賽還沒有賽果。</p>')
    table, best = _history(v, st)
    (wt, wn, ws), (lt, ln, ls) = best[True], best[False]
    parts += [f"<h2>NBA 史上最長連勝與連敗</h2><p>單季最長連勝是{esc(team_name(wt))}在 {ws} 球季的 {wn} 連勝，"
              f"單季最長連敗是{esc(team_name(lt))}在 {ls} 球季的 {ln} 連敗。</p>", table,
              '<p><a href="/standings/">看完整戰績排行</a></p>']
    return seo.Page(STREAKS_PATH, f"NBA 連勝連敗榜 {season}：現在誰幾連勝、史上紀錄｜{site.SITE_NAME}",
                    f"NBA {season} 連勝連敗榜：30 隊現在幾連勝、幾連敗，本季與各季最長連勝連敗，以及史上最長紀錄，每日更新。",
                    "".join(parts), lastmod=data_date(v), crumbs=crumbs)
