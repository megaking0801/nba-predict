"""Projected playoff bracket page (/playoffs/): shows the Elo simulation from webui.public.outlook.
Pure: View + Outlook -> Page, deterministic. Omitted when no regular-season game is left.

The bracket is a projection, not the standings: seeds go by expected wins, and a slot of a later round holds the
team of its two feeders that reaches that round more often. The number in a slot is always the chance to reach
that round over all simulations, not the chance to win the drawn series."""
from __future__ import annotations

import datetime as dt
from typing import Dict, List, Optional, Tuple

from jobs.teams import require_abbr

from webui.public import seo, site
from webui.public.model import View
from webui.public.outlook import (MIN_MOVE_POINTS, MAX_MOVERS, N_SIMS, Outlook, current_odds, movers,
                                  whole_pct)
from webui.public.playoffs import TeamOdds
from webui.public.render import badge_html, breadcrumb, esc, team_name
from webui.public.standings import data_date
from webui.public.team_meta import EAST, TEAM_META, WEST

PLAYOFFS_PATH = "/playoffs/"
SAFE_PCT, OUT_PCT = 90, 10          # whole percent: from 90 up a spot is close to safe, from 10 down close to gone
SPOTS = 8                           # playoff teams per conference
PAIRINGS = (0, 7, 3, 4, 2, 5, 1, 6)     # top to bottom: 1-8, 4-5, 3-6, 2-7 (as in playoffs.simulate)
# round -> (TeamOdds field, heading, what the number is, wording of the link label)
ROUNDS = (("playoff", "首輪", "進季後賽的機率", "進季後賽機率"),
          ("r2", "第二輪", "打進的機率", "打進第二輪機率"),
          ("conf_final", "分區冠軍賽", "打進的機率", "打進分區冠軍賽機率"))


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
    """The table's numbers; the same as Outlook.now (one definition of seed, sigma and simulation count)."""
    return current_odds(v)


def _name(a: str) -> str:
    a = require_abbr(a)
    return f'<a class="nm" href="/team/{a.lower()}/">{esc(team_name(a))}</a>'


def _record(o: TeamOdds) -> str:
    return f"{o.wins_now}–{o.losses_now}"


# ---------------------------------------------------------------- the one-sentence conclusion
def _conf(odds: Dict[str, TeamOdds], conf: str) -> List[str]:
    """Teams of a conference in projected order: expected wins, then playoff chance."""
    return sorted((t for t in odds if TEAM_META[t][0] == conf), key=lambda t: (-odds[t].exp_w, -odds[t].playoff, t))


def _race(odds: Dict[str, TeamOdds], conf: str) -> Tuple[int, List[str]]:
    """(spots not close to safe, teams still in between, best chance first), judged on the displayed percent."""
    pct = {t: whole_pct(odds[t].playoff) for t in _conf(odds, conf)}
    mid = sorted((t for t, p in pct.items() if OUT_PCT < p < SAFE_PCT), key=lambda t: (-odds[t].playoff, t))
    return max(0, SPOTS - sum(p >= SAFE_PCT for p in pct.values())), mid


def _race_clause(conf: str, spots: int, mid: List[str], first: bool) -> str:
    if not mid:
        return f"{conf}有 {SPOTS - spots} 隊進季後賽的機率在 {SAFE_PCT}% 以上，其他隊都在 {OUT_PCT}% 以下"
    names = "、".join(team_name(t) for t in mid)
    if not spots:
        return f"{conf}已有 {SPOTS} 隊進季後賽的機率在 {SAFE_PCT}% 以上，{names}還有機會"
    left = f"{conf}{'季後賽' if first else ''}{' ' if spots == SPOTS else '最後 '}{spots} 席"
    if len(mid) <= spots:
        return f"{left}還沒定，機率最高的是{names}"
    return f"{left}有 {len(mid)} 隊在爭"


def conclusion(odds: Dict[str, TeamOdds]) -> Tuple[str, str]:
    """(the headline sentence, the line that names the teams in it; "" when the headline says it all)."""
    race = {c: _race(odds, c) for c in (WEST, EAST)}
    clauses = [_race_clause(c, *race[c], first=c == WEST) for c in race]
    if all(not mid and not spots for spots, mid in race.values()):
        clauses = [f"兩區各有 {SPOTS} 隊進季後賽的機率在 {SAFE_PCT}% 以上，其他隊都在 {OUT_PCT}% 以下"]
    lead = ("；" if any("，" in c for c in clauses) else "，").join(clauses) + "。"
    named = [f"{c}是{'、'.join(team_name(t) for t in mid)}" for c, (spots, mid) in race.items() if len(mid) > spots > 0]
    if not named:
        return lead, ""
    return lead, (f"在爭的球隊，{'；'.join(named)}。這裡把進季後賽機率高於 {OUT_PCT}%、低於 {SAFE_PCT}% 的球隊算作在爭。")


