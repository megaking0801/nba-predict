"""Whose remaining schedule is hardest (/hardest/). Pure: View -> rows / Page, no DB.
Measure: an average team (rating = mean of the 30) plays each team's remaining regular-season games, home court
included. Its expected wins, minus what it would win on an average schedule of the same length, rank the teams."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from jobs.ratings import Elo

from webui.public import seo, site
from webui.public.model import View
from webui.public.playoffs import ratings_now
from webui.public.render import badge_html, breadcrumb, esc, team_name
from webui.public.schedule import items
from webui.public.standings import counts, data_date
from webui.public.team_meta import TEAM_META

HARDEST_PATH = "/hardest/"
MIN_LEFT = 5                        # games every team still has to play, before the page exists
STRONG = 10                         # a strong opponent is in the top ten by today's rating
BIG = 0.5                           # wins; a difference worth naming


@dataclass(frozen=True)
class Rest:
    abbr: str
    games: int
    home: int
    strong: int
    back_to_back: int               # games on the day after another game
    loss: float                     # average chance that an average team loses these games
    diff: float                     # its wins compared with an average schedule; negative = harder


def rows(v: View, elo: Elo) -> List[Rest]:
    """Hardest first; teams with no game left are not listed."""
    base = sum(elo.get(t) for t in TEAM_META) / len(TEAM_META)
    strong = set(sorted(TEAM_META, key=lambda t: (-elo.get(t), t))[:STRONG])
    found = []
    for t in sorted(TEAM_META):
        left = [i for i in items(v, t, elo) if i.upcoming and i.game.season_type == "regular"]
        if left:
            loss = sum(1.0 / (1.0 + 10.0 ** ((base + (elo.hca if i.home else -elo.hca) - elo.get(i.opp)) / 400.0)) for i in left)
            found.append((t, left, loss / len(left)))
    usual = sum(x for _, _, x in found) / len(found) if found else 0.0
    out = [Rest(t, len(left), sum(i.home for i in left), sum(i.opp in strong for i in left), sum(i.second_night for i in left),
                loss, (usual - loss) * len(left)) for t, left, loss in found]
    return sorted(out, key=lambda r: (r.diff, r.abbr))


def has_hardest(rs: List[Rest]) -> bool:
    return len(rs) == len(TEAM_META) and min(r.games for r in rs) >= MIN_LEFT


def current(v: View) -> List[Rest]:
    return rows(v, ratings_now(v.all_final, season=v.current_season))


def signed(x: float) -> str:
    s = f"{abs(x):.1f}"
    return s if s == "0.0" else ("+" if x > 0 else "−") + s


def headline(rs: List[Rest]) -> str:
    hard, easy = rs[0], rs[-1]
    if hard.diff > -BIG and easy.diff < BIG:
        return "30 隊剩下的賽程差不多難，換一份賽程差不到半場。"
    return (f"{team_name(hard.abbr)}最難，{team_name(easy.abbr)}最輕鬆。同一支中等球隊去打，{team_name(hard.abbr)}的賽程會比一般少贏 "
            f"{abs(hard.diff):.1f} 場，{team_name(easy.abbr)}的多贏 {abs(easy.diff):.1f} 場。")


def _row(k: int, r: Rest, scale: float) -> str:
    side = "right" if r.diff < 0 else "left"
    cls = ' class="hard"' if r.diff <= -BIG else ' class="easy"' if r.diff >= BIG else ""
    said = f"中等球隊打這份賽程，比一般{'少' if r.diff < 0 else '多'}贏 {abs(r.diff):.1f} 場"
    return (f'<li{cls}><span class="n rk">{k}</span><a class="nm" href="/team/{r.abbr.lower()}/schedule/">{badge_html(r.abbr)}<b>{esc(team_name(r.abbr))}</b></a>'
            f'<span class="hrd-t" role="img" aria-label="{said}"><i style="{side}:50%;width:{abs(r.diff) / scale * 50:.1f}%"></i></span>'
            f'<b class="n df">{signed(r.diff)}</b><span class="x"><span class="n">{r.home} 主 {r.games - r.home} 客</span>'
            f'<span class="n">強隊 {r.strong} 場</span><span class="n">背靠背 {r.back_to_back} 次</span></span></li>')


def _back_to_back(rs: List[Rest]) -> str:
    def names(n: int) -> str:
        return "、".join(esc(team_name(r.abbr)) for r in rs if r.back_to_back == n)
    counts_ = [r.back_to_back for r in rs]
    most, least = max(counts_), min(counts_)
    if most == least:
        return ""
    return ("<h2>誰的背靠背最多？</h2><p>背靠背是連續兩天都有比賽，第二天通常比較累。"
            f"剩下的賽程裡，{names(most)}最多，{most} 次；{names(least)}最少，{f'{least} 次' if least else '一次都沒有'}。</p>")


def hardest_page(v: View, rs: List[Rest]) -> Optional[seo.Page]:
    if not has_hardest(rs):
        return None
    season = v.current_season
    played = [g.game_date_et for g in v.all_final if counts(g, season)]
    upto = f"，計至 {max(played).month}/{max(played).day}（美東）的比賽" if played else ""
    close = sum(abs(r.diff) < BIG for r in rs)
    scale = max(max(abs(r.diff) for r in rs), BIG)
    crumbs = [("首頁", "/"), ("賽程", "/schedule/"), ("剩餘賽程難度", None)]
    body = (breadcrumb(*crumbs) + "<h1>誰的剩餘賽程最難？</h1>"
            f'<p class="bk-l">{esc(headline(rs))}</p>'
            f'<p class="meta bk-m">{esc(season)} 例行賽剩餘比賽{upto}，每天更新。由難到易。</p>'
            '<p class="hrd-k"><span>少贏幾場</span><span>多贏幾場</span></p>'
            f'<ol class="hrd">{"".join(_row(k, r, scale) for k, r in enumerate(rs, 1))}</ol>'
            f'<p class="meta">強隊：目前 Elo 評分前 {STRONG} 名。點隊名看完整賽程。</p>'
            + (f"<h2>賽程難度差很多嗎？</h2><p>多半不大。30 隊裡有 {close} 隊和一般賽程差不到半場，名次差很多，實際可能只差一點點。</p>"
               if close >= len(rs) / 2 else "")
            + _back_to_back(rs)
            + "<h2>怎麼算？</h2><p>假設有一支實力剛好在聯盟平均的球隊，讓它打每一隊剩下的賽程。依對手目前的 Elo 評分和主客場，算出每場贏的機率再加總，"
              "和 30 隊賽程的平均相比。沒有算傷兵，也沒有算背靠背的疲勞。只比對手勝率的排名沒算主客場，名次會和這裡不同。</p>"
              '<p><a href="/schedule/">看 NBA 賽程表（台灣時間）</a></p>')
    return seo.Page(HARDEST_PATH, f"NBA 剩餘賽程難度排名 {season}：30 隊誰最難｜{site.SITE_NAME}",
                    f"NBA {season} 30 隊剩餘賽程難度排名：中等球隊打各隊的賽程會多贏或少贏幾場，附主客場、強隊場數與背靠背次數，每日更新。",
                    body, lastmod=data_date(v), crumbs=crumbs)
