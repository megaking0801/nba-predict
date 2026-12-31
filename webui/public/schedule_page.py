"""Schedule pages in Taiwan time: /schedule/ (the next days, all teams) and /team/<abbr>/schedule/ (one season).
Pure: View -> Pages. A team page holds a month calendar for wide screens and a list for phones (owner's pick); CSS
shows one of them. No pages when the season has no schedule in the data yet."""
from __future__ import annotations

import calendar
import datetime as dt
from typing import Dict, List, Optional, Sequence, Tuple

from jobs.score_features import OFF_MARKERS
from jobs.teams import TEAM_NAME_CH, require_abbr

from webui.public import day_words, seo, site
from webui.public.model import Game, View
from webui.public.playoffs import ratings_now
from webui.public.render import badge_html, breadcrumb, esc, split_pct, team_name
from webui.public.hardest import Rest, has_hardest
from webui.public.schedule import Item, home_chance, items, not_started, published, taipei_day
from webui.public.standings import data_date
from webui.public.stats import taipei
from webui.public.team_meta import LAYOUT

SCHEDULE_PATH = "/schedule/"
DAYS_SHOWN = 7
MIN_LEFT_FOR_DIFFICULTY = 10
STAGE = {"playin": "附加賽", "playoffs": "季後賽"}


def team_schedule_path(abbr: str) -> str:
    return f"/team/{require_abbr(abbr).lower()}/schedule/"


def has_schedule(v: View) -> bool:
    """Every team has a game this season: the pages exist for all 30 or for none."""
    seen = {require_abbr(t) for g in v.season_games if g.season == v.current_season for t in (g.home, g.away)}
    return len(seen) == len(TEAM_NAME_CH)


def _wd(d: dt.date) -> str:
    return site.WEEKDAYS_ZH[d.weekday()]


def _md(d: dt.date) -> str:
    return f"{d.month}/{d.day}"


def _place(i: Item) -> str:
    return "主場" if i.home else "客場"


def _state(i: Item, v: View) -> str:
    """A game that is neither ahead nor decided."""
    if i.game.status == "final":
        return "比分待確認"
    if i.game.status == "live":                     # the ingest stores postponed games as live, too
        tip = i.game.tipoff_utc
        off = any(m in (i.game.status_raw or "").lower() for m in OFF_MARKERS)
        started = tip is not None and tip <= v.now_utc <= tip + dt.timedelta(hours=6)
        return "進行中" if started and not off else "延期或未定"
    return "已開賽"


def _score(i: Item) -> str:
    g = i.game
    own, opp = (g.home_score, g.away_score) if i.home else (g.away_score, g.home_score)
    return f"{own}–{opp}"


def _opp(i: Item, page_ids: set) -> str:
    """Opponent name; to the game page when there is one, else to the opponent's schedule."""
    name = esc(team_name(i.opp))
    if i.game.bdl_id in page_ids:
        from webui.public.pages import game_path            # imports this module: import it here to avoid a cycle
        return f'<a href="{game_path(i.game)}">{name}</a>'
    return f'<a href="{team_schedule_path(i.opp)}">{name}</a>'


def _months(its: Sequence[Item]) -> Dict[Tuple[int, int], List[Item]]:
    out: Dict[Tuple[int, int], List[Item]] = {}
    for i in its:
        out.setdefault((i.day.year, i.day.month), []).append(i)
    return out


# ---------------------------------------------------------------- list (phones)
def _row(i: Item, v: View, nxt: Optional[Item], page_ids: set) -> str:
    notes = [_place(i)] + ([STAGE[i.game.season_type]] if i.game.season_type in STAGE else []) \
        + (["連兩天出賽"] if i.second_night and i.p is not None else [])
    if i.p is not None:
        end = f'<b class="sch-p n">{i.pct}%</b>'
    elif i.won is not None:
        end = f'<b class="sch-r{"" if i.won else " lo"}">{"勝" if i.won else "敗"} <span class="n">{_score(i)}</span></b>'
    else:
        end = f'<span class="sch-s">{_state(i, v)}</span>'
    return (f'<li{" class=nx" if i is nxt else ""}><span class="sch-d"><b class="n">{_md(i.day)}</b><span>週{_wd(i.day)}</span></span>'
            f'<span class="sch-t n">{i.clock or "未定"}</span>{badge_html(i.opp)}'
            f'<span class="sch-o"><b>{_opp(i, page_ids)}</b><span>{"，".join(notes)}</span></span>{end}</li>')