# ---------------------------------------------------------------- the bracket
def bracket(odds: Dict[str, TeamOdds], conf: str) -> Tuple[List[List[str]], List[str]]:
    """([8, 4, 2 teams, top to bottom], the other teams of the conference in projected order)."""
    order = _conf(odds, conf)
    rounds = [[order[k] for k in PAIRINGS]]
    for field, *_ in ROUNDS[1:]:
        prev = rounds[-1]
        rounds.append([max(prev[i:i + 2], key=lambda t: (getattr(odds[t], field), -order.index(t)))
                       for i in range(0, len(prev), 2)])
    return rounds, order[SPOTS:]


def _spoken(p: float) -> str:
    return fmt_odds(p).replace("<", "不到 ").replace(">", "超過 ")


def _slot(t: str, p: float, what: str, seed: Optional[int] = None) -> str:
    a = require_abbr(t)
    name = team_name(a)
    label = (f"第 {seed} 名 " if seed else "") + f"{name}，{what} {_spoken(p)}"
    no = f'<span class="sn n">{seed}</span>' if seed else ""
    return (f'<a class="sl" href="/team/{a.lower()}/" aria-label="{esc(label)}">{no}{badge_html(a)}'
            f'<span class="nm">{esc(name)}</span><b class="n">{esc(fmt_odds(p))}</b></a>')


def _side(conf: str, odds: Dict[str, TeamOdds], cls: str) -> str:
    rounds, rest = bracket(odds, conf)
    seed = {t: i for i, t in enumerate(_conf(odds, conf), 1)}
    cols = []
    for (field, head, sub, what), teams in zip(ROUNDS, rounds):
        slots = [_slot(t, getattr(odds[t], field), what, seed[t] if field == "playoff" else None) for t in teams]
        pairs = "".join(f"<li>{slots[i]}{slots[i + 1]}</li>" for i in range(0, len(slots), 2))
        cols.append(f'<div class="rd"><h4>{head}<span>{sub}</span></h4><ul>{pairs}</ul></div>')
    nxt = rest[:3]
    out = ""
    if nxt:
        out = (f'<div class="ou"><h4>第 {SPOTS + 1} 到 {SPOTS + len(nxt)} 名<span>進季後賽的機率</span></h4><ul>'
               + "".join(f"<li>{_slot(t, odds[t].playoff, ROUNDS[0][3])}</li>" for t in nxt) + "</ul></div>")
    return (f'<section class="side {cls}" aria-label="{esc(conf)}預估對戰"><h3>{esc(conf)}</h3>'
            f'<div class="rds">{"".join(cols)}</div>{out}</section>')


def _champion(odds: Dict[str, TeamOdds]) -> str:
    top, second = sorted(odds, key=lambda t: (-odds[t].title, -odds[t].exp_w, t))[:2]
    a = require_abbr(top)
    also = (f'<p>其次是{esc(team_name(second))} <span class="n">{esc(fmt_odds(odds[second].title))}</span></p>'
            if odds[second].title > 0 else "")
    return (f'<section class="champ" aria-label="總冠軍"><h3>奪冠機率最高</h3>{badge_html(a)}'
            f'<a class="cn" href="/team/{a.lower()}/">{esc(team_name(a))}</a>'
            f'<b class="cp">{esc(fmt_odds(odds[top].title))}</b>{also}</section>')


def _tree(odds: Dict[str, TeamOdds]) -> str:
    return ('<h2 class="vh">預估對戰</h2>'
            f'<div class="bkt">{_champion(odds)}{_side(WEST, odds, "w")}{_side(EAST, odds, "e")}</div>'
            '<div class="lim"><p>這些機率只從比分推算，沒有計入傷兵。</p>'
            # measured in docs/handoff/2026-12-23-playoff-calibration-result.md §2
            '<p>球季前段，強隊的機率容易偏高：過去 9 季，預測 80% 以上的球隊平均為 95%，實際約 88% 進季後賽。</p>'
            '<p>名次依預期勝場排。第二輪起，每格放前一組兩隊中較可能走到那一輪的一隊。'
            '第 7、8 名的席位實際由附加賽決定，模擬時已算進去。</p></div>')


