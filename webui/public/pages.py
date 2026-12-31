"""View -> list of Page. Pure: no DB, no clock (the clock arrives inside View.now_utc)."""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Dict, List, Optional

from jobs.teams import TEAM_NAME_CH, require_abbr

from webui.public import blurb, day_words, seo, site, usmap
from webui.public.context import Context
from webui.public.elo import elo_series
from webui.public.model import BtRow, Game, LiveGame, View
from webui.public.render import (BAND_END, badge_html, breadcrumb, esc, fmt_day, fmt_pct, fmt_taipei_stamp, fmt_tipoff, game_row, margin_text, note_list,
                                 sparkline, split_pct, table, team_link, team_name)
from webui.public.stats import (always_home_hit, et_date, h2h, last_n, metrics, record, taipei,
                                team_record, verdict as _verdict)

STATUS_ZH = {"scheduled": "未開賽", "live": "進行中", "final": "已結束"}
SEG_ORDER = [("dev_period", "開發期回測", "特徵與正則化強度 ridge_alpha 在這段期間決定"),
             ("untouched", "未參與開發期間", "決定特徵與參數時沒有看過這段")]
MODEL_NAME_FOR_MODE = {"sc": "margin_sc", "elo": "margin_elo"}


def game_path(g: Game) -> str:
    return f"/game/{int(g.bdl_id)}-{require_abbr(g.away).lower()}-{require_abbr(g.home).lower()}/"


def team_path(abbr: str) -> str:
    return f"/team/{require_abbr(abbr).lower()}/"


def _day(g: Game) -> dt.date:
    return taipei(g.tipoff_utc).date() if g.tipoff_utc else g.game_date_et


def _score_cell(g: Game) -> str:
    if g.score_suspect or g.home_score is None or g.away_score is None:
        return "比分待確認"
    return f"{g.away_score} – {g.home_score}"


# ---------------------------------------------------------------- home
NO_PRED_NOTE = "賽季初期資料累積中，暫不提供預測"
HOME_FACTS = 2


def _clock(g: Game) -> Optional[str]:
    return fmt_tipoff(g.tipoff_utc).split("）")[-1] if g.tipoff_utc else None


def _game_row(g: Game, lg: Optional[LiveGame], linked: bool, mode: str, ctx: Optional[Context]) -> str:
    time_txt = _clock(g)
    state = STATUS_ZH.get(g.status, "")
    score = _score_cell(g) if g.status in ("live", "final") else None
    link = game_path(g) if linked else None
    facts = ctx.facts(g)[:HOME_FACTS] if ctx else []
    if lg is not None and mode != "none" and lg.pred.eligible:
        return game_row(g.home, g.away, p_home=lg.pred.p_home_win, pred_margin=lg.pred.pred_margin,
                        time_txt=time_txt, link=link, score=score, verdict=_verdict(lg), state=state,
                        facts=facts)
    note = NO_PRED_NOTE if (lg is not None and mode != "none") else ""
    return game_row(g.home, g.away, time_txt=time_txt, link=link, score=score, state=state, note=note,
                    facts=facts)


def _unstarted(g: Game, now: dt.datetime) -> bool:
    return g.status == "scheduled" and g.tipoff_utc is not None and g.tipoff_utc > now


def _focus_day(games: List[Game], v: View) -> Optional[dt.date]:
    """The Taipei day the headline talks about: the first one with a game that has not started; otherwise
    Taipei today if it has games, else the earliest day. Games with no tip-off time have no day."""
    dated = [g for g in games if g.tipoff_utc]
    if not dated:
        return None
    up = sorted(_day(g) for g in dated if _unstarted(g, v.now_utc))
    if up:
        return up[0]
    today = taipei(v.now_utc).date()
    days = {_day(g) for g in dated}
    return today if today in days else min(days)


def _day_word(day: dt.date, v: View) -> str:
    today = taipei(v.now_utc).date()
    if day == today:
        return "今天"
    if day == today + dt.timedelta(days=1):
        return "明天"
    return fmt_day(day)


def _plain_headline(v: View, games: List[Game], day: Optional[dt.date]) -> str:
    """The headline when no game can be singled out. The count is the number of games in the group it names
    (same Taipei-day basis as the list)."""
    if day is None:
        tbd = sum(1 for g in games if g.tipoff_utc is None)
        return (f'<span class="n">{tbd}</span> 場比賽的開賽時間未定' if tbd
                else "今明兩個比賽日沒有已排定的比賽")
    n = sum(1 for g in games if g.tipoff_utc and _day(g) == day)
    return f'{day_words.tag(day, _day_word(day, v))} <span class="n">{n}</span> 場比賽'


def _record_of(v: View):
    if v.mode == "none":
        return None
    active = v.registry.model_name if v.registry else ""
    lo = v.today_et - dt.timedelta(days=site.RECORD_DAYS - 1)
    return record(v.window_games, v.window_live, active, lo, v.today_et)


