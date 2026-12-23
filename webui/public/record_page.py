"""Prediction record page (/record/): this season's pre-game predictions of the active model.

Every count goes through stats.record (the rule the home page uses: active model, eligible, `counted`, final game
with a trusted score, no cup final), one game at a time, so months and probability bins add up to the total.
Pure: View -> Page. The page is omitted when there is no active model or no counted prediction yet."""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from webui.public import seo, site
from webui.public.model import Game, LiveGame, View
from webui.public.pages import MODEL_NAME_FOR_MODE, SEG_ORDER, _day
from webui.public.render import breadcrumb, esc, fmt_pct
from webui.public.standings import data_date
from webui.public.stats import Record, always_home_hit, metrics, record

RECORD_PATH = "/record/"
BIN_EDGES = (0.6, 0.7, 0.8)
BIN_LABELS = ("50–60%", "60–70%", "70–80%", "80% 以上")


@dataclass(frozen=True)
class Tally:
    n: int
    right: int

    @property
    def wrong(self) -> int:
        return self.n - self.right


@dataclass(frozen=True)
class Bin:
    label: str
    n: int
    right: int
    mean_p: Optional[float]          # average favourite probability of the games in the bin


def bin_index(p_home: float) -> int:
    fav = round(max(p_home, 1.0 - p_home), 6)
    for i, edge in enumerate(BIN_EDGES):
        if fav < edge:
            return i
    return 3


def _active(v: View) -> str:
    return v.registry.model_name if (v.registry and v.mode != "none") else ""


def _season_finals(v: View) -> Dict[int, Game]:
    return {g.bdl_id: g for g in v.all_final if g.season == v.current_season}


def season_record(v: View) -> Record:
    return record(list(_season_finals(v).values()), v.page_live, _active(v), dt.date.min, dt.date.max)


def _scored(v: View) -> List[Tuple[LiveGame, Game, bool]]:
    """(row, game, correct) for each prediction the record counts, decided by stats.record itself."""
    fin, active, out = _season_finals(v), _active(v), []
    if not active:
        return out
    for lg in v.page_live:
        g = fin.get(lg.game.bdl_id)
        if g is None or lg.game.season != v.current_season:
            continue
        r = record([g], [lg], active, dt.date.min, dt.date.max)
        if r.n_scored:
            out.append((lg, g, r.right == 1))
    return out


def monthly(v: View) -> List[Tuple[Tuple[int, int], Tally]]:
    acc: Dict[Tuple[int, int], List[int]] = defaultdict(lambda: [0, 0])
    for _lg, g, ok in _scored(v):
        d = _day(g)
        cell = acc[(d.year, d.month)]
        cell[0] += 1
        cell[1] += 1 if ok else 0
    return [(k, Tally(*acc[k])) for k in sorted(acc)]


def calibration(v: View) -> List[Bin]:
    n, right, ps = [0] * 4, [0] * 4, [0.0] * 4
    for lg, _g, ok in _scored(v):
        i = bin_index(lg.pred.p_home_win)
        n[i] += 1
        right[i] += 1 if ok else 0
        ps[i] += max(lg.pred.p_home_win, 1.0 - lg.pred.p_home_win)
    return [Bin(BIN_LABELS[i], n[i], right[i], ps[i] / n[i] if n[i] else None) for i in range(4)]


def has_record(v: View) -> bool:
    return v.mode != "none" and season_record(v).n_scored > 0


# ---------------------------------------------------------------- html
def _fig(x) -> str:
    return f'<span class="fig">{esc(x)}</span>'


def _rate(right: int, n: int) -> str:
    return fmt_pct(right / n) if n >= site.MIN_SAMPLE_FOR_RATE else "—"


def _monthly_table(rows: List[Tuple[Tuple[int, int], Tally]], total: Record) -> str:
    body = "".join(
        f'<tr><td>{y} 年 {m} 月</td><td class="n">{t.n}</td><td class="n w">{t.right}</td>'
        f'<td class="n">{t.wrong}</td><td class="n w">{_rate(t.right, t.n)}</td></tr>' for (y, m), t in rows)
    body += (f'<tr class="tot"><td>本季合計</td><td class="n">{total.n_scored}</td>'
             f'<td class="n w">{total.right}</td><td class="n">{total.wrong}</td>'
             f'<td class="n w">{_rate(total.right, total.n_scored)}</td></tr>')
    return ('<div class="scroll"><table class="bt"><caption class="vh">每月預測成績</caption><thead><tr>'
            '<th scope="col">月份</th><th scope="col" class="n">場數</th><th scope="col" class="n">猜中</th>'
            '<th scope="col" class="n">猜錯</th><th scope="col" class="n">猜中率</th></tr></thead>'
            f'<tbody>{body}</tbody></table></div>')


