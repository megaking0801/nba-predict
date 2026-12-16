"""HTML building blocks + CSS for the public site. Pure strings; no DB, no network.

Visual direction (hand-written; the `frontend-design` skill was not available in this run): a quiet,
editorial "scoreboard" look. Own neutral palette (cool grey surfaces, deep teal accent), system fonts only,
mobile-first single column that opens up to two columns, probability shown as a plain split bar with the
numbers always written out (never colour alone), light default + prefers-color-scheme dark.
"""
from __future__ import annotations

import datetime as dt
import html
from typing import Iterable, List, Optional, Sequence

from jobs.teams import TEAM_NAME_CH, require_abbr

from webui.public import site
from webui.public.stats import TAIPEI, taipei


def esc(x) -> str:
    return html.escape(str(x), quote=True)


PALETTE_LIGHT = {
    "bg": "#ffffff", "surface": "#f3f5f8", "border": "#d3d9e1", "text": "#14181f",
    "muted": "#4a5565", "link": "#0a58b0", "accent": "#0f5f73", "on_accent": "#ffffff",
    "good": "#17693a", "bad": "#a12a2a",
}
PALETTE_DARK = {
    "bg": "#0f1318", "surface": "#1a2028", "border": "#323b47", "text": "#e6e9ee",
    "muted": "#a3adba", "link": "#7ab6f2", "accent": "#4fb3cc", "on_accent": "#07161c",
    "good": "#5fd08a", "bad": "#ff8d8d",
}


def _vars(pal: dict) -> str:
    return ";".join(f"--{k.replace('_', '-')}:{v}" for k, v in pal.items())


CSS = (
    ":root{" + _vars(PALETTE_LIGHT) + "}\n"
    "@media (prefers-color-scheme: dark){:root{" + _vars(PALETTE_DARK) + "}}\n"
    ":root[data-theme=dark]{" + _vars(PALETTE_DARK) + "}\n"
    """*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--text);
font:16px/1.7 system-ui,-apple-system,"Noto Sans TC","PingFang TC","Microsoft JhengHei",sans-serif}
a{color:var(--link)}
a:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.skip{position:absolute;left:-999px}.skip:focus{left:8px;top:8px;background:var(--bg);padding:4px 8px}
.wrap{max-width:46rem;margin:0 auto;padding:0 1rem}
header.top{border-bottom:1px solid var(--border);background:var(--surface)}
header.top .wrap{display:flex;flex-wrap:wrap;align-items:baseline;gap:.25rem 1.25rem;padding-top:.7rem;padding-bottom:.7rem}
.brand{font-size:1.25rem;font-weight:800;letter-spacing:.08em;color:var(--text);text-decoration:none}
nav ul{display:flex;flex-wrap:wrap;gap:.1rem 1rem;list-style:none;margin:0;padding:0}
nav a{color:var(--muted);text-decoration:none;font-size:.95rem}
nav a:hover,nav a[aria-current]{color:var(--text);text-decoration:underline}
main{padding-top:1.25rem;padding-bottom:2.5rem}
h1{font-size:1.6rem;line-height:1.3;margin:.2rem 0 .6rem}
h2{font-size:1.2rem;margin:1.8rem 0 .6rem;padding-bottom:.25rem;border-bottom:2px solid var(--border)}
h3{font-size:1.02rem;margin:1.2rem 0 .4rem}
p,ul,ol{margin:.5rem 0}
.muted{color:var(--muted)}.small{font-size:.875rem}
.warn{background:var(--surface);border-left:4px solid var(--accent);padding:.6rem .9rem;margin:1rem 0;font-size:.92rem}
.warn ul{margin:.2rem 0;padding-left:1.1rem}
.cards{display:grid;gap:.75rem;grid-template-columns:1fr}
.card{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:.8rem .95rem}
.card h3{margin:0 0 .3rem;font-size:1.05rem}
.card h3 a{color:var(--text);text-decoration:none}.card h3 a:hover{text-decoration:underline}
.meta{color:var(--muted);font-size:.875rem}
.score{font-variant-numeric:tabular-nums;font-size:1.25rem;font-weight:700;margin:.2rem 0}
.tag{display:inline-block;border:1px solid var(--border);border-radius:999px;padding:0 .55rem;font-size:.8rem;color:var(--muted);margin-left:.4rem}
.prob{margin:.5rem 0 .2rem}
.prob .nums{display:flex;justify-content:space-between;gap:.5rem;font-variant-numeric:tabular-nums;font-weight:600;font-size:.95rem}
.bar{height:10px;border-radius:5px;background:var(--border);overflow:hidden;margin:.25rem 0}
.bar span{display:block;height:100%;margin-left:auto;background:var(--accent)}
.good{color:var(--good);font-weight:700}.bad{color:var(--bad);font-weight:700}
.stat{display:flex;flex-wrap:wrap;gap:.3rem 1.4rem;align-items:baseline}
.stat b{font-size:1.5rem;font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;margin:.5rem 0}
table{border-collapse:collapse;width:100%;min-width:30rem;font-variant-numeric:tabular-nums}
th,td{padding:.4rem .6rem;border-bottom:1px solid var(--border);text-align:left;font-size:.93rem;white-space:nowrap}
th{background:var(--surface);font-weight:700}
td.n,th.n{text-align:right}
.teams{display:grid;gap:.3rem;grid-template-columns:repeat(2,1fr);list-style:none;padding:0}
.spark{width:100%;height:auto;max-width:28rem;color:var(--accent);display:block}
footer.bottom{border-top:1px solid var(--border);background:var(--surface);padding:1.2rem 0 2rem;font-size:.88rem;color:var(--muted)}
footer.bottom ul{display:flex;flex-wrap:wrap;gap:.2rem 1rem;list-style:none;padding:0;margin:.5rem 0 0}
@media (min-width:40rem){
.cards{grid-template-columns:1fr 1fr}
.teams{grid-template-columns:repeat(3,1fr)}
h1{font-size:1.9rem}
}
@media (min-width:60rem){.teams{grid-template-columns:repeat(5,1fr)}}
"""
)