def _record_card(r) -> str:
    """The record beside the feature tile: the same numbers and the same min-sample rule as the record
    section. Right and wrong are shown identically (same ink, size, weight); the bar is neutral."""
    if r is None or r.n_scored == 0:
        return ""
    bar = (f'<div class="track" role="img" aria-label="{r.right} 場猜中，{r.wrong} 場猜錯">'
           f'<i class="fav" style="width:{r.right / r.n_scored * 100:.1f}%"></i>'
           f'<i class="dog" style="width:{r.wrong / r.n_scored * 100:.1f}%"></i><s></s></div>')
    rate = (f'<p class="rate">猜中勝隊率 <span class="n">{esc(fmt_pct(r.right / r.n_scored))}</span></p>'
            if r.n_scored >= site.MIN_SAMPLE_FOR_RATE else "")
    return (f'<aside class="rec" aria-label="近 30 天賽前預測"><p class="lab">近 30 天賽前預測</p>'
            f'<div class="rec-n"><div><span class="big n">{r.right}</span><span class="zh">對</span></div>'
            f'<div><span class="big n">{r.wrong}</span><span class="zh">錯</span></div></div>'
            f'{bar}{rate}<p class="meta">共 <span class="n">{r.n_scored}</span> 場，每一場都公開記錄。</p></aside>')


def _record_section(v: View, r) -> str:
    if r is None:
        return ""
    if r.n_scored == 0:
        body = ("<p>近 30 天尚無完賽場次。</p>" if r.n_final == 0 else
                f"<p>近 30 天 {r.n_final} 場完賽。尚無可計的賽前預測。</p>")
    else:
        body = f"<p>近 30 天 {r.n_final} 場完賽，其中 {r.n_scored} 場有賽前預測。</p>"
        body += f'<div class="kv"><span>賽前預測</span><span class="n">對 {r.right} 場、錯 {r.wrong} 場</span></div>'
        if r.n_scored >= site.MIN_SAMPLE_FOR_RATE:
            body += (f'<div class="kv"><span>猜中勝隊</span>'
                     f'<span class="n">{esc(fmt_pct(r.right / r.n_scored))}</span></div>')
        else:
            body += (f'<div class="kv"><span>猜中勝隊</span>'
                     f'<span class="muted">累積滿 {site.MIN_SAMPLE_FOR_RATE} 場後顯示命中率</span></div>')
        body += ('<p class="meta">戰績以比賽當天賽前公布的預測計算。</p>')
    return f'<section data-section="record"><h2>近 30 天賽前預測戰績</h2>{body}</section>'


def _yesterday_row(g: Game, lg: Optional[LiveGame], linked: bool, mode: str) -> tuple:
    """(row html, state) for one yesterday game; state is "on" (猜中), "off" (猜錯) or "na" (not counted).
    The verdict follows _verdict (the record's rules); a game without one shows 不計 or 比分待確認 as text."""
    hn, an = team_name(g.home), team_name(g.away)
    verdict = _verdict(lg)
    ok_score = not g.score_suspect and g.home_score is not None and g.away_score is not None
    pair = (f'<span class="yp2">{badge_html(g.away)}<span class="yn">{esc(an)}</span><span class="sd">客場</span></span>'
            f'<span class="yp2">{badge_html(g.home)}<span class="yn">{esc(hn)}</span><span class="sd">主場</span></span>')
    if linked:
        label = f"{an} 對 {hn}：賽前預測與結果"
        pair = f'<a class="yl" href="{game_path(g)}" aria-label="{esc(label)}">{pair}</a>'
    else:
        pair = f'<div class="yl">{pair}</div>'
    if ok_score:
        hw = g.home_score > g.away_score
        win_cls = ' class="w"'  # kept out of the f-strings: CI runs Python 3.11
        score = (f'<span{"" if hw else win_cls}>{g.away_score}</span>'
                 f'<span{win_cls if hw else ""}>{g.home_score}</span>')
        win = f'{esc(hn if hw else an)}贏 <b class="n">{abs(g.home_score - g.away_score)}</b> 分'
    else:
        score, win = "<span>—</span>", "—"
    if lg is not None and mode != "none" and lg.pred.eligible:
        ph = lg.pred.p_home_win
        pick = hn if ph >= 0.5 else an
        guess = f'{esc(pick)} <b class="n">{round(max(ph, 1 - ph) * 100)}%</b>'
    else:
        guess = '<span class="vn">沒有預測</span>'
    if verdict is not None:
        res = f'<span class="vt {"vt-on" if verdict else "vt-off"}">{"猜中" if verdict else "猜錯"}</span>'
        state = "on" if verdict else "off"
    else:
        res = f'<span class="vn">{"不計" if ok_score else "比分待確認"}</span>'
        state = "na"
    row = (f'<tr><td class="ymt">{pair}</td><td class="ysc n">{score}</td>'
           f'<td class="ypr" data-l="我們猜">{guess}</td><td class="ywn" data-l="實際贏家">{win}</td>'
           f'<td class="yrs">{res}</td></tr>')
    return row, state