def _calibration_table(bins: List[Bin]) -> str:
    rows = []
    for b in bins:
        ok = b.n >= site.MIN_SAMPLE_FOR_RATE
        rows.append(f'<tr><td>{esc(b.label)}</td><td class="n">{b.n}</td>'
                    f'<td class="n">{fmt_pct(b.mean_p) if ok else "—"}</td>'
                    f'<td class="n w">{fmt_pct(b.right / b.n) if ok else "—"}</td></tr>')
    return ('<div class="scroll"><table class="bt"><caption class="vh">熱門方賽前勝率分組校準</caption><thead><tr>'
            '<th scope="col">熱門方勝率</th><th scope="col" class="n">場數</th>'
            '<th scope="col" class="n">預期猜中率</th><th scope="col" class="n">實際猜中率</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def _calibration_lead(bins: List[Bin]) -> str:
    ok = [b for b in bins if b.n >= site.MIN_SAMPLE_FOR_RATE]
    if not ok:
        return ""
    b = max(ok, key=lambda x: x.n)
    return (f'<p class="lead">熱門方賽前勝率在 {_fig(b.label.replace(" 以上", "以上"))} 的 {_fig(b.n)} 場，'
            f'平均預測勝率 {fmt_pct(b.mean_p)}，實際猜中 {_fig(fmt_pct(b.right / b.n))}。</p>')


def _backtest(v: View) -> str:
    name = MODEL_NAME_FOR_MODE.get(v.mode)
    seg_rows = {seg: [r for r in v.bt_rows if r.model_name == name and r.segment == seg] for seg, _, _ in SEG_ORDER}
    items = []
    if seg_rows["dev_period"]:
        m = metrics(seg_rows["dev_period"])
        items.append((fmt_pct(m.hit), f"開發期回測猜中率（{m.n} 場），數字偏樂觀。"))
    if seg_rows["untouched"]:
        m = metrics(seg_rows["untouched"])
        items.append((fmt_pct(m.hit), f"未參與開發期間回測猜中率（{m.n} 場），較公平的參考。"))
        items.append((fmt_pct(always_home_hit(seg_rows["untouched"])), "基準：同一段期間每場都猜主場隊。"))
    if not items:
        return '<section class="sec"><h2>回測摘要</h2><p class="muted">目前沒有可引用的回測數字。</p></section>'
    cells = "".join(f'<div><span class="fig">{esc(f)}</span><p>{esc(t)}</p></div>' for f, t in items)
    return (f'<section class="sec"><h2>回測摘要</h2><div class="bk">{cells}</div>'
            '<p style="margin-top:16px">回測做法、樣本期間與各項基準見<a href="/methodology/">預測方法</a>。</p></section>')


def record_page(v: View) -> Optional[seo.Page]:
    total = season_record(v)
    if v.mode == "none" or total.n_scored == 0:
        return None
    bins = calibration(v)
    crumbs = [("首頁", "/"), ("預測戰績", None)]
    rate = f"，猜中率 {_fig(fmt_pct(total.right / total.n_scored))}" if total.n_scored >= site.MIN_SAMPLE_FOR_RATE else ""
    d = data_date(v)
    body = (breadcrumb(*crumbs) + "<h1>預測戰績</h1>"
            f'<p class="lede">{esc(v.current_season)} 例行賽，資料更新至 {d.month}/{d.day}（美東）。只計算賽前已公布的預測。</p>'
            f'<section class="sec"><p class="lead">本季 {_fig(total.n_scored)} 場賽前預測猜中 {_fig(total.right)} 場{rate}。</p>'
            f"<h2>每月成績</h2>{_monthly_table(monthly(v), total)}</section>"
            f'<section class="sec">{_calibration_lead(bins)}<h2>預測勝率與實際猜中率</h2>'
            '<p class="small muted" style="max-width:42em">依熱門方的賽前勝率分組。預期猜中率是該組平均勝率，'
            "實際猜中率是真正猜中的比例；兩者越接近，代表勝率數字越可信。</p>"
            f"{_calibration_table(bins)}"
            f'<p class="fn">累積滿 {site.MIN_SAMPLE_FOR_RATE} 場後才顯示比率；場數不足的格子只列場數。</p></section>'
            + _backtest(v))
    return seo.Page(RECORD_PATH, f"NBA 預測準不準？{v.current_season} 每場對錯全部公開｜{site.SITE_NAME}",
                    f"{v.current_season} 賽季 NBA 賽前預測的猜中場數、各月成績，以及依勝率分組的實際猜中率與回測摘要。",
                    body, lastmod=d, crumbs=crumbs)
