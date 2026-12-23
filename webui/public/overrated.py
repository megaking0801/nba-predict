"""Whose record flatters them (/overrated/): wins so far against the wins that the points scored and allowed point to.
Pure: View -> rows / Page, no DB. Regular season, the games of the standings (standings.counts)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional

from jobs.teams import require_abbr

from webui.public import seo, site
from webui.public.model import Game, View
from webui.public.playoffs import has_remaining
from webui.public.render import badge_html, breadcrumb, esc, team_name
from webui.public.standings import counts, data_date
from webui.public.team_meta import TEAM_META

OVERRATED_PATH = "/overrated/"
EXPONENT = 14                       # expected win share = for^14 / (for^14 + against^14)
MIN_GAMES = 10                      # every team, before the page exists
CLOSE = 5                           # points
BIG = 2.0                           # wins; a gap worth naming

# Replay of 2015-16 to 2025-26 without 2019-20 (10 seasons), each team after 29 games: 37 teams had 2 or more wins above
# expectation. Against teams with the same record (one win either way) and a gap under one win, 28 of the 37 won less of
# their remaining games, on average 5.5 points of win rate (standard error 1.6). For the 35 teams 2 or more wins below
# expectation the difference was 2.8 points (standard error 2.5): not clear.
EVIDENCE = ("過去 10 季，打完 29 場時比該有的多 2 勝以上的有 37 隊，其中 28 隊後來的勝率比當時同戰績的球隊低，平均低 5.5 個百分點。"
            "少 2 勝以上的球隊，後來變好的不明顯。")


@dataclass(frozen=True)
class Luck:
    abbr: str
    w: int
    l: int
    expected: float                 # wins
    margin: float                   # points per game
    close_w: int
    close_l: int

    @property
    def gap(self) -> float:
        return self.w - self.expected


def rows(finals: Iterable[Game], season: str) -> List[Luck]:
    """All teams with a game, the most flattering record first."""
    pts = {t: [] for t in TEAM_META}
    for g in finals:
        if counts(g, season):
            pts[require_abbr(g.home)].append((g.home_score, g.away_score))
            pts[require_abbr(g.away)].append((g.away_score, g.home_score))
    out = []
    for t, gs in pts.items():
        if not gs:
            continue
        own, other, n = sum(a for a, _ in gs), sum(b for _, b in gs), len(gs)
        w = sum(a > b for a, b in gs)
        close = [a > b for a, b in gs if abs(a - b) <= CLOSE]
        out.append(Luck(t, w, n - w, n / (1 + (other / own) ** EXPONENT), (own - other) / n, sum(close), len(close) - sum(close)))
    return sorted(out, key=lambda r: (-r.gap, r.abbr))


def has_overrated(v: View) -> bool:
    rs = rows(v.all_final, v.current_season)
    return len(rs) == len(TEAM_META) and min(r.w + r.l for r in rs) >= MIN_GAMES


def signed(x: float) -> str:
    s = f"{abs(x):.1f}"
    return s if s == "0.0" else ("+" if x > 0 else "−") + s


def _margin(m: float) -> str:
    s = f"{abs(m):.1f}"
    if s == "0.0":
        return "得分和失分幾乎一樣"
    return f"平均每場{'贏' if m > 0 else '輸'} {s} 分"


def headline(top: Luck) -> str:
    if top.gap < BIG:
        return "目前沒有球隊的戰績明顯被高估，30 隊都和得失分差不多。"
    return (f"{team_name(top.abbr)} {top.w} 勝 {top.l} 敗，{_margin(top.margin)}。"
            f"照得失分算，大約該有 {top.expected:.0f} 勝。")


def _row(r: Luck, scale: float) -> str:
    def at(x: float) -> str:
        return f"{x / scale * 100:.1f}%"
    cls = ' class="big"' if abs(r.gap) >= BIG else ""
    return (f'<li{cls}><a class="nm" href="/team/{r.abbr.lower()}/">{badge_html(r.abbr)}<b>{esc(team_name(r.abbr))}</b></a>'
            f'<span class="ovr-t" role="img" aria-label="實際 {r.w} 勝，該有 {r.expected:.1f} 勝" title="{r.w} 勝 {r.l} 敗，該有 {r.expected:.1f} 勝">'
            f'<i class="ln" style="left:{at(min(r.w, r.expected))};width:{at(abs(r.gap))}"></i>'
            f'<i class="ex" style="left:{at(r.expected)}"></i><i class="ac" style="left:{at(r.w)}"></i></span>'
            f'<b class="n df">{signed(r.gap)}</b></li>')


def _close(rs: List[Luck]) -> str:
    named = [r for r in rs if r.gap >= BIG][:3]
    if not named:
        return ""
    told = "，".join(f"{esc(team_name(r.abbr))} {r.close_w} 勝 {r.close_l} 敗" for r in named)
    return f"<h2>險勝幫了多少？</h2><p>分差 {CLOSE} 分以內的比賽：{told}。</p>"


def overrated_page(v: View) -> Optional[seo.Page]:
    if not has_overrated(v):
        return None
    season = v.current_season
    rs = rows(v.all_final, season)
    last = max(g.game_date_et for g in v.all_final if counts(g, season))
    over = not has_remaining(v.season_games, season)
    scale = max(max(r.w, r.expected) for r in rs) + 1
    low = rs[-1]
    under = (f"<p>另一頭是{esc(team_name(low.abbr))}：{low.w} 勝 {low.l} 敗，{_margin(low.margin)}，照得失分該有 {low.expected:.0f} 勝。</p>"
             if low.gap <= -BIG else "")
    crumbs = [("首頁", "/"), ("誰的戰績被高估", None)]
    body = (breadcrumb(*crumbs) + "<h1>誰的戰績被高估了？</h1>"
            f'<p class="bk-l">{esc(headline(rs[0]))}</p>'
            f'<p class="meta bk-m">{esc(season)} 例行賽，計至 {last.month}/{last.day}（美東）的比賽{"" if over else "，每天更新"}。</p>'
            '<p class="ovr-k"><span><i class="ac"></i>實際勝場</span><span><i class="ex"></i>照得失分該有的勝場</span>'
            "<span>右邊數字：多贏或少贏幾場</span></p>"
            f'<ol class="ovr">{"".join(_row(r, scale) for r in rs)}</ol>{under}'
            + _close(rs)
            + f"<h2>被高估的球隊後來怎樣？</h2><p>{EVIDENCE}</p>"
            f"<h2>怎麼算？</h2><p>贏 1 分和贏 30 分都算一勝，但常贏很多的球隊通常比較強。這裡用總得分和總失分估計該贏幾場："
            f"得分的 {EXPONENT} 次方，除以得分與失分各自 {EXPONENT} 次方的總和，再乘上場數。沒有算傷兵和對手強弱。</p>"
            '<p><a href="/standings/">看完整戰績排行</a></p>')
    return seo.Page(OVERRATED_PATH, f"NBA 誰的戰績被高估了？{season} 30 隊排行｜{site.SITE_NAME}",
                    f"NBA {season} 30 隊的實際勝場，和照得分失分該有的勝場相比，看誰的戰績被高估、誰被低估，每日更新。",
                    body, lastmod=data_date(v), crumbs=crumbs)