def _yesterday_section(v: View, live_by_id: Dict[int, LiveGame], page_ids: set, ctx: Context) -> str:
    """Yesterday's (ET game day, like the record) finals as a scoreboard table: pre-game pick, actual winner and a
    verdict wherever the record would count one. Misses render exactly like hits."""
    if v.mode == "none":
        return ""
    y = v.today_et - dt.timedelta(days=1)
    gs = sorted((g for g in v.window_games if g.game_date_et == y and g.status == "final"),
                key=lambda g: (g.tipoff_utc is None, g.tipoff_utc, g.bdl_id))
    if not gs:
        return ""
    built = [_yesterday_row(g, live_by_id.get(g.bdl_id), g.bdl_id in page_ids, v.mode) for g in gs]
    states = [st for _, st in built]
    right, wrong, skipped = states.count("on"), states.count("off"), states.count("na")
    word = {"on": "猜中", "off": "猜錯", "na": "不計"}
    squares = "".join(f'<i class="{st}"></i>' for st in states)
    legend = ('<span><i class="on"></i>猜中</span><span><i></i>猜錯</span>'
              + ('<span><i class="na"></i>不計</span>' if skipped else ""))
    skip_note = f"另有 {skipped} 場未列入計算。" if skipped else ""
    return (
        f'<section data-section="yesterday"><h2>昨天的對答案</h2>'
        f'<div class="ysum"><p class="ys-t">昨天 <span class="n">{len(gs)}</span> 場：'
        f'<span class="ys-k">猜中 <b class="n">{right}</b></span>、<span class="ys-k">猜錯 <b class="n">{wrong}</b></span></p>'
        f'<div class="ys-r"><div class="sqs" role="img" aria-label="依下表順序：{esc("、".join(word[x] for x in states))}">'
        f'{squares}</div><p class="lg">{legend}</p></div></div>'
        f'<p class="meta">「我們猜」是賽前勝率較高的一隊。{skip_note}</p>'
        '<table class="yt"><caption class="vh">昨天每場：對戰、比分、我們猜的隊伍與勝率、實際贏家與分差、猜中或猜錯</caption>'
        '<thead><tr><th scope="col">對戰</th><th scope="col" class="ysc">比分</th><th scope="col">我們猜</th>'
        '<th scope="col">實際贏家</th><th scope="col" class="yrs">結果</th></tr></thead>'
        f'<tbody>{"".join(r for r, _ in built)}</tbody></table></section>')


def _next_game(v: View, abbr: str) -> Optional[Game]:
    """The team's next game that has not started (this ET day onward, inside the view window)."""
    cands = [g for g in v.window_games
             if g.status == "scheduled" and abbr in (g.home, g.away) and g.game_date_et >= v.today_et
             and (g.tipoff_utc is None or g.tipoff_utc > v.now_utc)]
    return min(cands, key=lambda g: (g.tipoff_utc is None, g.tipoff_utc, g.bdl_id), default=None)


def _team_infos(v: View, live_by_id: Dict[int, LiveGame]) -> Dict[str, usmap.TeamInfo]:
    out = {}
    for a in TEAM_NAME_CH:
        w, l = team_record(v.all_final, a, v.current_season)
        g = _next_game(v, a)
        p = None
        if g is None:
            nxt = "今明兩天沒有已排定的比賽"
        else:
            home = g.home == a
            when = "尚未公布開賽時間" if g.tipoff_utc is None else f"{fmt_tipoff(g.tipoff_utc)}（台北）"
            nxt = f"{when}\n{'主場' if home else '客場'}對{team_name(g.away if home else g.home)}"
            lg = live_by_id.get(g.bdl_id)
            if lg is not None and v.mode != "none" and lg.pred.eligible:
                ph = split_pct(lg.pred.p_home_win)[0]
                p = ph if home else 100 - ph
        out[a] = usmap.TeamInfo(a, w, l, nxt, p)
    return out


def _daily_links(v: View, days: frozenset, has_playoffs: bool, has_hardest: bool = False) -> str:
    from webui.public import guess_page, overrated, record_page, schedule_page            # import this module: import here to avoid a cycle
    today = taipei(v.now_utc).date()
    links = []
    if guess_page.has_guess(v):
        links.append('<a href="/guess/">今天的猜球隊</a>')
    links.append('<a href="/run/">連勝闖關</a>')
    if days:
        if today in days:
            links.append(f'<a href="/daily/{today.isoformat()}/">{day_words.tag(today, "今天")}的每日紀錄</a>')
        links.append('<a href="/daily/">每日紀錄</a>')
    if schedule_page.has_schedule(v):
        links.append('<a href="/schedule/">NBA 賽程（台灣時間）</a>')
    if record_page.has_record(v):
        links.append('<a href="/record/">預測戰績</a>')
    links.append('<a href="/standings/">戰績排行</a>')
    links.append('<a href="/play-in/">附加賽對戰</a>')
    links.append('<a href="/streaks/">連勝連敗榜</a>')
    if overrated.has_overrated(v):
        links.append('<a href="/overrated/">誰的戰績被高估</a>')
    if has_hardest:
        links.append('<a href="/hardest/">剩餘賽程難度</a>')
    if has_playoffs:
        links.append('<a href="/playoffs/">季後賽對戰表與奪冠機率</a>')
    return '<p class="small">' + "　".join(links) + "</p>"


