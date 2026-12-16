"""View -> list of Page. Pure: no DB, no clock (the clock arrives inside View.now_utc)."""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Dict, List, Optional

from jobs.teams import TEAM_NAME_CH, require_abbr

from webui.public import seo, site
from webui.public.elo import elo_series
from webui.public.model import BtRow, Game, LiveGame, View
from webui.public.render import (esc, fmt_day, fmt_pct, fmt_taipei_stamp, fmt_tipoff, margin_text,
                                 prob_block, sparkline, table, team_label, team_link, team_name,
                                 warning_block)
from webui.public.stats import (always_home_hit, et_date, h2h, last_n, metrics, record, taipei,
                                team_record)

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
def _game_card(g: Game, pred: Optional[LiveGame], linked: bool, mode: str) -> str:
    title = f"{esc(team_name(g.away))} @ {esc(team_name(g.home))}"
    if linked:
        title = f'<a href="{game_path(g)}">{title}</a>'
    state = STATUS_ZH.get(g.status, "")
    time_txt = fmt_tipoff(g.tipoff_utc).split("）")[-1] if g.tipoff_utc else "時間未定"
    parts = [f'<article class="card"><h3>{title}</h3>',
             f'<div class="meta">{esc(time_txt)}（台北）<span class="tag">{esc(state)}</span></div>']
    if g.status in ("live", "final"):
        parts.append(f'<div class="score">{esc(_score_cell(g))}</div>')
    if pred is not None and mode != "none":
        if pred.pred.eligible:
            parts.append(prob_block(g.home, g.away, pred.pred.p_home_win, pred.pred.pred_margin))
        else:
            parts.append('<p class="meta">賽季初樣本不足，不提供預測</p>')
    parts.append("</article>")
    return "".join(parts)


def _record_section(v: View) -> str:
    if v.mode == "none":
        return ""
    active = v.registry.model_name if v.registry else ""
    lo = v.today_et - dt.timedelta(days=site.RECORD_DAYS - 1)
    r = record(v.window_games, v.window_live, active, lo, v.today_et)
    if r.n_scored == 0:
        body = ("<p>近 30 天尚無完賽場次。</p>" if r.n_final == 0 else
                f"<p>近 30 天 {r.n_final} 場完賽。尚無可計的賽前預測。</p>")
    else:
        body = (f"<p>近 30 天 {r.n_final} 場完賽，其中 {r.n_scored} 場有賽前預測。</p>"
                f'<p class="stat"><b>對 {r.right} 場、錯 {r.wrong} 場</b>')
        if r.n_scored >= site.MIN_SAMPLE_FOR_RATE:
            body += f"<span>猜中勝隊 {esc(fmt_pct(r.right / r.n_scored))}</span></p>"
        else:
            body += f'<span class="muted">樣本少（未滿 {site.MIN_SAMPLE_FOR_RATE} 場），不顯示比率</span></p>'
        body += ('<p class="meta">只計比賽當天（美東）賽前寫下、且樣本足夠的預測，前一天先寫的預測只展示、不計入戰績；窗口以美東比賽日劃分，'
                 '不含 NBA Cup 決賽與比分待確認的場次。</p>')
    return f'<section data-section="record"><h2>近 30 天賽前預測戰績</h2>{body}</section>'