# ---------------------------------------------------------------- calendar (wide screens)
def _cell(i: Item, v: View, nxt: Optional[Item], page_ids: set) -> str:
    if i.p is not None:
        body, cls = f'<span class="sch-k n">{i.clock or "時間未定"}</span><b class="n">{i.pct}%</b>', ""
    elif i.won is not None:
        body, cls = f'<span class="sch-k n">{_score(i)}</span><b class="wl">{"勝" if i.won else "敗"}</b>', "" if i.won else " lo"
    else:
        body, cls = f'<span class="sch-k">{_state(i, v)}</span>', ""
    return (f'<div class="g{" h" if i.home else ""}{cls}{" nx" if i is nxt else ""}"><span class="ha">{"主" if i.home else "客"}</span>'
            f'<span class="sch-w">{badge_html(i.opp)}<span class="nm">{_opp(i, page_ids)}</span></span>{body}</div>')


def _calendar(year: int, month: int, its: List[Item], v: View, nxt: Optional[Item], page_ids: set) -> str:
    by: Dict[int, List[Item]] = {}
    for i in its:
        by.setdefault(i.day.day, []).append(i)
    cells = []
    for d in calendar.Calendar(6).itermonthdates(year, month):          # weeks start on Sunday
        if d.month != month:
            cells.append('<li class="o"></li>')
        else:
            cells.append(f'<li><span class="cd n">{d.day}</span>'
                         f'{"".join(_cell(i, v, nxt, page_ids) for i in by.get(d.day, []))}</li>')
    head = "".join(f"<li>{w}</li>" for w in "日一二三四五六")
    return f'<ul class="sch-wk" aria-hidden="true">{head}</ul><ol class="sch-c">{"".join(cells)}</ol>'


def _month(key: Tuple[int, int], its: List[Item], v: View, nxt: Optional[Item], page_ids: set) -> str:
    left = [i for i in its if i.p is not None]
    won, lost = sum(i.won is True for i in its), sum(i.won is False for i in its)
    line = "，".join(([f"{won} 勝 {lost} 敗"] if won + lost else [])
                    + ([f"還有 {len(left)} 場，預估贏 {sum(i.p for i in left):.1f} 場"] if left else []))
    past = [i for i in its if i.p is None]                 # the list starts with what is still to come
    rows = "".join(_row(i, v, nxt, page_ids) for i in left)
    if left and past:
        rows += '<li class="sep">這個月打完的</li>'
    rows += "".join(_row(i, v, nxt, page_ids) for i in reversed(past))
    return (f'<section class="sch-m"><h2>{key[0]} 年 {key[1]} 月</h2>' + (f'<p class="meta">{line}。</p>' if line else "")
            + _calendar(*key, its, v, nxt, page_ids)
            + f'<ol class="sch-l">{rows}</ol></section>')


def difficulty_text(abbr: str, hard: List[Rest]) -> str:
    order = [r.abbr for r in hard]
    if abbr not in order or len(order) != len(TEAM_NAME_CH):
        return ""
    n = order.index(abbr) + 1
    return f"剩下的賽程在 30 隊中第 {n} 難。" if n <= 15 else f"剩下的賽程在 30 隊中第 {31 - n} 輕鬆。"


