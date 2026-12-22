"""Playoff and title odds page (/playoffs/): shows the Elo simulation from webui.public.playoffs.
Pure: View -> Page, deterministic (the seed is the ET date of the data). Omitted when no regular-season game is left."""
from __future__ import annotations

import datetime as dt
from typing import Dict, List, Optional

from jobs.teams import require_abbr

from webui.public import seo, site
from webui.public.model import View
from webui.public.playoffs import TeamOdds, estimate_sigma_full, has_remaining, ratings_now, simulate
from webui.public.render import badge_html, breadcrumb, esc, note_list, team_name
from webui.public.standings import data_date
from webui.public.team_meta import EAST, TEAM_META, WEST

PLAYOFFS_PATH = "/playoffs/"
N_SIMS = 10000
TILES = 8


def fmt_odds(p: float) -> str:
    """Whole-number percent. Exactly 0 -> 0%, under half a percent -> <1%, from 99.5% up (but not 1) -> >99%."""
    if p <= 0:
        return "0%"
    if p >= 1:
        return "100%"
    if p < 0.005:
        return "<1%"
    if p >= 0.995:
        return ">99%"
    return f"{int(p * 100 + 0.5)}%"


def schedule_date(v: View) -> dt.date:
    """The date shown as 賽程資料更新 and used as the seed: ET date of the data (same time as the footer's
    資料更新), today's ET date when the data time is unknown."""
    return data_date(v)


def run_simulation(v: View) -> Optional[Dict[str, TeamOdds]]:
    if not has_remaining(v.season_games, v.current_season):
        return None
    seed = int(schedule_date(v).strftime("%Y%m%d"))
    return simulate(v.season_games, v.all_final, v.current_season,
                    ratings_now(v.all_final, season=v.current_season), n=N_SIMS, seed=seed,
                    sigma_full=estimate_sigma_full(v.all_final, v.current_season))


def _name(a: str) -> str:
    a = require_abbr(a)
    return f'<a class="nm" href="/team/{a.lower()}/">{esc(team_name(a))}</a>'


def _record(o: TeamOdds) -> str:
    return f"{o.wins_now}–{o.losses_now}"


def _notes(odds: Dict[str, TeamOdds]) -> str:
    top = max(odds, key=lambda t: (odds[t].title, t))
    share = {c: sum(o.title for t, o in odds.items() if TEAM_META[t][0] == c) for c in (EAST, WEST)}
    big = max(share, key=lambda c: share[c])
    other = WEST if big == EAST else EAST
    return note_list([
        (fmt_odds(odds[top].title), f"{team_name(top)}奪冠機率最高，是 30 隊中最高的一隊。"),
        ("8", "每個分區有 8 隊進季後賽，第 7 至 10 名先打附加賽。"),
        (fmt_odds(share[big]), f"{big}球隊合計的奪冠機率約 {fmt_odds(share[big])}，{other}約 {fmt_odds(share[other])}。"),
    ], "h")


def _tiles(odds: Dict[str, TeamOdds]) -> str:
    best = sorted(odds, key=lambda t: (-odds[t].title, -odds[t].exp_w, t))[:TILES]
    items = "".join(
        f'<div class="tile">{badge_html(t)}<span class="who">{_name(t)}'
        f'<span class="sd">{esc(TEAM_META[t][0])} {esc(_record(odds[t]))}</span></span>'
        f'<b class="big n">{esc(fmt_odds(odds[t].title))}</b><p class="sub">奪冠機率</p></div>' for t in best)
    return f'<h2 style="margin-top:40px">奪冠機率最高的 {TILES} 隊</h2><div class="pg-tiles">{items}</div>'


def _cell(p: float, cls: str = "") -> str:
    zero = p < 0.005
    return (f'<td class="pp n{cls}"><span class="pc2">{esc(fmt_odds(p))}</span>'
            f'<span class="pb{" z" if zero else ""}"><i style="width:{p * 100:.1f}%"></i></span></td>')


def _conf_table(conf: str, odds: Dict[str, TeamOdds]) -> str:
    teams = sorted((t for t in odds if TEAM_META[t][0] == conf), key=lambda t: (-odds[t].playoff, -odds[t].exp_w, t))
    rows = []
    for t in teams:
        o = odds[t]
        a = require_abbr(t)
        rows.append(
            f'<tr><td class="tm"><span class="tmw">{badge_html(a)}<span>{_name(a)}'
            f'<span class="sk">{esc(_record(o))}</span></span></span></td>'
            f'<td class="n x">{esc(_record(o))}</td><td class="n x">{o.exp_w:.1f}</td>'
            f'{_cell(o.playoff)}{_cell(o.r2, " x")}{_cell(o.finals)}{_cell(o.title, " ch")}</tr>')
    head = ('<thead><tr><th scope="col">球隊</th><th scope="col" class="n x">目前戰績</th>'
            '<th scope="col" class="n x">預期勝場</th><th scope="col" class="n">進季後賽</th>'
            '<th scope="col" class="n x">進第二輪</th><th scope="col" class="n">分區冠軍</th>'
            '<th scope="col" class="n">總冠軍</th></tr></thead>')
    return (f'<section class="conf"><h2>{esc(conf)}</h2><div class="scroll"><table class="bt">'
            f'<caption class="vh">{esc(conf)}球隊季後賽與奪冠機率</caption>{head}<tbody>{"".join(rows)}</tbody>'
            '</table></div></section>')


def playoffs_page(v: View, odds: Dict[str, TeamOdds], schedule_updated: dt.date) -> seo.Page:
    crumbs = [("首頁", "/"), ("季後賽", None)]
    body = (breadcrumb(*crumbs) + f"<h1>NBA 季後賽與奪冠機率 {esc(v.current_season)}</h1>"
            f'<p class="meta">依 Elo 模擬 {N_SIMS:,} 次剩餘賽程。賽程資料更新：'
            f'<span class="n">{schedule_updated.month}/{schedule_updated.day}</span>（美東）</p>'
            + _notes(odds) + _tiles(odds)
            + _conf_table(EAST, odds) + _conf_table(WEST, odds)
            + '<p class="fn">模擬時每隊評分會隨機浮動，幅度依過去球季的評分變化估計；浮動以最近一場完賽後的 Elo 評分為中心，不隨模擬中的比賽結果調整，也未逐項計入傷兵與交易。</p>'
            # measured in docs/handoff/2026-12-23-playoff-calibration-result.md §2
            '<p class="fn">球季前段，強隊進季後賽的機率容易偏高：過去 9 季在打完 20% 與 35% 賽程時，預測 80% 以上的球隊平均為 95%，實際約 88% 進季後賽。</p>'
            '<p class="fn">例行賽結束時同勝率的名次以隨機順序排列，未套用官方破同分規則，邊緣球隊的進季後賽機率可能有些落差。</p>'
            '<p class="fn">這裡的機率依 Elo 評分模擬，與每場比賽頁面上目前啟用模型的勝率預測是分開的兩套算法，數字不一定一致。</p>'
            '<p class="fn">機率低於 1% 顯示為 &lt;1%，高於 99% 顯示為 &gt;99%；表中機率四捨五入至整數，各欄加總可能不等於 100%。</p>')
    return seo.Page(PLAYOFFS_PATH, f"NBA 季後賽機率與奪冠機率 {v.current_season}｜{site.SITE_NAME}",
                    f"依 Elo 評分模擬 {N_SIMS:,} 次剩餘例行賽程，列出 NBA 30 隊的預期勝場、進季後賽、晉級各輪與奪冠機率。",
                    body, lastmod=schedule_updated, crumbs=crumbs)
