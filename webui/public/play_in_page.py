"""Play-in page (/play-in/): who would play whom if the regular season ended today, and how the play-in works.
Pure: View -> Page. Places follow the official tie-break rules (seeding.py), the same order as /standings/.
/playoffs/ answers another question: where the simulation expects teams to finish in April."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from jobs.teams import require_abbr

from webui.public import seo, site
from webui.public.model import View
from webui.public.playoffs import ratings_now
from webui.public.playoffs_page import fmt_odds
from webui.public.render import badge_html, breadcrumb, esc, team_name
from webui.public.seeding import DRAW, Tie, play_in_chances, seeding
from webui.public.standings import counts, data_date
from webui.public.team_meta import EAST, WEST

PLAY_IN_PATH = "/play-in/"
MIN_GAMES = 10                  # every team; before that "if it ended today" says nothing
FIRST, LAST = 7, 10
# season -> (last regular-season day, first and last play-in day, first playoff day), ET.
# https://www.nba.com/news/key-dates, read 2026-12-23
DATES: Dict[str, Tuple[dt.date, dt.date, dt.date, dt.date]] = {
    "2026-27": (dt.date(2027, 4, 11), dt.date(2027, 4, 13), dt.date(2027, 4, 16), dt.date(2027, 4, 17)),
}


@dataclass(frozen=True)
class Side:
    conf: str
    order: List[str]                        # all 15 teams
    record: Dict[str, Tuple[int, int]]
    chance: Dict[str, float]                # places 7 to 10: reaching the playoffs, given the play-in games played
    ties: List[Tie]

    @property
    def four(self) -> List[str]:
        return self.order[FIRST - 1:LAST]

    def gap(self, upper: int, lower: int) -> float:
        """Games between two places."""
        (w1, l1), (w2, l2) = self.record[self.order[upper - 1]], self.record[self.order[lower - 1]]
        return ((w1 - w2) + (l2 - l1)) / 2


def _real_four(v: View, order: List[str]) -> Optional[List[str]]:
    """Places 7 to 10 as the league scheduled them, from the two opening play-in games of the conference; with only
    one of them in the data, the other pair is what remains of the computed four. None without any. They win over the
    computed places, which a missing score or a drawn lot can change."""
    rows = sorted((g for g in v.season_games if g.season == v.current_season and g.season_type == "playin"
                   and require_abbr(g.home) in order), key=lambda g: (g.game_date_et, g.bdl_id))
    first: List[Tuple[str, str]] = []
    for g in rows:
        pair = (require_abbr(g.home), require_abbr(g.away))
        if not any(t in p for p in first for t in pair):
            first.append(pair)
    left = [t for t in order[FIRST - 1:LAST] if not any(t in p for p in first)]
    if len(first) == 1 and len(left) == 2:
        first.append((left[0], left[1]))
    if len(first) != 2:
        return None
    first.sort(key=lambda p: order.index(p[0]))            # places 7 and 9 are the hosts
    return [*first[0], *first[1]]


def sides(v: View) -> Optional[List[Side]]:
    """West and East; None while a team has played fewer than MIN_GAMES."""
    finals = [g for g in v.all_final if counts(g, v.current_season)]
    seeds = seeding(finals)
    rec = {t: [0, 0] for order in seeds.order.values() for t in order}
    for g in finals:
        won, lost = (g.home, g.away) if g.margin > 0 else (g.away, g.home)
        rec[require_abbr(won)][0] += 1
        rec[require_abbr(lost)][1] += 1
    if min(sum(x) for x in rec.values()) < MIN_GAMES:
        return None
    elo = ratings_now(v.all_final, season=v.current_season)
    done = {frozenset((require_abbr(g.home), require_abbr(g.away))): require_abbr(g.home if g.margin > 0 else g.away)
            for g in v.all_final if g.season == v.current_season and g.season_type == "playin"
            and g.margin is not None and not g.score_suspect}
    through = {require_abbr(t) for g in v.season_games if g.season == v.current_season and g.season_type == "playoffs"
               for t in (g.home, g.away)}
    out = []
    for c in (WEST, EAST):
        order, ties = seeds.order[c], seeds.ties[c]
        real = _real_four(v, order)
        if real is not None and real != order[FIRST - 1:LAST]:
            rest = [t for t in order if t not in real]
            order, ties = rest[:FIRST - 1] + real + rest[FIRST - 1:], []       # the ties explain the computed order only
        four = order[FIRST - 1:LAST]
        chance = play_in_chances(four, elo, done)
        if len(through & set(four)) == 2:           # the playoff schedule settles it, whatever play-in score is missing
            chance = {t: float(t in through) for t in four}
        out.append(Side(c, order, {t: tuple(rec[t]) for t in order}, chance, ties))
    return out


def _all_played(ss: List[Side]) -> bool:
    return all(p in (0.0, 1.0) for s in ss for p in s.chance.values())


def headline(ss: List[Side], season_over: bool) -> str:
    def games(s: Side) -> str:
        a, b, c, d = (team_name(t) for t in s.four)
        return f"{s.conf}附加賽是{a}對{b}、{c}對{d}"
    if _all_played(ss):
        return "附加賽打完了：" + "；".join(
            f"{s.conf}由{'和'.join(team_name(t) for t in s.four if s.chance[t] == 1.0)}晉級季後賽" for s in ss) + "。"
    return f"{'' if season_over else '如果例行賽今天結束，'}{games(ss[0])}；{games(ss[1])}。"


def _games(x: float) -> str:
    return f"{x:g}"


def edge_text(s: Side) -> str:
    """How far the two edges of the play-in are: 6th against 7th and 10th against 11th."""
    def one(up: int, low: int, what: str) -> str:
        g, a, b = s.gap(up, low), team_name(s.order[up - 1]), team_name(s.order[low - 1])
        if g > 0:
            return f"{what}：第 {up} 名{a}比第 {low} 名{b}多 {_games(g)} 場勝差"
        (w1, l1), (w2, l2) = s.record[s.order[up - 1]], s.record[s.order[low - 1]]      # unequal games played
        level = "戰績相同" if (w1, l1) == (w2, l2) else "勝率相同" if w1 * l2 == w2 * l1 else f"沒有勝差，{a}勝率較高"
        return f"{what}：第 {up} 名{a}和第 {low} 名{b}{level}"
    return f"{one(6, 7, '直接晉級的線')}。{one(10, 11, '附加賽的線')}。"


def tie_text(s: Side) -> str:
    """Ties that touch places 6 to 11, where the order matters for the play-in."""
    out = []
    for t in s.ties:
        places = [s.order.index(x) + 1 for x in t.teams]
        if min(places) <= LAST + 1 and max(places) >= FIRST - 1:
            names = "、".join(team_name(x) for x in t.teams)
            out.append(f"{names}勝率相同，" + ("官方規則也分不出，暫依英文縮寫排列" if t.by == DRAW else f"依{t.by}分出先後"))
    return "；".join(out) + "。" if out else ""


def _record(s: Side, t: str) -> str:
    return "{}–{}".format(*s.record[t])


def _team(s: Side, t: str) -> str:
    p = s.chance[t]
    end = {1.0: "晉級", 0.0: "淘汰"}.get(p)
    return (f'<div class="pi-t"><span class="pi-n n">{s.order.index(t) + 1}</span>{badge_html(t)}'
            f'<span class="pi-w"><a class="nm" href="/team/{t.lower()}/">{esc(team_name(t))}</a>'
            f'<span class="n">{_record(s, t)}</span></span>'
            + (f'<b class="end">{end}</b>' if end else f'<b class="n">{esc(fmt_odds(p))}</b>') + '</div>')


def board(ss: List[Side]) -> str:
    """Two opening games per conference; the lines show where a win and a loss lead (owner-approved flow chart)."""
    def side(s: Side) -> str:
        a, b, c, d = s.four
        return (f'<section><h2>{esc(s.conf)}</h2><div class="pi-g">'
                f'<div class="pi-b a"><p>第 {FIRST} 名主場</p>{_team(s, a)}{_team(s, b)}</div>'
                '<i class="pi-l a" aria-hidden="true"></i><p class="pi-k a">贏</p>'
                '<div class="pi-o a"><b>第 7 種子</b><span>贏的直接進季後賽</span></div>'
                f'<div class="pi-b b"><p>第 {FIRST + 2} 名主場</p>{_team(s, c)}{_team(s, d)}</div>'
                '<i class="pi-l b" aria-hidden="true"></i><p class="pi-k b">贏</p>'
                '<i class="pi-d" aria-hidden="true"></i><p class="pi-k d">輸</p>'
                '<div class="pi-o b"><b>第 8 種子</b><span>第一場輸的，主場對第二場贏的，贏的進季後賽</span></div>'
                '</div></section>')
    return (f'<div class="pi-2">{"".join(map(side, ss))}</div>'
            + ('' if _all_played(ss) else '<p class="meta">百分比是進季後賽的機率。</p>'))


def _md(d: dt.date) -> str:
    return f"{d.month}/{d.day}"


def rules(season: str) -> str:
    when = ""
    if season in DATES:
        end, a, b, po = DATES[season]
        day = dt.timedelta(days=1)
        when = (f"<h2>{esc(season)} 附加賽什麼時候打？</h2><p>美東時間 {_md(a)} 到 {_md(b)}，台灣時間 {_md(a + day)} 到 {_md(b + day)}。"
                f"例行賽在美東 {_md(end)} 結束，季後賽在美東 {_md(po)} 開打。</p>")
    return (
        "<h2>NBA 附加賽怎麼打？</h2>"
        "<p>每區第 1 到 6 名直接進季後賽，第 7 到 10 名用附加賽爭最後兩個席位。每場都是一場定勝負。</p>"
        '<ol class="pi-r"><li><b>第 7 名主場對第 8 名。</b>贏的拿第 7 種子；輸的還有一次機會。</li>'
        "<li><b>第 9 名主場對第 10 名。</b>贏的晉級下一場；輸的淘汰。</li>"
        "<li><b>第一場輸的主場對第二場贏的。</b>贏的拿第 8 種子；輸的淘汰。</li></ol>"
        "<p>所以第 7、8 名贏一場就進季後賽，第 9、10 名要連贏兩場。</p>"
        + when +
        "<h2>勝率相同，誰排前面？</h2>"
        "<p>兩隊勝率相同時依序比：兩隊對戰成績、是否為分組第一、分組戰績（同組才比）、分區戰績、對本區前 10 名球隊的戰績、"
        "對另一區前 10 名球隊的戰績、得失分差。</p>"
        "<p>三隊以上相同時，先看分組第一，再比彼此對戰成績，之後順序相近。都分不出來就抽籤。</p>")


def play_in_page(v: View, over: bool) -> seo.Page:
    """`over`: the regular season is decided, so there is no /playoffs/ page to link to (same condition)."""
    ss = sides(v)
    crumbs = [("首頁", "/"), ("附加賽", None)]
    parts = [breadcrumb(*crumbs), f"<h1>NBA 附加賽 {esc(v.current_season)}</h1>"]
    if ss is not None:
        played = max(g.game_date_et for g in v.all_final if counts(g, v.current_season))
        parts += [f'<p class="bk-l">{esc(headline(ss, over))}</p>',
                  '<p class="meta bk-m">'
                  + ("依例行賽最終戰績排名。機率" if over else f"依目前戰績排名，計至 {_md(played)}（美東）的比賽。機率是假設附加賽今天就打，")
                  + "只從比分推算，沒有計入傷兵。</p>",
                  board(ss)]
        parts += [f"<p>{esc(x.conf)}{esc(('：' if over else edge_text(x)) + tie_text(x))}</p>"
                  for x in ss if not over or tie_text(x)]
        parts.append(('' if over else '<p>四月實際會是誰，看<a href="/playoffs/">季後賽對戰表的預估</a>。</p>')
                     + '<p>完整名次見<a href="/standings/">戰績排行</a>。</p>')
    else:
        parts.append(f'<p class="lead">各隊打滿 {MIN_GAMES} 場後，這裡會列出「如果今天結束」的附加賽對戰。</p>')
    parts.append(rules(v.current_season))
    dated = v.current_season in DATES                  # the title and description promise only what is on the page
    title = "、".join(["規則"] + ["時間"] * dated) + ("與目前對戰" if ss is not None else "")
    return seo.Page(PLAY_IN_PATH, f"NBA 附加賽 {v.current_season}：{title}｜{site.SITE_NAME}",
                    "NBA 附加賽規則與賽制說明：第 7 到 10 名怎麼打、" + "台灣時間什麼時候開打、" * dated + "勝率相同怎麼排"
                    + ("，並列出東西區目前的對戰，每日更新。" if ss is not None else "。"),
                    "".join(parts), lastmod=data_date(v), crumbs=crumbs)