def home_page(v: View, page_ids: set) -> seo.Page:
    days = {v.today_et, v.today_et + dt.timedelta(days=1)}
    live_by_id = {lg.game.bdl_id: lg for lg in v.window_live}
    games = [g for g in v.window_games if g.game_date_et in days]
    groups: Dict[object, List[Game]] = defaultdict(list)
    for g in games:
        groups[_day(g) if g.tipoff_utc else None].append(g)
    sections = []
    for key in sorted(k for k in groups if k is not None) + ([None] if None in groups else []):
        items = sorted(groups[key], key=lambda g: (g.tipoff_utc is None, g.tipoff_utc, g.bdl_id))
        cards = "".join(_game_card(g, live_by_id.get(g.bdl_id), g.bdl_id in page_ids, v.mode) for g in items)
        head = "時間未定" if key is None else fmt_day(key)
        sections.append(f"<h3>{esc(head)}</h3><div class=\"cards\">{cards}</div>")
    if not sections:
        sections = ['<p class="muted">今明兩個比賽日沒有已排定的比賽。</p>']
    updated = (f'<p class="meta">資料更新時間：{esc(fmt_taipei_stamp(v.updated_at))}（台北）</p>'
               if v.updated_at else "")
    teams = "".join(f"<li>{team_link(a)}</li>" for a in sorted(TEAM_NAME_CH, key=lambda a: TEAM_NAME_CH[a]))
    body = (
        "<h1>今日 NBA 勝率預測</h1>"
        "<p>以比分資料推估的 NBA 主客場勝率與預估分差，日期與時間以台北時間顯示、以美東比賽日劃分。</p>"
        + warning_block() + _record_section(v) +
        "<section><h2>今明賽程與預測</h2>" + "".join(sections) + "</section>"
        + updated +
        '<p class="small"><a href="/methodology/">預測方法與回測數字</a></p>'
        f'<section><h2>球隊</h2><ul class="teams">{teams}</ul></section>')
    return seo.Page("/", f"今日 NBA 勝率預測｜{site.SITE_NAME}",
                    "每日 NBA 比賽的主客場勝率與預估分差，附近 30 天賽前預測的對錯場數與方法說明。", body)


# ---------------------------------------------------------------- game pages
def _recent_table(finals: List[Game], abbr: str, page_ids: set) -> str:
    rows = []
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
        rows.append([esc(fmt_day(_day(g))), where, esc(team_name(opp)), esc(res), score])
    if not rows:
        return '<p class="muted">尚無完賽紀錄。</p>'
    return table(["日期（台北）", "主客", "對手", "勝敗", "比分（客 – 主）"], rows)


def _json_ld(g: Game) -> Optional[dict]:
    if g.tipoff_utc is None:
        return None
    return {"@context": "https://schema.org", "@type": "SportsEvent",
            "name": f"{team_name(g.away)} vs {team_name(g.home)}",
            "startDate": taipei(g.tipoff_utc).isoformat(),
            "eventStatus": "https://schema.org/EventScheduled",
            "homeTeam": {"@type": "SportsTeam", "name": team_name(g.home)},
            "awayTeam": {"@type": "SportsTeam", "name": team_name(g.away)}}


def game_page(lg: LiveGame, v: View, page_ids: set) -> seo.Page:
    g, p = lg.game, lg.pred
    a, h = team_name(g.away), team_name(g.home)
    parts = [f"<h1>{esc(a)} vs {esc(h)}</h1>",
             f'<p class="meta">{esc(fmt_tipoff(g.tipoff_utc))}（台北）'
             f'<span class="tag">{esc(STATUS_ZH.get(g.status, ""))}</span></p>']
    if g.status_raw:
        parts.append(f'<p class="meta">狀態備註：{esc(g.status_raw)}</p>')
    if g.status in ("live", "final"):
        parts.append(f'<p class="score">{esc(a)} {esc(_score_cell(g))} {esc(h)}</p>')
    parts.append("<h2>賽前預測</h2>")
    if p.eligible:
        parts.append(prob_block(g.home, g.away, p.p_home_win, p.pred_margin))
        if g.status == "final" and not g.score_suspect and lg.correct_now is not None and lg.counted:
            parts.append('<p class="good">預測正確</p>' if lg.correct_now else '<p class="bad">預測錯誤</p>')
        elif g.status == "final" and g.score_suspect:
            parts.append('<p class="muted">比分待確認，暫不判斷對錯。</p>')
    else:
        parts.append('<p>賽季初樣本不足，不提供預測。</p>')
    parts.append(f'<p class="meta">{esc(site.NO_INJURY)}。預測寫下的時間早於開賽；'
                 f'模型：{esc(p.model_name)} {esc(p.model_version)}。</p>')
    parts.append(warning_block())
    other = [x for x in h2h(v.all_final, g.season, g.home, g.away) if x.bdl_id != g.bdl_id]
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
    desc = f"{a} 對 {h} 的賽前預測、比賽結果與兩隊近期戰績；{site.NO_INJURY}。"
    return seo.Page(game_path(g), f"{a} vs {h} 勝率預測｜{site.SITE_NAME}", desc, "".join(parts),
                    lastmod=g.game_date_et, jsonld=_json_ld(g))


