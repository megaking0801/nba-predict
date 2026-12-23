"""Standings page (/standings/): regular season only, computed from the finals the build already holds.
Pure: View -> Page. Order: win percentage, then the official tie-break rules (seeding.py)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from jobs.teams import require_abbr

from webui.public import seo, site
from webui.public.model import Game, View
from webui.public.playoffs import ratings_now
from webui.public.render import badge_html, breadcrumb, esc, team_name
from webui.public.seeding import seeding
from webui.public.stats import et_date
from webui.public.team_meta import EAST, TEAM_META, WEST

STANDINGS_PATH = "/standings/"
PLAY_IN_NOTE = "以上 1–6 名直接晉級季後賽；以下 7–10 名打附加賽"
OUT_NOTE = "以下 11–15 名未進附加賽"


@dataclass(frozen=True)
class Row:
    abbr: str
    w: int
    l: int
    pct: float
    gb: float
    last10: Tuple[int, int]
    streak: int                  # +n: n straight wins, -n: n straight losses, 0: no games
    home: Tuple[int, int]
    away: Tuple[int, int]
    elo: Optional[float]


def counts(g: Game, season: str) -> bool:
    """The record rule shared with the simulation: regular season, final, trusted score, no cup final."""
    return (g.season == season and g.season_type == "regular" and g.status == "final"
            and not g.is_cup_final and not g.score_suspect and g.margin is not None)


def data_date(v: View) -> dt.date:
    """ET date of the data (when the build last read fresh rows); today (ET) when the time is unknown."""
    return et_date(v.updated_at) if v.updated_at is not None else v.today_et


def standings(finals: List[Game], season: str, elo_now: Dict[str, float]) -> Dict[str, List[Row]]:
    games: Dict[str, List[Tuple[bool, bool]]] = {t: [] for t in TEAM_META}      # (won, at home), in date order
    for g in sorted((g for g in finals if counts(g, season)), key=lambda x: (x.game_date_et, x.bdl_id)):
        h, a = require_abbr(g.home), require_abbr(g.away)
        games[h].append((g.margin > 0, True))
        games[a].append((g.margin < 0, False))
    tally = {}
    for t, gs in games.items():
        w = sum(1 for won, _ in gs if won)
        l = len(gs) - w
        tail = gs[-10:]
        streak = 0
        for won, _ in reversed(gs):
            if streak and (won != (streak > 0)):
                break
            streak += 1 if won else -1
        tally[t] = dict(
            w=w, l=l, pct=(w / (w + l) if gs else 0.0),
            last10=(sum(1 for won, _ in tail if won), sum(1 for won, _ in tail if not won)),
            streak=streak,
            home=(sum(1 for won, h in gs if h and won), sum(1 for won, h in gs if h and not won)),
            away=(sum(1 for won, h in gs if not h and won), sum(1 for won, h in gs if not h and not won)))
    out: Dict[str, List[Row]] = {}
    orders = seeding(g for g in finals if counts(g, season)).order
    for conf in (EAST, WEST):
        order = orders[conf]
        lead = tally[order[0]]
        out[conf] = [Row(t, tally[t]["w"], tally[t]["l"], tally[t]["pct"],
                         ((lead["w"] - tally[t]["w"]) + (tally[t]["l"] - lead["l"])) / 2,
                         tally[t]["last10"], tally[t]["streak"], tally[t]["home"], tally[t]["away"],
                         elo_now.get(t))
                     for t in order]
    return out


# ---------------------------------------------------------------- html
def _fig(x) -> str:
    return f'<span class="fig">{esc(x)}</span>'


def _gb(x: float) -> str:
    return f"{x:g}"


def conference_lead(conf: str, rows: List[Row]) -> str:
    """The quotable sentence above a conference table, built from the real rows. No leader is claimed
    before any game is played, and tied leaders are not reduced to one."""
    top = rows[0]
    c = esc(conf)
    if top.w + top.l == 0:
        return f'<p class="lead">{c} {_fig(len(rows))} 隊目前都是 {_fig(0)} 勝 {_fig(0)} 敗，開賽後依勝率排名。</p>'
    if top.w == 0:
        return f'<p class="lead">{c}目前還沒有球隊取得本季勝場。</p>'
    gap = rows[6].gb - rows[5].gb
    a, b = rows[5], rows[6]
    tail = (f"第 6 名與第 7 名差 {_fig(_gb(gap))} 場勝差。" if gap > 0
            else "第 6 名與第 7 名戰績相同。" if (a.w, a.l) == (b.w, b.l) else "第 6 名與第 7 名沒有勝差。")
    tied = [r for r in rows if r.pct == top.pct]
    if len(tied) >= 2:
        head = f"{c}目前有 {_fig(len(tied))} 隊以 {_fig(top.w)} 勝 {_fig(top.l)} 敗並列第一，"
    else:
        head = f"{c}目前由{esc(team_name(top.abbr))}以 {_fig(top.w)} 勝 {_fig(top.l)} 敗領先，"
    return f'<p class="lead">{head}{tail}</p>'


def _streak(n: int) -> str:
    return "—" if n == 0 else (f"連 {n} 勝" if n > 0 else f"連 {-n} 敗")


def _wl(t: Tuple[int, int]) -> str:
    return f"{t[0]}-{t[1]}"


def _team_cell(r: Row) -> str:
    a = require_abbr(r.abbr)
    return (f'<td class="tm"><span class="tmw">{badge_html(a)}<span>'
            f'<a class="nm" href="/team/{a.lower()}/">{esc(team_name(a))}</a>'
            f'<span class="sk">{esc(_streak(r.streak))}</span></span></span></td>')


def _row_html(i: int, r: Row) -> str:
    cls = ' class="cut"' if i == 6 else (' class="pi"' if i == 10 else "")
    # the formula can go below zero early in the season (a team with more games played than the leader);
    # show that as 0, and a dash only for the leader itself
    gb = "—" if i == 1 else _gb(max(r.gb, 0.0))
    return (f'<tr{cls}><td class="rk">{i}</td>{_team_cell(r)}'
            f'<td class="n w">{r.w}</td><td class="n">{r.l}</td><td class="n w">{r.pct:.3f}</td>'
            f'<td class="n x">{gb}</td><td class="n">{_wl(r.last10)}</td>'
            f'<td class="x">{esc(_streak(r.streak))}</td><td class="n x">{_wl(r.home)}</td>'
            f'<td class="n x">{_wl(r.away)}</td>'
            f'<td class="n x">{"—" if r.elo is None else f"{r.elo:.0f}"}</td></tr>')


def conference_table(conf: str, rows: List[Row]) -> str:
    head = ('<thead><tr><th scope="col" class="rkh">名次</th><th scope="col">球隊</th>'
            '<th scope="col" class="n">勝</th><th scope="col" class="n">敗</th><th scope="col" class="n">勝率</th>'
            '<th scope="col" class="n x">勝差</th><th scope="col" class="n l10">近 10 場</th>'
            '<th scope="col" class="x">連勝/連敗</th><th scope="col" class="n x">主場</th>'
            '<th scope="col" class="n x">客場</th><th scope="col" class="n x">Elo</th></tr></thead>')
    body = []
    for i, r in enumerate(rows, 1):
        body.append(_row_html(i, r))
        if i == 6:
            body.append(f'<tr class="lbl"><td colspan="11">{esc(PLAY_IN_NOTE)}，'
                        '<a href="/play-in/">看附加賽對戰與規則</a></td></tr>')
        elif i == 10:
            body.append(f'<tr class="lbl"><td colspan="11">{esc(OUT_NOTE)}</td></tr>')
    return (f'<div class="scroll"><table class="bt"><caption class="vh">{esc(conf)}戰績排行</caption>'
            f'{head}<tbody>{"".join(body)}</tbody></table></div>')


def standings_page(v: View) -> seo.Page:
    from webui.public.overrated import has_overrated            # imports this module: import here to avoid a cycle
    flattered = '<p><a href="/overrated/">看誰的戰績被高估</a></p>' if has_overrated(v) else ""
    season = v.current_season
    elo = ratings_now(v.all_final, season=season)
    table = standings(v.all_final, season, {t: elo.get(t) for t in TEAM_META})
    played = [g.game_date_et for g in v.all_final if counts(g, season)]
    crumbs = [("首頁", "/"), ("戰績排行", None)]
    lede = (f"{esc(season)} 例行賽，戰績計至 {max(played).month}/{max(played).day}（美東）的比賽。" if played
            else f"{esc(season)} 例行賽尚未開打，每隊都是 0 勝 0 敗。")
    secs = "".join(f'<section class="sec">{conference_lead(c, table[c])}{conference_table(c, table[c])}</section>'
                   for c in (EAST, WEST))
    body = (breadcrumb(*crumbs) + f'<h1>NBA 戰績排行</h1><p class="lede">{lede}</p>' + secs
            + '<p><a href="/streaks/">看 30 隊連勝連敗榜</a></p>' + flattered +
            '<p class="fn">同勝率的球隊依 NBA 官方規則排列：先比對戰成績、分組第一、分組與分區戰績，再比得失分差。</p>'
            '<p class="fn">Elo 為本站依比賽結果計算的球隊評分，數字越高代表近期整體表現越強。</p>')
    return seo.Page(STANDINGS_PATH, f"NBA 戰績排行 {season}：東西區排名與勝差，每日更新｜{site.SITE_NAME}",
                    f"{season} 賽季 NBA 東西區戰績排行：勝敗、勝率、勝差、近 10 場、連勝連敗、主客場與球隊 Elo。",
                    body, lastmod=data_date(v), crumbs=crumbs)