def team_schedule_page(abbr: str, v: View, elo, hard, page_ids: set) -> seo.Page:
    a = require_abbr(abbr)
    name, season = team_name(a), v.current_season
    its = items(v, a, elo)
    left = [i for i in its if i.p is not None]
    nxt = left[0] if left else None
    crumbs = [("首頁", "/"), (name, f"/team/{a.lower()}/"), ("賽程", None)]
    parts = [breadcrumb(*crumbs), f"<h1>{esc(name)}賽程表 <span class=\"nb\">{esc(season)}</span></h1>"]
    if nxt is not None:
        when = f"{_md(nxt.day)}（{_wd(nxt.day)}）{nxt.clock or '時間未定'}"
        regular = [i for i in left if i.game.season_type == "regular"]
        nights = sum(i.second_night for i in left)
        parts += [f'<p class="bk-l">下一場：台灣時間 {when}，{_place(nxt)}對{esc(team_name(nxt.opp))}，預估勝率 {nxt.pct}%。</p>',
                  f'<p class="meta bk-m">全部是台灣時間。還剩 {len(left)} 場：主場 {sum(i.home for i in left)} 場、'
                  f'客場 {sum(not i.home for i in left)} 場' + (f"，其中 {nights} 場前一天也有比賽" if nights else "") + "。"
                  + (difficulty_text(a, hard) if len(regular) >= MIN_LEFT_FOR_DIFFICULTY else "")
                  + ('<a href="/hardest/">看 30 隊難度排名</a>' if has_hardest(hard) else "") + "</p>"]
        known = "有賽前預測的場次和比賽頁相同；更後面的" if any(i.published for i in left) else "還沒打的場次"
        note = f'<p class="meta">百分比是{esc(name)}的預估勝率。{known}用目前實力估，每天更新。只看比分，沒算傷兵。</p>'
    else:
        parts.append('<p class="bk-l">目前沒有排定的下一場比賽。</p>')
        note = ""
    parts.append('<p class="sch-g"><i></i>亮底是主場，暗底是客場。</p>' + note)
    months = _months(its)
    now = (nxt.day.year, nxt.day.month) if nxt else None
    ahead = [k for k in sorted(months) if now and k >= now]
    done = [k for k in sorted(months, reverse=True) if not now or k < now]
    parts += [_month(k, months[k], v, nxt, page_ids) for k in ahead + done]
    parts.append(f'<p><a href="/team/{a.lower()}/">{esc(name)}進得了季後賽嗎</a></p><p><a href="{SCHEDULE_PATH}">NBA 全部賽程</a></p>')
    tail = f"下一場 {_md(nxt.day)} {_place(nxt)}對{team_name(nxt.opp)}。" if nxt else ""
    return seo.Page(team_schedule_path(a), f"{name}賽程表 {season}（台灣時間）｜{site.SITE_NAME}",
                    f"{name} {season} 賽程表，全部是台灣時間，附每場對手、主客場、預估勝率與賽果。{tail}每日更新。",
                    "".join(parts), lastmod=data_date(v), crumbs=crumbs)


# ---------------------------------------------------------------- all teams
def _league_row(g: Game, preds, elo, page_ids: set) -> str:
    from webui.public.pages import game_path
    h, a = require_abbr(g.home), require_abbr(g.away)
    ph, pa = split_pct(home_chance(g, preds, elo))
    fav, p = (h, ph) if ph >= pa else (a, pa)
    names = f"{esc(team_name(a))}對{esc(team_name(h))}"
    if g.bdl_id in page_ids:
        names = f'<a href="{game_path(g)}">{names}</a>'
    stage = f"{STAGE[g.season_type]}，" if g.season_type in STAGE else ""
    say = f"{stage}{esc(team_name(fav))}勝率較高" if ph != pa else f"{stage}勢均力敵"
    clock = f"{taipei(g.tipoff_utc):%H:%M}" if g.tipoff_utc else "未定"
    return (f'<li><span class="sch-t n">{clock}</span><span class="sch-b">{badge_html(a)}{badge_html(h)}</span>'
            f'<span class="sch-o"><b>{names}</b><span>{say}</span></span><b class="sch-p n">{p}%</b></li>')