def home_page(v: View, page_ids: set, ctx: Optional[Context] = None, daily_days: frozenset = frozenset(),
              outlook=None, has_hardest: bool = False) -> seo.Page:
    from webui.public import home_more, home_watch             # imports this module: import it here to avoid a cycle
    days = {v.today_et, v.today_et + dt.timedelta(days=1)}
    live_by_id = {lg.game.bdl_id: lg for lg in v.window_live}
    games = [g for g in v.window_games if g.game_date_et in days]
    if ctx is None:
        ctx = Context(v.all_final, games + [g for g in v.window_games if g.status == "final"])
    focus = _focus_day(games, v)
    watch = home_watch.pick(v, games, live_by_id, focus, outlook)
    groups: Dict[object, List[Game]] = defaultdict(list)
    for g in games:
        groups[_day(g) if g.tipoff_utc else None].append(g)
    sections = []
    for key in sorted(k for k in groups if k is not None) + ([None] if None in groups else []):
        items = sorted(groups[key], key=lambda g: (g.tipoff_utc is None, g.tipoff_utc, g.bdl_id))
        rows = "".join(_game_row(g, live_by_id.get(g.bdl_id), g.bdl_id in page_ids, v.mode, ctx)
                       for g in items)
        head = "時間未定" if key is None else fmt_day(key)
        sections.append(f'<h3 class="day">{esc(head)}</h3><div class="games">{rows}</div>')
    if not sections:
        sections = ['<p class="muted">今明兩個比賽日沒有已排定的比賽。</p>']
    t = taipei(v.now_utc)
    date_line = day_words.today_tag(f'{t.month} 月 {t.day} 日星期{site.WEEKDAYS_ZH[t.weekday()]}') + '，台北時間'
    lede = ("以每場比賽結果與賽程累積的球隊評分推算勝率。每場預測都在開賽前公布，賽後照實對答案。"
            if v.mode != "none" else "目前只提供賽程與比分。")
    r = _record_of(v)
    card = _record_card(r)
    if watch is not None:
        g = watch.lg.game
        default_team = g.home if split_pct(watch.lg.pred.p_home_win)[0] > 50 else g.away
        hero = home_watch.block(watch, outlook, g.bdl_id in page_ids)
    else:
        default_team = sorted(TEAM_NAME_CH)[0]
        hero = f'<h1>{_plain_headline(v, games, focus)}</h1><p class="lede">{lede}</p>'
    strip = f'<div class="strip">{card}</div>' if card else ""
    band = (f'<section class="band"><div class="wrap"><p class="date">{date_line}</p>'
            f'{hero}{strip}</div></section>{BAND_END}')
    body = (
        band
        + home_more.block(v)
        + '<section><h2 class="vh">今明賽程與預測</h2>'
        '<p class="meta">時間皆為台北時間。</p>'
        + "".join(sections) + "</section>"
        + _yesterday_section(v, live_by_id, page_ids, ctx)
        + _record_section(v, r)
        + usmap.teams_section(_team_infos(v, live_by_id), default_team)
        + '<p class="small"><a href="/methodology/">預測方法與回測數字</a></p>'
        + _daily_links(v, daily_days, outlook is not None, has_hardest)
        + day_words.SCRIPT)
    score = f"近 30 天猜中 {r.right} 場、猜錯 {r.wrong} 場，每場都公開。" if r is not None and r.n_scored else ""
    return seo.Page("/", f"NBA 每日預測：每場比賽的勝率與預估分差｜{site.SITE_NAME}",
                    f"NBA 每場比賽的預估勝率與分差，開賽前公布，賽後對答案。{score}免費、不用註冊，每日更新。", body,
                    jsonld=seo.site_ld())


# ---------------------------------------------------------------- game pages
def _recent_table(finals: List[Game], abbr: str, page_ids: set) -> str:
    wide, narrow = [], []
    for g in last_n(finals, abbr, 10):
        opp = g.away if g.home == abbr else g.home
        where = "主" if g.home == abbr else "客"
        if g.score_suspect or g.margin is None:
            res = "待確認"
        else:
            res = "勝" if (g.margin > 0) == (g.home == abbr) else "敗"
        score = esc(_score_cell(g))
        if g.bdl_id in page_ids:
            score = f'<a href="{game_path(g)}">{score}</a>'
        day = esc(fmt_day(_day(g)))
        wide.append([day, where, esc(team_name(opp)), esc(res), score])
        narrow.append([day, f'{esc(team_name(opp))}<span class="muted">（{where}）</span>', f"{esc(res)} {score}"])
    if not wide:
        return '<p class="muted">尚無完賽紀錄。</p>'
    return (table(["日期（台北）", "主客", "對手", "勝敗", "比分（客 – 主）"], wide, wrap="tw")
            + table(["日期", "對手", "結果與比分（客 – 主）"], narrow, wrap="tn"))


def _event_status(g: Game) -> str:
    if g.status == "postponed":
        return "https://schema.org/EventPostponed"
    if g.status in ("canceled", "cancelled"):
        return "https://schema.org/EventCancelled"
    return "https://schema.org/EventScheduled"


def _json_ld(g: Game, desc: str) -> Optional[dict]:
    if g.tipoff_utc is None:
        return None
    return {"@context": "https://schema.org", "@type": "SportsEvent",
            "name": f"{team_name(g.away)} vs {team_name(g.home)}",
            "url": site.SITE_URL + game_path(g),
            "description": desc,
            "startDate": taipei(g.tipoff_utc).isoformat(),
            "eventStatus": _event_status(g),
            "homeTeam": {"@type": "SportsTeam", "name": team_name(g.home), "url": site.SITE_URL + team_path(g.home)},
            "awayTeam": {"@type": "SportsTeam", "name": team_name(g.away), "url": site.SITE_URL + team_path(g.away)}}


def _note_desc(notes, limit: int = 80) -> str:
    """First note without a percent sign as the meta description (descriptions carry no percentages): whole
    when <= limit, else cut after the last comma or semicolon that fits (closed with 。); "" if none."""
    t = next((n.text for n in notes if "%" not in n.text), "")
    if not t:
        return ""
    if len(t) <= limit:
        return t
    cut = max(t.rfind(c, 0, limit) for c in "，；、")
    return t[:cut] + "。" if cut >= 10 else t[:limit - 1] + "…"