# ---------------------------------------------------------------- team pages
def team_page(abbr: str, v: View, series, page_ids: set) -> seo.Page:
    name = team_name(abbr)
    w, l = team_record(v.all_final, abbr, v.current_season)
    parts = [f"<h1>{esc(name)} <span class=\"muted small\">{esc(abbr)}</span></h1>",
             f"<h2>本季例行賽戰績</h2><p class=\"stat\"><b>{w} 勝 {l} 敗</b></p>",
             '<p class="meta">不含 NBA Cup 決賽與比分待確認的場次。</p>']
    pts = [pt for pt in series.get(abbr, []) if pt[3] == v.current_season]
    if len(pts) >= 2:
        parts.append("<h2>Elo 走勢</h2>")
        parts.append(sparkline([pt[2] for pt in pts], f"{name} 本季 Elo 走勢"))
        parts.append(f'<p class="meta">目前 Elo {pts[-1][2]:.0f}。Elo 是球隊實力的簡易評分，由本站以 '
                     'balldontlie 比分自行計算，僅供參考。</p>')
    parts.append("<h2>近期比分</h2>" + _recent_table(v.all_final, abbr, page_ids))
    return seo.Page(team_path(abbr), f"{name} 戰績與近期比分｜{site.SITE_NAME}",
                    f"{name} 本季例行賽戰績、近 10 場比分與 Elo 走勢。", "".join(parts))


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
            out.append(f'<p class="meta">涵蓋率：合格場次 / 完賽場次 {cov.n_eligible} / {cov.n_final}；'
                       f'有預測場次 / 完賽場次 {cov.n_predicted} / {cov.n_final}。完賽場次不含比分待確認的場次；回測只含樣本足夠（eligible）的場次。</p>')
    return "".join(out)


def _gap_section(v: View, name: str) -> str:
    unt = [r.game_date_et for r in v.bt_rows if r.model_name == name and r.segment == "untouched"]
    first = taipei(v.first_live_at).date() if v.first_live_at else None
    if unt and first:
        return (f"<p>未參與開發期間的回測只到 {max(unt).isoformat()}（比賽日，美東）；即時賽前預測從 "
                f"{first.isoformat()}（台北時間）起才有紀錄。兩個日期之間的比賽沒有任何績效數字。</p>")
    if unt:
        return (f"<p>未參與開發期間的回測只到 {max(unt).isoformat()}（比賽日，美東）；"
                "目前還沒有即時賽前預測，這之後的比賽沒有任何績效數字。</p>")
    return "<p>目前沒有可引用的績效數字。</p>"


def methodology_page(v: View) -> seo.Page:
    parts = ["<h1>預測方法與回測數字</h1>", warning_block()]
    name = MODEL_NAME_FOR_MODE.get(v.mode)
    if v.mode == "none":
        parts.append("<h2>目前的模型</h2><p>模型目前未啟用，本站暫時只提供賽程與比分。</p>")
    else:
        parts.append("<h2>目前的模型</h2>")
        if v.mode == "sc":
            parts.append("<p>模型只用比分與賽程推算主客場分差，再換成主客勝率。共用 6 個特徵：兩隊 Elo 差、"
                         "兩隊休息天數差、主客隊是否背靠背、近四天三賽的差，以及兩隊出賽數。</p>")
        else:
            parts.append("<p>目前使用的是只依 Elo 差的簡化模型（原定模型未通過驗證）。"
                         "它只看兩隊的 Elo 差，推算主客場分差與勝率。</p>")
        parts.append(f"<p>{esc(site.NO_MARKET)}，也不使用傷兵與球員數據；{esc(site.NO_INJURY)}。"
                     "Elo 與所有數字都由 balldontlie 的比分計算。</p>")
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
        parts.append("<h2>即時預測紀錄</h2><p>目前預測以紙上紀錄（paper）累積，尚未用於任何實際操作。"
                     "比賽開始前寫下的預測不會事後修改，對錯由比分推導。</p>")
    return seo.Page("/methodology/", f"預測方法與回測數字｜{site.SITE_NAME}",
                    "說明預測模型用什麼、不用什麼，並分開列出開發期與未參與開發期間的回測數字與基準。",
                    "".join(parts))