def schedule_page(v: View, elo, hard, page_ids: set) -> seo.Page:
    season = v.current_season
    crumbs = [("首頁", "/"), ("賽程", None)]
    ahead = sorted((g for g in v.season_games if g.season == season and not_started(g, v)),
                   key=lambda g: (taipei_day(g), g.tipoff_utc is None, g.tipoff_utc or v.now_utc, g.bdl_id))
    days: Dict[dt.date, List[Game]] = {}
    for g in ahead:
        days.setdefault(taipei_day(g), []).append(g)
    parts = [breadcrumb(*crumbs), f"<h1>NBA 賽程表 <span class=\"nb\">{esc(season)}</span><span class=\"nb\">（台灣時間）</span></h1>"]
    if days:
        first = min(days)
        clock = next((f"，第一場 {taipei(g.tipoff_utc):%H:%M} 開打" for g in days[first] if g.tipoff_utc), "")
        today = taipei(v.now_utc).date()
        word = {0: "今天", 1: "明天"}.get((first - today).days, "下一個比賽日")
        still = "還有" if first == today else "有"
        parts.append(f'<p class="bk-l">{day_words.tag(first, word, "下一個比賽日")} {_md(first)}（{_wd(first)}）{still} {len(days[first])} 場{clock}。</p>'
                     '<p class="meta bk-m">客隊在前，主隊在後。百分比是勝率較高那隊的預估勝率，只看比分，沒算傷兵，每天更新。</p>')
    else:
        parts.append('<p class="bk-l">目前沒有排定的比賽。</p>')
    last = min(days) + dt.timedelta(days=DAYS_SHOWN - 1) if days else None
    preds = published(v)
    for d in sorted(days):
        if d <= last:
            parts.append(f'<section class="sch-m"><h2>{_md(d)}（{_wd(d)}）{len(days[d])} 場</h2><ol class="sch-l all">'
                         f'{"".join(_league_row(g, preds, elo, page_ids) for g in days[d])}</ol></section>')
    links = "".join(f'<div><h3>{esc(conf)}{esc(div)}</h3><ul>' + "".join(
        f'<li><a href="{team_schedule_path(t)}">{badge_html(t)}{esc(team_name(t))}賽程</a></li>' for t in ts) + "</ul></div>"
        for conf, divs in LAYOUT for div, ts in divs)
    parts.append(f'<h2>30 隊完整賽程表</h2><div class="sch-x">{links}</div>')
    if len(hard) == len(TEAM_NAME_CH):
        def names(ts):
            return "、".join(f'<a href="{team_schedule_path(t)}">{esc(team_name(t))}</a>' for t in (r.abbr for r in ts))
        parts.append(f"<h2>誰剩下的賽程最難？</h2><p>最難的 5 隊：{names(hard[:5])}。</p><p>最輕鬆的 5 隊：{names(hard[:-6:-1])}。</p>"
                     '<p class="meta">依剩餘對手目前的 Elo 評分與主客場計算。</p>'
                     + ('<p><a href="/hardest/">看 30 隊剩餘賽程難度排名</a></p>' if has_hardest(hard) else ""))
    return seo.Page(SCHEDULE_PATH, f"NBA 賽程表 {season}（台灣時間）｜{site.SITE_NAME}",
                    f"NBA {season} 賽程表，全部換算成台灣時間：未來 {DAYS_SHOWN} 天每場比賽的開打時間、對戰與預估勝率，以及 30 隊完整賽程，每日更新。",
                    "".join(parts) + day_words.SCRIPT, lastmod=data_date(v), crumbs=crumbs)


def schedule_pages(v: View, page_ids: set, hard: List[Rest]) -> List[seo.Page]:
    if not has_schedule(v):
        return []
    elo = ratings_now(v.all_final, season=v.current_season)
    return [schedule_page(v, elo, hard, page_ids)] + [team_schedule_page(a, v, elo, hard, page_ids) for a in sorted(TEAM_NAME_CH)]