def game_page(lg: LiveGame, v: View, page_ids: set, ctx: Optional[Context] = None,
              daily_days: frozenset = frozenset()) -> seo.Page:
    g, p = lg.game, lg.pred
    a, h = team_name(g.away), team_name(g.home)
    if ctx is None:
        ctx = Context(v.all_final, [g])
    when = "尚未公布開賽時間" if g.tipoff_utc is None else f"{fmt_tipoff(g.tipoff_utc)}（台北）"
    day = _day(g)
    crumbs = [("首頁", "/")]
    if day in daily_days and g.tipoff_utc is not None:
        crumbs.append((f"{day.month}/{day.day}", f"/daily/{day.isoformat()}/"))
    crumbs.append(("比賽", None))
    parts = [breadcrumb(*crumbs), f"<h1>{esc(a)} vs {esc(h)}</h1>",
             f'<p class="meta">{esc(when)}，{esc(STATUS_ZH.get(g.status, ""))}</p>']
    score = _score_cell(g) if g.status in ("live", "final") else None
    other = [x for x in h2h(v.all_final, g.season, g.home, g.away) if x.bdl_id != g.bdl_id]
    pre = blurb.pregame_notes(lg, ctx, other)
    res = blurb.result_note(lg)
    left = ["<h2>賽前預測</h2>"]
    if p.eligible:
        left.append(game_row(g.home, g.away, p_home=p.p_home_win, pred_margin=p.pred_margin, score=score,
                             verdict=_verdict(lg), state=STATUS_ZH.get(g.status, ""), big=True))
        if score is not None and not (res or pre):  # the notes already state the pre-game margin
            left.append(f'<p class="meta">賽前預估：{esc(margin_text(p.pred_margin, g.home, g.away))}。</p>')
        if g.status == "final" and g.score_suspect:
            left.append('<p class="muted">比分待確認，暫不判斷對錯。</p>')
    else:
        left.append(game_row(g.home, g.away, score=score, note=NO_PRED_NOTE, big=True))
    right = ""
    if res:
        right += "<h2>賽後結果</h2>" + note_list([(res.figure, res.text)], "res")
    if pre:
        right += "<h2>賽前短評</h2>" + note_list([(n.figure, n.text) for n in pre])
    if right:
        parts.append(f'<div class="cols"><section>{"".join(left)}</section><section>{right}</section></div>')
    else:
        parts.extend(left)
    parts.append('<p class="meta">預測於開賽前公布，方法說明見<a href="/methodology/">預測方法</a>。</p>')
    covered = {n.family for n in pre}
    facts = [t for fam, t in ctx.facts_by_family(g) if fam not in covered]
    if facts:
        items = "".join(f"<li>{esc(f)}</li>" for f in facts)
        parts.append(f'<h2>賽前背景</h2><ul class="facts">{items}</ul>'
                     '<p class="meta">開賽前的兩隊近況數據。</p>')
    parts.append("<h2>本季交手</h2>")
    if other:
        rows = [[esc(fmt_day(_day(x))), esc(team_name(x.away)), esc(_score_cell(x)), esc(team_name(x.home))]
                for x in other]
        parts.append(table(["日期（台北）", "客隊", "比分（客 – 主）", "主隊"], rows))
    else:
        parts.append('<p class="muted">本季尚無其他完賽的交手紀錄。</p>')
    parts.append("<h2>兩隊近 10 場</h2>")
    for ab in (g.away, g.home):
        parts.append(f"<h3>{team_link(ab)}</h3>" + _recent_table(v.all_final, ab, page_ids))
    note = _note_desc(([res] if res else []) + pre) or "賽前預測、比賽結果與兩隊近期戰績。"
    desc = f"{fmt_day(day) if res or g.tipoff_utc is None else fmt_tipoff(g.tipoff_utc)} {a} 對 {h}。{note}"
    topic = "比分與賽前預測" if res else "勝率預測"
    # the date keeps titles apart when the same two teams meet again
    return seo.Page(game_path(g), f"{a} vs {h} {day.month}/{day.day} {topic}｜{site.SITE_NAME}", desc, "".join(parts),
                    lastmod=g.game_date_et, jsonld=_json_ld(g, desc), crumbs=crumbs)


# ---------------------------------------------------------------- team pages
def _last_result(finals: List[Game], abbr: str) -> str:
    """最近一場 12/21 以 118 比 115 擊敗活塞。 "" when the latest final has no confirmed score."""
    g = next(iter(last_n(finals, abbr, 1)), None)
    if g is None or g.score_suspect or not g.margin or g.home_score is None or g.away_score is None:
        return ""
    at_home, day = g.home == abbr, _day(g)
    own, opp = (g.home_score, g.away_score) if at_home else (g.away_score, g.home_score)
    return (f"最近一場 {day.month}/{day.day} 以 {own} 比 {opp} {'擊敗' if own > opp else '不敵'}"
            f"{team_name(g.away if at_home else g.home)}。")