# ---------------------------------------------------------------- static pages
def static_pages() -> List[seo.Page]:
    n = site.SITE_NAME
    about = (f"<h1>關於{esc(n)}</h1><p>{esc(n)}是球迷向的 NBA 數據預測與娛樂網站：用比分與賽程推算每場比賽的"
             "主客場勝率與預估分差，並公開對錯紀錄。</p>"
             f"<p>{esc(site.FOOTER_DISCLAIMER)}</p>" + warning_block())
    if site.GA_MEASUREMENT_ID:
        privacy = (f"<h1>隱私權說明</h1><p>更新日期：{esc(site.PRIVACY_UPDATED)}。</p>"
                   f"<p>{esc(n)}使用 Google Analytics 4 統計網站流量，不放廣告；網站本身不要求註冊。</p>"
                   "<h2>蒐集的項目</h2><p>瀏覽的頁面、造訪時間、裝置與瀏覽器類型、大致地區，以及用來區分不同訪客的識別碼；"
                   "不蒐集姓名、電子郵件等能直接辨識個人的資料。</p>"
                   "<h2>cookie</h2><p>Google Analytics 會在瀏覽器設定 cookie（_ga 與 _ga_ 開頭的 cookie），"
                   "用來辨識回訪的瀏覽器。</p>"
                   "<h2>第三方</h2><p>資料由 Google 處理，處理方式依 Google 的隱私權政策。</p>"
                   "<h2>停用方式</h2><p>可在瀏覽器關閉或清除 cookie，或安裝 Google 提供的 Analytics 停用外掛程式。</p>"
                   "<h2>保留期限</h2><p>流量資料依 Google Analytics 後台設定的保留期限自動刪除。</p>"
                   '<h2>聯絡</h2><p>有問題請見<a href="/contact/">聯絡頁</a>。</p>')
        privacy_desc = f"{n}的隱私權說明：使用 Google Analytics 4 統計流量，說明 cookie、第三方與停用方式。"
    else:
        privacy = (f"<h1>隱私權說明</h1><p>更新日期：{esc(site.PRIVACY_UPDATED)}。</p>"
                   f"<p>{esc(n)}目前不使用追蹤碼，也不放廣告；網站本身不要求註冊，也不主動蒐集個人資料。"
                   "代管服務可能在伺服器端留下一般的連線紀錄。</p>"
                   "<p>日後若加入網站流量分析或廣告，會先更新本頁，說明蒐集的內容、cookie、第三方與停用方式。</p>"
                   '<p>有問題請見<a href="/contact/">聯絡頁</a>。</p>')
        privacy_desc = f"{n}的隱私權說明：目前不使用追蹤碼與廣告。"
    contact = ("<h1>聯絡</h1><p>聯絡方式（聯絡表單或專用信箱）準備中，開放後會公布在這一頁。</p>")
    nf = ('<h1>找不到這個頁面</h1><p>網址可能已變更。請回到<a href="/">首頁</a>，'
          '或前往<a href="/methodology/">預測方法</a>。</p>')
    return [
        seo.Page("/about/", f"關於｜{n}", f"{n}是球迷向的 NBA 數據預測網站，說明站點定位與資料來源。", about),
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
    pages: List[seo.Page] = [home_page(v, page_ids), methodology_page(v)] + static_pages()
    pages += [team_page(a, v, series, page_ids) for a in sorted(TEAM_NAME_CH)]
    pages += [game_page(lg, v, page_ids) for lg in uniq]
    paths = [p.path for p in pages]
    if len(paths) != len(set(paths)):
        raise ValueError("duplicate page paths")
    return pages
