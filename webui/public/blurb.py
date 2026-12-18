"""Generated game notes: one short sentence per fact, each paired with one figure shown beside it.

Pure functions, plain text (the caller escapes). Only facts and model numbers are stated, never reasons
or picks. The template for a fact family is chosen by (bdl_id + family index) so a rebuild gives the
same text and neighbouring games read differently.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from webui.public.context import MAX_REST_DAYS, MIN_LAST_N, _fmt_wl, _wl
from webui.public.model import Game, LiveGame
from webui.public.render import coin_flip, margin_text, team_name
from webui.public.stats import team_record, verdict

MAX_NOTES = 4
WJ = "⁠"

# family indexes (part of the template choice, keep stable)
F_PROB, F_MARGIN, F_ELO, F_FORM, F_B2B, F_SEASON, F_H2H, F_RESULT = range(8)


@dataclass(frozen=True)
class Note:
    figure: str      # short plain text shown beside the sentence, e.g. "88%"
    text: str        # one sentence ending with 。
    family: str = ""  # prob, margin, elo, form, b2b, season, h2h, result


def _pick(templates: Sequence[str], lg: LiveGame, family: int) -> str:
    return templates[(lg.game.bdl_id + family) % len(templates)]


def _wl_fig(a: int, b: int) -> str:
    return _fmt_wl((a, b))


# ---------------------------------------------------------------- probability / margin
PROB_FAV = [
    "模型預測{fav}勝率 {pct}%，{dog}為 {rest}%。",
    "{fav}對上{dog}，模型給出的勝率為 {pct}%。",
    "賽前模型估計{fav}勝率 {pct}%，{dog}勝率 {rest}%。",
    "{home}主場迎戰{away}，模型估計{fav}的勝率是 {pct}%。",
    "這場比賽的模型勝率，{fav}為 {pct}%、{dog}為 {rest}%。",
]
PROB_COIN = [
    "模型認為{away}與{home}勢均力敵，主隊勝率 {ph}%、客隊 {pa}%。",
    "這場比賽模型評估為勢均力敵，{home}勝率 {ph}%，{away}勝率 {pa}%。",
    "主隊{home}與客隊{away}的模型勝率分別為 {ph}% 與 {pa}%，勢均力敵。",
    "勢均力敵的一場，模型估計{home}勝率 {ph}%，{away}勝率 {pa}%。",
]
MARGIN_T = [
    "模型預估分差為{mt}。",
    "預估比賽結果為{mt}。",
    "依模型估計，{mt}。",
    "賽前預估的分差：{mt}。",
]


def _prob_note(lg: LiveGame) -> Note:
    g, p = lg.game, lg.pred.p_home_win
    hn, an = team_name(g.home), team_name(g.away)
    ph = int(round(p * 100))
    if coin_flip(p):
        t = _pick(PROB_COIN, lg, F_PROB)
        return Note(f"{ph}{WJ}–{WJ}{100 - ph}", t.format(home=hn, away=an, ph=ph, pa=100 - ph), "prob")
    fav_home = p > 0.5
    pct = ph if fav_home else 100 - ph
    t = _pick(PROB_FAV, lg, F_PROB)
    return Note(f"{pct}%", t.format(fav=hn if fav_home else an, dog=an if fav_home else hn,
                                    home=hn, away=an, pct=pct, rest=100 - pct), "prob")


def _margin_note(lg: LiveGame) -> Optional[Note]:
    m = lg.pred.pred_margin
    if abs(m) < 0.05:
        return None
    g = lg.game
    return Note(f"{abs(m):.1f}", _pick(MARGIN_T, lg, F_MARGIN).format(mt=margin_text(m, g.home, g.away)), "margin")


# ---------------------------------------------------------------- background facts
ELO_T = [
    "兩隊賽前 Elo 評分差 {n} 分，{hi}的評分較高。",
    "{hi}的 Elo 評分比對手高出 {n} 分。",
    "賽前 Elo 評分方面，{hi}高出 {n} 分。",
    "比較兩隊的 Elo 評分，{hi}高出 {n} 分。",
]
FORM_T = [
    "近 {k} 場，{an}戰績 {ra}，{hn}戰績 {rh}。",
    "{an}近 {k} 場 {ra}，{hn}近 {k} 場 {rh}。",
    "最近 {k} 場比賽，{an}打出 {ra}，{hn}為 {rh}。",
    "近況方面，{an}近 {k} 場 {ra}，{hn}近 {k} 場 {rh}。",
]
B2B_T = [
    "{names}連續兩天出賽。",
    "{names}這場是連續兩天出賽。",
    "賽程方面，{names}連續兩天出賽。",
]
SEASON_T = [
    "本季戰績：{an} {ra}，{hn} {rh}。",
    "{an}本季 {ra}，{hn}本季 {rh}。",
    "賽前統計，{an}本季戰績 {ra}，{hn}為 {rh}。",
    "本季累計，{an} {ra}、{hn} {rh}。",
]
H2H_T = [
    "本季兩隊已交手 {n} 次，{x} {a} 勝、{y} {b} 勝。",
    "兩隊本季交手 {n} 次，{x}拿下 {a} 勝，{y}拿下 {b} 勝。",
    "本季對戰紀錄共 {n} 場，{x} {a} 勝，{y} {b} 勝。",
]


def _elo_note(lg: LiveGame, ctx, ph, pa) -> Optional[Note]:
    g = lg.game
    gap = ctx.gaps.get(g.bdl_id)
    if gap is None or not (ph or pa):
        return None
    n = int(round(abs(gap)))
    if n == 0:
        return Note("0", "兩隊賽前的 Elo 評分幾乎相同。", "elo")
    hi = team_name(g.home if gap > 0 else g.away)
    return Note(str(n), _pick(ELO_T, lg, F_ELO).format(hi=hi, n=n), "elo")


def _form_note(lg: LiveGame, ph, pa) -> Optional[Note]:
    g = lg.game
    wa, wh = _wl(pa[-10:], g.away), _wl(ph[-10:], g.home)
    k = min(sum(wa), sum(wh))
    if k < MIN_LAST_N:
        return None
    wa, wh = _wl(pa[-k:], g.away), _wl(ph[-k:], g.home)
    fig = wh if wh[0] >= wa[0] else wa
    return Note(_wl_fig(*fig), _pick(FORM_T, lg, F_FORM).format(
        k=k, an=team_name(g.away), hn=team_name(g.home), ra=_fmt_wl(wa), rh=_fmt_wl(wh)), "form")


def _b2b_note(lg: LiveGame, ph, pa) -> Optional[Note]:
    g = lg.game
    names = []
    for ab, pr in ((g.away, pa), (g.home, ph)):
        if pr:
            d = (g.game_date_et - pr[-1].game_date_et).days
            if d == 1 and d <= MAX_REST_DAYS:
                names.append(team_name(ab))
    if not names:
        return None
    return Note("連2日", _pick(B2B_T, lg, F_B2B).format(names="與".join(names)), "b2b")


def _season_note(lg: LiveGame, ph, pa) -> Optional[Note]:
    g = lg.game
    ra, rh = team_record(pa, g.away, g.season), team_record(ph, g.home, g.season)
    if not (sum(ra) and sum(rh)):
        return None
    fig = rh if rh[0] >= ra[0] else ra
    return Note(_wl_fig(*fig), _pick(SEASON_T, lg, F_SEASON).format(
        an=team_name(g.away), hn=team_name(g.home), ra=_fmt_wl(ra), rh=_fmt_wl(rh)), "season")


def _h2h_note(lg: LiveGame, games: Sequence[Game]) -> Optional[Note]:
    g = lg.game
    seen: Dict[int, Game] = {}
    for x in games:
        if (x.bdl_id != g.bdl_id and x.season == g.season and x.status == "final" and not x.score_suspect
                and x.margin is not None and {x.home, x.away} == {g.home, g.away}
                and x.game_date_et < g.game_date_et):
            seen[x.bdl_id] = x
    if not seen:
        return None
    wins = {g.home: 0, g.away: 0}
    for x in seen.values():
        wins[x.home if x.margin > 0 else x.away] += 1
    lead, other = (g.home, g.away) if wins[g.home] >= wins[g.away] else (g.away, g.home)
    a, b = wins[lead], wins[other]
    return Note(_wl_fig(a, b), _pick(H2H_T, lg, F_H2H).format(
        n=len(seen), x=team_name(lead), y=team_name(other), a=a, b=b), "h2h")


# ---------------------------------------------------------------- public API
def pregame_notes(lg: LiveGame, ctx, h2h_games: List[Game]) -> List[Note]:
    """2-4 notes (fewer only when few facts exist; [] when none). Probability note first when eligible."""
    g = lg.game
    ph, pa = ctx.prior(g.home, g), ctx.prior(g.away, g)
    out: List[Note] = []
    if lg.pred.eligible:
        out.append(_prob_note(lg))
        m = _margin_note(lg)
        if m:
            out.append(m)
    background: List[Optional[Note]] = [
        _b2b_note(lg, ph, pa),
        _elo_note(lg, ctx, ph, pa),
        _form_note(lg, ph, pa),
        _season_note(lg, ph, pa),
        _h2h_note(lg, h2h_games),
    ]
    facts = [n for n in background if n]
    if len(facts) > 1:       # keep a back-to-back first, rotate the rest so games differ
        head = facts[:1] if background[0] else []
        rest = facts[len(head):]
        r = (g.bdl_id // len(rest)) % len(rest) if rest else 0   # not id % n: that is the template pick
        facts = head + rest[r:] + rest[:r]
    out.extend(facts[:max(0, MAX_NOTES - len(out))])
    return out


RESULT_T = [
    "{win}以 {d} 分之差擊敗{lose}",
    "{win}贏了{lose} {d} 分",
    "{lose}以 {d} 分之差輸給{win}",
]


def result_note(lg: LiveGame) -> Optional[Note]:
    g = lg.game
    if (g.status != "final" or g.score_suspect or g.home_score is None or g.away_score is None
            or g.margin is None or g.margin == 0):
        return None
    d = abs(g.margin)
    home_won = g.margin > 0
    win, lose = (team_name(g.home), team_name(g.away)) if home_won else (team_name(g.away), team_name(g.home))
    s = _pick(RESULT_T, lg, F_RESULT).format(win=win, lose=lose, d=d)
    if lg.pred.eligible:
        s += f"；賽前模型預估{margin_text(lg.pred.pred_margin, g.home, g.away)}"
        v = verdict(lg)
        if v is not None:
            s += "，勝負方向猜中" if v else "，勝負方向猜錯"
    return Note(f"{g.away_score}{WJ}–{WJ}{g.home_score}", s + "。", "result")


# every template list by family key; tests use it to check that games read differently
TEMPLATES: Dict[str, List[str]] = {
    "prob_fav": PROB_FAV, "prob_coin": PROB_COIN, "margin": MARGIN_T, "elo": ELO_T, "form": FORM_T,
    "b2b": B2B_T, "season": SEASON_T, "h2h": H2H_T, "result": RESULT_T,
}