def team_page(abbr: str, v: View, series, page_ids: set, outlook=None) -> seo.Page:
    from webui.public import team_outlook           # imports this module: import it here to avoid a cycle
    name = team_name(abbr)
    w, l = team_record(v.all_final, abbr, v.current_season)
    from webui.public import streaks, streaks_page          # same reason
    runs = streaks.season_streaks(v.all_final, v.current_season)[require_abbr(abbr)]
    now = f"，目前 {streaks_page.word(runs[-1].n, runs[-1].won)}" if runs and runs[-1].n > 1 else ""
    crumbs = [("首頁", "/"), ("球隊", "/#teams")]
    parts = [breadcrumb(*crumbs),
             team_outlook.block(abbr, v, outlook, page_ids) if outlook is not None
             else f"<h1>{esc(name)} <span class=\"ab\">{esc(abbr)}</span></h1>",
             f"<h2>本季例行賽戰績</h2><p class=\"fact n\">{w} 勝 {l} 敗{now}</p>",
             '<p class="meta">例行賽戰績。<a href="/streaks/">30 隊連勝連敗榜</a></p>']
    pts = [pt for pt in series.get(abbr, []) if pt[3] == v.current_season]
    if len(pts) >= 2:
        parts.append("<h2>Elo 走勢</h2>")
        parts.append(sparkline([pt[2] for pt in pts], f"{name} 本季 Elo 走勢"))
        parts.append(f'<p class="meta">目前 Elo 評分 {pts[-1][2]:.0f}，數值越高代表近期實力越強。</p>')
    from webui.public import schedule_page          # same reason
    if schedule_page.has_schedule(v):
        parts.append(f'<h2>賽程</h2><p><a href="{schedule_page.team_schedule_path(abbr)}">{esc(name)}完整賽程表（台灣時間）</a></p>')
    parts.append("<h2>近期比分</h2>" + _recent_table(v.all_final, abbr, page_ids))
    return seo.Page(team_path(abbr), (f"{name}戰績與比分：{w} 勝 {l} 敗，進得了季後賽嗎？" if outlook is not None
                                          else f"{name} {v.current_season} 戰績與比分：{w} 勝 {l} 敗") + f"｜{site.SITE_NAME}",
                    (team_outlook.summary(abbr, outlook) if outlook is not None else "")
                    + f"{name} {v.current_season} 例行賽戰績 {w} 勝 {l} 敗{now}。{_last_result(v.all_final, abbr)}"
                    + ("近 10 場比分與 Elo 走勢。" if outlook is None else ""), "".join(parts), crumbs=crumbs)


# ---------------------------------------------------------------- methodology
def _bt_section(v: View, name: str) -> str:
    out = []
    for seg, title, note in SEG_ORDER:
        rows = [r for r in v.bt_rows if r.model_name == name and r.segment == seg]
        out.append(f"<h3>{esc(title)}</h3>")
        if not rows:
            out.append('<p class="muted">這個區間目前沒有回測資料。</p>')
            continue
        ids = {r.bdl_id for r in rows}
        lo, hi = min(r.game_date_et for r in rows), max(r.game_date_et for r in rows)
        out.append(f'<p class="meta">比賽日（美東）{lo.isoformat()} ～ {hi.isoformat()}；{esc(note)}。</p>')
        m = metrics(rows)
        trs = [["模型", str(m.n), fmt_pct(m.hit), f"{m.brier:.4f}", f"{m.mae:.2f}"]]
        if v.mode == "sc":
            elo_rows = [r for r in v.bt_rows if r.model_name == "margin_elo" and r.segment == seg
                        and r.bdl_id in ids]
            if elo_rows:
                e = metrics(elo_rows)
                trs.append(["只用 Elo", str(e.n), fmt_pct(e.hit), f"{e.brier:.4f}", f"{e.mae:.2f}"])
            else:
                trs.append(["只用 Elo", "本次回測未提供", "—", "—", "—"])
        trs.append(["永遠猜主隊", str(m.n), fmt_pct(always_home_hit(rows)), "—", "—"])
        out.append(table(["項目", "場數", "猜中勝隊率", "Brier（越低越好）", "分差誤差 MAE（分）"],
                         [[esc(c) for c in r] for r in trs], num_cols=(1, 2, 3, 4)))
        cov = next((c for c in v.bt_coverage if c.segment == seg and c.model_name == name), None)
        if cov:
            out.append(f'<p class="meta">涵蓋 {cov.n_predicted} / {cov.n_final} 場完賽比賽。</p>')
    return "".join(out)


def _gap_section(v: View, name: str) -> str:
    unt = [r.game_date_et for r in v.bt_rows if r.model_name == name and r.segment == "untouched"]
    first = taipei(v.first_live_at).date() if v.first_live_at else None
    if unt and first:
        return (f"<p>回測涵蓋至 {max(unt).isoformat()}；即時預測自 {first.isoformat()} 起公開記錄。</p>")
    if unt:
        return (f"<p>回測涵蓋至 {max(unt).isoformat()}；目前尚無即時預測紀錄。</p>")
    return "<p>目前沒有可引用的績效數字。</p>"


def methodology_page(v: View) -> seo.Page:
    parts = ["<h1>預測方法與回測數字</h1>"]
    name = MODEL_NAME_FOR_MODE.get(v.mode)
    if v.mode == "none":
        parts.append("<h2>目前的模型</h2><p>模型目前未啟用，本站暫時只提供賽程與比分。</p>")
    else:
        parts.append("<h2>目前的模型</h2>")
        if v.mode == "sc":
            parts.append("<p>模型以比賽結果與賽程推算主客場分差，再換算成勝率。使用 6 項指標：兩隊 Elo 評分差、"
                         "休息天數差、是否連續兩天出賽、近四天出賽三場，以及兩隊已出賽場數。</p>")
        else:
            parts.append("<p>目前使用的是只依 Elo 差的簡化模型（原定模型未通過驗證）。"
                         "它只看兩隊的 Elo 差，推算主客場分差與勝率。</p>")
        parts.append("<p>所有數字皆由 balldontlie 提供的比賽資料計算。</p>")
        if v.registry:
            r = v.registry
            dl = [("模型", r.model_name), ("版本", r.model_version)]
            if r.feature_set:
                dl.append(("特徵集", r.feature_set))
            if r.activated_at:
                dl.append(("啟用時間（台北）", fmt_taipei_stamp(r.activated_at)))
            parts.append('<dl class="small">' + "".join(f"<dt>{esc(k)}</dt><dd>{esc(x)}</dd>" for k, x in dl)
                         + "</dl>")
        parts.append("<h2>回測</h2><p>回測是用歷史資料逐場往前推、只用當時已知資訊重現預測。下面兩張表分開看："
                     "開發期是調整特徵與參數的地方，數字會偏樂觀；未參與開發期間才是比較公平的參考。</p>")
        parts.append(_bt_section(v, name))
        parts.append("<h2>回測與即時預測之間的空窗</h2>" + _gap_section(v, name))
        parts.append("<h2>即時預測紀錄</h2><p>目前的預測以紙上紀錄（paper）方式公開累積；"
                     "開賽前公布後不會修改，對錯依終場比分判定。</p>")
        from webui.public import record_page
        if record_page.has_record(v):
            parts.append('<p>本季累積的對錯場數、各月成績與勝率分組的實際猜中率，見<a href="/record/">預測戰績</a>。</p>')
    return seo.Page("/methodology/", f"預測方法與回測數字｜{site.SITE_NAME}",
                    "說明預測模型的做法，並分開列出開發期與未參與開發期間的回測數字與基準。",
                    "".join(parts))