def _movers(outlook: Outlook) -> str:
    """What the latest game day changed. The date is shown because it is not always yesterday."""
    if outlook.prev is None or outlook.last_day is None:
        return ""
    day = f"{outlook.last_day.month}/{outlook.last_day.day}"
    items = "".join(
        f'<li>{badge_html(m.team)}{_name(m.team)}<span class="mv-p n">{esc(fmt_odds(outlook.prev[m.team].playoff))} 變 '
        f'<b>{esc(fmt_odds(outlook.now[m.team].playoff))}</b></span>'
        f'<span class="mv-d">{"升" if m.points > 0 else "降"} <span class="n">{abs(m.points)}</span> 個百分點</span></li>'
        for m in movers(outlook))
    left = f"這天還有 {outlook.unfinished} 場沒有賽果，先算已完賽的。" if outlook.unfinished else ""
    rows = f'<ul class="mv">{items}</ul>' if items else f"<p>沒有球隊的變動達到 {MIN_MOVE_POINTS} 個百分點。</p>"
    return (f'<h2><span class="n">{day}</span> 的比賽讓誰變最多</h2><p class="meta">美東日期。把這天的賽果算進去之前與之後，'
            f'各隊進季後賽機率的差別。變動 {MIN_MOVE_POINTS} 個百分點以上才列，最多 {MAX_MOVERS} 隊。{left}</p>{rows}')


# ---------------------------------------------------------------- full tables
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
            '<th scope="col" class="n x">進第二輪</th><th scope="col" class="n">進總冠軍賽</th>'
            '<th scope="col" class="n">奪冠</th></tr></thead>')
    return (f'<section class="conf"><h2>{esc(conf)}各隊機率</h2><div class="scroll"><table class="bt">'
            f'<caption class="vh">{esc(conf)}球隊季後賽與奪冠機率</caption>{head}<tbody>{"".join(rows)}</tbody>'
            '</table></div></section>')


def playoffs_page(v: View, outlook: Outlook, schedule_updated: dt.date) -> seo.Page:
    odds = outlook.now
    crumbs = [("首頁", "/"), ("季後賽對戰表", None)]
    lead, named = conclusion(odds)
    body = (breadcrumb(*crumbs) + f"<h1>NBA 季後賽對戰表 {esc(v.current_season)}</h1>"
            f'<p class="bk-l">{esc(lead)}</p>'
            '<p class="meta bk-m">這是預估對戰，不是目前排名。數字是走到那一輪的機率。'
            '<a href="/play-in/">附加賽對戰與規則</a></p>'
            + _tree(odds) + (f"<p>{esc(named)}</p>" if named else "")
            + f'<p class="meta">依 Elo 模擬 {N_SIMS:,} 次剩餘賽程。賽程資料更新：'
            f'<span class="n">{schedule_updated.month}/{schedule_updated.day}</span>（美東）</p>'
            + _movers(outlook)
            + _conf_table(WEST, odds) + _conf_table(EAST, odds)
            + '<p class="fn">模擬時每隊評分會隨機浮動，幅度依過去球季的評分變化估計；浮動以最近一場完賽後的 Elo 評分為中心，不隨模擬中的比賽結果調整，也未逐項計入傷兵與交易。</p>'
            '<p class="fn">球季前段的 95% 與 88%，取自過去 9 季打完 20% 與 35% 賽程時的預測。</p>'
            '<p class="fn">例行賽結束時同勝率的名次以隨機順序排列，未套用官方破同分規則，邊緣球隊的進季後賽機率可能有些落差。</p>'
            '<p class="fn">這裡的機率依 Elo 評分模擬，與每場比賽頁面上目前啟用模型的勝率預測是分開的兩套算法，數字不一定一致。</p>'
            '<p class="fn">機率低於 1% 顯示為 &lt;1%，高於 99% 顯示為 &gt;99%；機率四捨五入至整數，加總可能不等於 100%。</p>')
    return seo.Page(PLAYOFFS_PATH, f"NBA 季後賽機率與對戰表 {v.current_season}：奪冠機率每日更新｜{site.SITE_NAME}",
                    "NBA 季後賽對戰表預測：從比分模擬剩餘賽程，列出東西區預估對戰、各隊進季後賽與晉級各輪的機率、奪冠機率，每日更新。",
                    body, lastmod=schedule_updated, crumbs=crumbs)