NAV = [("/", "首頁"), ("/methodology/", "預測方法"), ("/about/", "關於"), ("/privacy/", "隱私權"),
       ("/contact/", "聯絡")]


def team_name(abbr: str) -> str:
    return TEAM_NAME_CH[require_abbr(abbr)]


def team_label(abbr: str) -> str:
    a = require_abbr(abbr)
    return f"{esc(TEAM_NAME_CH[a])}<span class=\"muted small\"> {esc(a)}</span>"


def team_link(abbr: str) -> str:
    a = require_abbr(abbr)
    return f'<a href="/team/{a.lower()}/">{esc(TEAM_NAME_CH[a])}</a>'


def document(head_html: str, body: str, current_path: str) -> str:
    cur = ' aria-current="page"'
    nav = "".join(
        f'<li><a href="{p}"{cur if p == current_path else ""}>{esc(t)}</a></li>' for p, t in NAV)
    return (
        '<!doctype html>\n<html lang="zh-Hant">\n<head>\n' + head_html +
        f"\n<style>{CSS}</style>\n</head>\n<body>\n"
        '<a class="skip" href="#main">跳到主要內容</a>\n'
        f'<header class="top"><div class="wrap"><a class="brand" href="/">{esc(site.SITE_NAME)}</a>'
        f'<nav aria-label="主選單"><ul>{nav}</ul></nav></div></header>\n'
        f'<main id="main"><div class="wrap">\n{body}\n</div></main>\n'
        '<footer class="bottom"><div class="wrap">'
        f"<p>{esc(site.FOOTER_DISCLAIMER)}</p>"
        f"<p>{esc(site.SITE_NAME)}：球迷向的數據預測與娛樂內容。</p>"
        f"<ul>{nav}</ul></div></footer>\n</body>\n</html>\n")


def warning_block() -> str:
    items = "".join(f"<li>{esc(w)}</li>" for w in site.WARNINGS)
    return f'<aside class="warn" aria-label="使用提醒"><ul>{items}</ul></aside>'


# ---------------------------------------------------------------- formatting
def fmt_tipoff(ts: Optional[dt.datetime]) -> str:
    if ts is None:
        return "時間未定"
    t = taipei(ts)
    return f"{t.month:02d}/{t.day:02d}（{site.WEEKDAYS_ZH[t.weekday()]}）{t:%H:%M}"


def fmt_day(d: dt.date) -> str:
    return f"{d.month:02d}/{d.day:02d}（{site.WEEKDAYS_ZH[d.weekday()]}）"


def fmt_taipei_stamp(ts: dt.datetime) -> str:
    return f"{taipei(ts):%Y-%m-%d %H:%M}"


def fmt_pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def margin_text(m: float) -> str:
    if abs(m) < 0.05:
        return "雙方持平"
    return f"{'主隊' if m > 0 else '客隊'} +{abs(m):.1f}"


def prob_block(home: str, away: str, p_home: float, pred_margin: float) -> str:
    ph = max(0, min(100, int(round(p_home * 100))))
    pa = 100 - ph
    return (
        '<div class="prob">'
        f'<div class="nums"><span>客 {esc(team_name(away))} {pa}%</span>'
        f'<span>主 {esc(team_name(home))} {ph}%</span></div>'
        f'<div class="bar" role="img" aria-label="主隊勝率 {ph}%，客隊勝率 {pa}%"><span style="width:{ph}%"></span></div>'
        f'<div class="meta">預估分差：{esc(margin_text(pred_margin))}</div></div>')


def table(headers: Sequence[str], rows: Iterable[Sequence[str]], num_cols: Sequence[int] = ()) -> str:
    """Cells are already-safe HTML; headers are escaped here."""
    n = ' class="n"'
    th = "".join(f'<th{n if i in num_cols else ""}>{esc(h)}</th>' for i, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(f'<td{n if i in num_cols else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>"
        for r in rows)
    return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def sparkline(values: List[float], label: str) -> str:
    if len(values) < 2:
        return ""
    w, h, pad = 300.0, 90.0, 6.0
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    pts = " ".join(
        f"{pad + i * (w - 2 * pad) / (len(values) - 1):.1f},{h - pad - (v - lo) / span * (h - 2 * pad):.1f}"
        for i, v in enumerate(values))
    return (f'<svg class="spark" viewBox="0 0 {w:.0f} {h:.0f}" role="img" aria-label="{esc(label)}">'
            f'<polyline fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round" '
            f'stroke-linecap="round" points="{pts}"/></svg>')