# ---------------------------------------------------------------- static pages
def static_pages(has_record: bool = False) -> List[seo.Page]:
    n = site.SITE_NAME
    about = (f"<h1>關於{esc(n)}</h1>"
             "<h2>網站在做什麼</h2>"
             f"<p>{esc(n)}是給 NBA 球迷看的數據預測網站。每天針對賽程上的比賽，推算主隊與客隊的預估分差和各自的勝率，"
             "並把預測與賽後的實際結果放在同一個地方，讓大家自己對照。預測只是用數據做出的估計，實際賽果常常和預測不同，這也是我們把結果一併公開的原因。</p>"
             "<h2>資料來源</h2>"
             "<p>賽程與比賽結果來自公開的 balldontlie 資料服務。本站每天更新資料後重新計算，"
             "頁面上的比分、日期與球隊資訊都以該資料為準。</p>"
             "<h2>預測怎麼產生</h2>"
             "<p>簡單說，是先用每場比賽的結果和賽程，替每支球隊累積一個 Elo 評分，贏球評分上升、輸球下降。"
             "再依兩隊的評分推算出主隊與客隊的預估分差，最後換算成勝率。目前的模型用到哪些指標，以及回測數字，寫在"
             '<a href="/methodology/">預測方法</a>頁。</p>'
             "<h2>紀錄原則</h2>"
             "<p>每一場預測都會在開賽前公布，公布之後不會修改。猜錯的場次也照樣公開，不會事後刪除或換成別的版本，"
             "所以看到的紀錄就是當時實際發出的預測。"
             + ('累積的成績見<a href="/record/">預測戰績</a>。' if has_record else "") + "</p>"
             "<h2>更正政策</h2>"
             "<p>如果發現資料有錯，例如比分、日期或球隊對應不正確，我們會修正，並在該頁註明修正日期，"
             "方便大家知道哪裡改過。</p>"
             "<h2>聲明</h2>"
             f"<p>{esc(site.FOOTER_DISCLAIMER)}</p>"
             "<p>這裡的內容是資料預測，只供參考，並非金錢建議。</p>")
    if site.ADS_LIVE and not site.GA_MEASUREMENT_ID:
        raise ValueError("ADS_LIVE needs the Google Analytics privacy text; there is no ads-only version")
    ads_intro, ads_section = "不放廣告", ""
    if site.ADS_LIVE:
        ads_intro = "並顯示 Google AdSense 廣告"
        ads_section = (
            "<h2>廣告</h2><p>本站使用 Google AdSense 顯示廣告。Google 與其他第三方廠商會使用 cookie，"
            "依你先前造訪本站或其他網站的紀錄放送廣告。</p>"
            '<p>可到 Google 的<a href="https://myadcenter.google.com/">我的廣告中心</a>關閉個人化廣告，'
            '或到<a href="https://www.aboutads.info/choices/">aboutads.info</a>停用部分第三方廠商的個人化廣告 cookie。</p>')
    if site.GA_MEASUREMENT_ID:
        privacy = (f"<h1>隱私權說明</h1><p>更新日期：{esc(site.PRIVACY_UPDATED)}。</p>"
                   f"<p>{esc(n)}使用 Google Analytics 4 統計網站流量，{ads_intro}；網站本身不要求註冊。</p>"
                   "<h2>蒐集的項目</h2><p>瀏覽的頁面、造訪時間、裝置與瀏覽器類型、大致地區、用來區分不同訪客的識別碼，以及小遊戲玩哪種模式、有沒有開始、玩完、複製成績，和猜了幾次或連勝幾場；"
                   "不蒐集姓名、電子郵件等能直接辨識個人的資料。</p>"
                   "<h2>cookie</h2><p>Google Analytics 會在瀏覽器設定 cookie（_ga 與 _ga_ 開頭的 cookie），"
                   "用來辨識回訪的瀏覽器。</p>"
                   "<h2>小遊戲</h2><p>猜球隊的作答和連續紀錄、連勝闖關的成績和收藏，還有你關掉過的提示，都存在你自己的瀏覽器（localStorage），不會傳給本站；猜了哪一隊、選了哪些球員也不會送出。清除瀏覽資料就會刪除。</p>"
                   + ads_section +
                   "<h2>第三方</h2><p>資料由 Google 處理，處理方式依 Google 的隱私權政策。</p>"
                   "<h2>停用方式</h2><p>可在瀏覽器關閉或清除 cookie，安裝 Google 提供的 Analytics 停用外掛程式，或在本站任何網址後面加上 ?stats=off，這個瀏覽器之後就不計入統計。這個設定存在瀏覽器裡，清除瀏覽資料後要再設定一次。</p>"
                   "<h2>保留期限</h2><p>流量資料依 Google Analytics 後台設定的保留期限自動刪除。</p>"
                   '<h2>聯絡</h2><p>有問題請見<a href="/contact/">聯絡頁</a>。</p>')
        privacy_desc = f"{n}的隱私權說明：使用 Google Analytics 4 統計流量{'與 Google AdSense 廣告' if site.ADS_LIVE else ''}，說明 cookie、第三方與停用方式。"
    else:
        privacy = (f"<h1>隱私權說明</h1><p>更新日期：{esc(site.PRIVACY_UPDATED)}。</p>"
                   f"<p>{esc(n)}目前不使用追蹤碼，也不放廣告；網站本身不要求註冊，也不主動蒐集個人資料。"
                   "代管服務可能在伺服器端留下一般的連線紀錄。</p>"
                   "<p>日後若加入網站流量分析或廣告，會先更新本頁，說明蒐集的內容、cookie、第三方與停用方式。</p>"
                   '<p>有問題請見<a href="/contact/">聯絡頁</a>。</p>')
        privacy_desc = f"{n}的隱私權說明：目前不使用追蹤碼與廣告。"
    mail = esc(site.CONTACT_EMAIL)
    contact = (f'<h1>聯絡</h1><p>有問題或建議，請寄信到<a href="mailto:{mail}">{mail}</a>。</p>'
               "<p>回報資料錯誤時，請附上頁面網址，並說明哪裡不對，方便我們查證。</p>")
    nf = ('<h1>找不到這個頁面</h1><p>網址可能已變更。請回到<a href="/">首頁</a>，'
          '或前往<a href="/methodology/">預測方法</a>。</p>')
    return [
        seo.Page("/about/", f"關於｜{n}", f"{n}的站點介紹：資料來源、預測如何產生、紀錄與更正原則。", about),
        seo.Page("/privacy/", f"隱私權說明｜{n}", privacy_desc, privacy),
        seo.Page("/contact/", f"聯絡｜{n}", f"聯絡{n}的方式。", contact),
        seo.Page("/404.html", f"找不到頁面｜{n}", "找不到這個頁面。", nf, indexable=False),
    ]


# ---------------------------------------------------------------- assemble
def build_pages(v: View) -> List[seo.Page]:
    page_rows = [lg for lg in v.page_live if lg.game.season == v.current_season]
    seen, uniq = set(), []
    for lg in page_rows:
        if lg.game.bdl_id not in seen:
            seen.add(lg.game.bdl_id)
            uniq.append(lg)
    page_ids = seen
    _pre, series = elo_series(v.all_final)
    days = {v.today_et, v.today_et + dt.timedelta(days=1)}
    targets = ([g for g in v.window_games if g.game_date_et in days or g.status == "final"]
               + [lg.game for lg in uniq])
    ctx = Context(v.all_final, targets)
    from webui.public import daily, playoffs_page, record_page          # these import this module: import here to avoid a cycle
    from webui.public.outlook import compute_outlook      # same reason
    outlook = compute_outlook(v)        # the slow part of a build: run once, shared by the pages that need it
    dd = frozenset(daily.daily_days(v))
    from webui.public import hardest                 # same reason as daily
    rest = hardest.current(v)
    pages: List[seo.Page] = [home_page(v, page_ids, ctx, dd, outlook, hardest.has_hardest(rest)), methodology_page(v)] + static_pages(record_page.has_record(v))
    pages += [team_page(a, v, series, page_ids, outlook) for a in sorted(TEAM_NAME_CH)]
    pages += [game_page(lg, v, page_ids, ctx, dd) for lg in uniq]
    pages += daily.daily_pages(v, page_ids, ctx)
    from webui.public import guess_page, overrated, play_in_page, run_page, schedule_page, standings, streaks_page      # same reason as daily
    pages.append(standings.standings_page(v))
    pages.append(play_in_page.play_in_page(v, over=outlook is None))
    pages += schedule_page.schedule_pages(v, page_ids, rest)
    pages.append(streaks_page.streaks_page(v))
    pages.append(run_page.run_page())
    pages += [p for p in [guess_page.guess_page(v), overrated.overrated_page(v), hardest.hardest_page(v, rest)] if p is not None]
    if outlook is not None:
        pages.append(playoffs_page.playoffs_page(v, outlook, playoffs_page.schedule_date(v)))
    rp = record_page.record_page(v)
    if rp is not None:
        pages.append(rp)
    from webui.public import en_pages                # same reason as daily
    pages += en_pages.en_pages(v, outlook, rest)
    en_pages.pair_up(pages)
    paths = [p.path for p in pages]
    if len(paths) != len(set(paths)):
        raise ValueError("duplicate page paths")
    for p in pages:                      # the footer shows the real data time and the build year (Taipei) everywhere
        p.updated_at, p.now_utc = v.updated_at, v.now_utc
        if p.indexable and p.has_canonical and p.lastmod is None:
            if p.path in ("/about/", "/privacy/", "/contact/"):
                p.lastmod = dt.date.fromisoformat(site.PRIVACY_UPDATED) if p.path == "/privacy/" else site.STATIC_PAGES_UPDATED
            elif v.updated_at is not None:
                p.lastmod = taipei(v.updated_at).date()
            else:
                p.lastmod = v.today_et
    return pages
