"""HTML building blocks + CSS for the public site. Pure strings; no DB, no network.

Visual direction (spec: docs/superpowers/specs/2026-12-17-public-site-redesign-design.md): a night scoreboard.
Near-black ground, one level of tiles, giant condensed Archivo numerals for both win percentages (the favoured
side bright, the other dimmed), a proportional two-segment bar with a centre 50% tick. Team colours appear only
inside the small circular badges. Amber is the single accent: brand mark, predicted-margin number, the feature
tile's bar, focus rings. Hit / miss are neutral (no green / red). Dark only (color-scheme: dark).
"""
from __future__ import annotations

import datetime as dt
import html
import re
from typing import Iterable, List, Optional, Sequence, Tuple

from jobs.teams import TEAM_NAME_CH, require_abbr

from webui.public import site
from webui.public.stats import TAIPEI, taipei
from webui.public.teams_style import badge_colors

FONT_URL = "/static/fonts/archivo-latin.woff2"


def esc(x) -> str:
    return html.escape(str(x), quote=True)


# colour tokens; every text token is checked >= 4.5:1 on bg and tile, amber too (tests/test_public_redesign.py)
PALETTE = {
    "bg": "#0A0B0E", "tile": "#15171C", "raised": "#23272E",
    "line": "#262A31", "line2": "#363B44",
    "ink": "#F3F4F6", "ink2": "#C9CDD4", "muted": "#9AA1AC",
    "amber": "#FFB84D", "rest": "#4B515B",
}


def _vars(pal: dict) -> str:
    return ";".join(f"--{k}:{v}" for k, v in pal.items())


_LATIN = ("U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,"
          "U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD")

CSS = (
    "@font-face{font-family:Archivo;font-style:normal;font-weight:400 700;font-stretch:75% 100%;"
    f'font-display:swap;src:url("{FONT_URL}") format("woff2");unicode-range:{_LATIN}}}\n'
    ":root{" + _vars(PALETTE) + ";color-scheme:dark}\n"
    """:root{--num:Archivo,"PingFang TC","Noto Sans CJK TC","Microsoft JhengHei",system-ui,sans-serif}
*{box-sizing:border-box;min-width:0}
html{background:var(--bg);-webkit-text-size-adjust:100%}
html,body{overflow-x:clip}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.75 var(--num);font-synthesis:none;line-break:strict}
a{color:inherit;text-decoration:underline;text-decoration-color:var(--muted);text-underline-offset:.2em}
a:hover{text-decoration-color:var(--ink)}
a:focus-visible{outline:2px solid var(--amber);outline-offset:2px}
::selection{background:var(--ink);color:var(--bg)}
.skip{position:absolute;left:-999px}.skip:focus{left:8px;top:8px;background:var(--bg);padding:4px 8px;z-index:2}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.wrap{max-width:1200px;margin:0 auto;padding:0 max(16px,3vw)}
header.top .wrap{display:flex;justify-content:space-between;align-items:center;gap:8px 16px;flex-wrap:wrap;min-height:64px;border-bottom:1px solid var(--line)}
.brand{display:inline-flex;align-items:center;gap:12px;text-decoration:none;white-space:nowrap;font-size:20px;line-height:1.2;padding:8px 0}
.mark{width:28px;height:28px;border-radius:50%;border:6px solid var(--amber);flex:none}
.brand .bn{font-weight:700;font-stretch:80%;font-size:24px;margin-right:2px}
.brand .bz{font-weight:700}
nav ul{display:flex;flex-wrap:wrap;gap:0 4px;list-style:none;margin:0;padding:0;max-width:none;font-size:15px}
nav a{display:inline-block;padding:4px 14px;line-height:24px;border-radius:999px;color:var(--ink2);text-decoration:none}
nav a:hover{color:var(--ink);text-decoration:underline}.top nav a[aria-current]{background:var(--ink);color:var(--bg);font-weight:600}
main{padding-bottom:24px}
main>.wrap,.band .wrap{padding-top:40px}
main a:not(.rl){display:inline-block;padding:2px 0;line-height:24px}
h1{font-size:clamp(28px,4.2vw,40px);line-height:1.25;font-weight:700;margin:0 0 12px;text-wrap:balance;max-width:22em;word-break:keep-all;overflow-wrap:anywhere}
h1 .n{font-size:1.18em}
h2{font-size:clamp(22px,2.4vw,26px);line-height:1.35;font-weight:700;margin:64px 0 20px;text-wrap:balance}
h1+h2,.meta+h2{margin-top:48px}
h3{font-size:18px;line-height:1.4;font-weight:600;margin:32px 0 8px}
p,ul,ol,dl{margin:0 0 12px;max-width:42em}
.n{font-variant-numeric:tabular-nums lining-nums;font-stretch:80%}
.muted,.meta,.date{color:var(--muted)}.small{font-size:15px}.meta{font-size:15px}
.date{font-size:16px;margin:0 0 8px}
.lede{color:var(--muted);max-width:36em;margin:0}
.fact{font-size:48px;font-weight:700;line-height:1.2}
.crumb{font-size:15px;color:var(--muted);margin:0 0 24px}
.crumb a{color:var(--muted)}
.games{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin:0 0 8px}
.day{margin:48px 0 16px;font-size:20px;line-height:1.4;color:var(--ink);font-weight:600}
.row{position:relative;display:flex;flex-direction:column;background:var(--tile);border:1px solid var(--line);border-radius:20px;padding:20px 22px}
.g-top{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:12px;color:var(--muted);font-size:15px;line-height:1.5}
.t{font-variant-numeric:tabular-nums;color:var(--ink2);font-weight:600}
.body{display:flex;flex-direction:column;flex:1}
.pair{display:flex;flex-direction:column;gap:2px}
.team{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:12px;padding:4px 0}
.who{display:flex;flex-wrap:wrap;align-items:baseline;gap:0 8px;font-size:17px;font-weight:600;line-height:1.3}
.sd{font-size:15px;font-weight:400;color:var(--muted)}
.badge{width:32px;height:32px;border-radius:50%;flex:none;display:grid;place-items:center;border:1px solid var(--line2);font-family:var(--num);font-stretch:78%;font-weight:700;font-size:12px;letter-spacing:.04em;line-height:1}
.pc{font-family:var(--num);font-variant-numeric:proportional-nums lining-nums;font-stretch:75%;font-size:54px;line-height:1;font-weight:700;letter-spacing:-.01em;text-align:right}
.team.dim{color:var(--muted)}.team.dim .pc{color:var(--muted)}
.row.link:hover .nm,.row.link:focus-within .nm{text-decoration:underline;text-decoration-color:var(--ink);text-underline-offset:.2em}
.rl{text-decoration:none}
.rl::after{content:"";position:absolute;inset:0;border-radius:20px}
.rl:focus-visible{outline:none}.rl:focus-visible::after{outline:2px solid var(--amber);outline-offset:-2px}
.track{position:relative;display:flex;gap:3px;height:4px;margin:16px 0 16px}
.track i{display:block;height:100%;min-width:4px;border-radius:3px}
.track .fav{background:var(--ink)}
.track .dog{background:var(--rest)}
.track.top .fav{background:var(--amber)}
.track s{position:absolute;left:50%;top:-5px;bottom:-5px;width:2px;margin-left:-1px;background:var(--ink2)}
.line{display:flex;justify-content:space-between;align-items:center;gap:8px 16px;flex-wrap:wrap;margin-top:auto;padding-top:14px;border-top:1px solid var(--line)}
.m{font-size:16px;font-weight:600;line-height:1.5}
.amt{color:var(--amber);font-size:1.15em}
.pre{color:var(--muted)}
.na{color:var(--muted);font-size:15px;margin:10px 0}
.score{font-size:20px;font-weight:600;margin-right:12px}
.verdict{display:inline-block;font-size:15px;font-weight:600;line-height:24px;padding:2px 12px;border-radius:8px;background:var(--raised);color:var(--ink)}
.ctx{font-size:15px;color:var(--muted);margin:10px 0 0;max-width:none;line-height:1.6}
.row.big{padding:28px 32px}
.row.big{max-width:880px;margin:0 0 16px}
.row.big .pair{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:24px}
.row.big .team{grid-template-columns:auto minmax(0,1fr);grid-template-areas:"b w" "p p";gap:12px;align-content:start}
.row.big .badge{width:56px;height:56px;font-size:17px;grid-area:b}
.row.big .who{grid-area:w;font-size:20px;flex-direction:column;gap:0}
.row.big .pc{grid-area:p;font-size:132px;line-height:.95;text-align:left;margin-top:8px}
.row.big .team.h{grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"w b" "p p";text-align:right}
.row.big .team.h .who{align-items:flex-end}
.row.big .team.h .pc{text-align:right}
.row.big .track{height:8px;gap:4px;margin:24px 0 20px}
.row.big .track s{top:-6px;bottom:-6px}
.row.big .m{font-size:24px}
.rec{background:var(--tile);border:1px solid var(--line);border-radius:20px;padding:28px 28px 24px;display:flex;flex-direction:column}
.rec .lab{color:var(--ink2);margin:0}
.rec-n{display:flex;align-items:baseline;gap:20px;flex-wrap:wrap;margin-top:12px}
.rec-n div{display:flex;align-items:baseline;gap:6px}
.rec-n .big{font-family:var(--num);font-stretch:75%;font-weight:700;font-size:88px;line-height:.95;color:var(--ink);font-variant-numeric:proportional-nums lining-nums}
.rec-n .zh{font-size:22px;font-weight:600}
.rec .track{height:8px;gap:4px;margin:20px 0 12px}
.rec .rate{margin:0;font-size:17px;color:var(--ink)}
.rec .meta{margin:auto 0 0;padding-top:12px}
.facts{padding-left:1.1em}.facts li{margin:0 0 6px}
.kv{display:grid;grid-template-columns:minmax(0,9em) minmax(0,1fr);gap:16px;padding:12px 0;border-top:1px solid var(--line);max-width:42em}
.kv:last-of-type{border-bottom:1px solid var(--line)}
.kv span:first-child{color:var(--muted)}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;margin:8px 0 16px}
table{border-collapse:collapse;width:100%;min-width:30rem;font-variant-numeric:tabular-nums}
th,td{padding:10px 12px 10px 0;border-bottom:1px solid var(--line);text-align:left;font-size:15px;white-space:nowrap}
th{font-weight:600;color:var(--muted);border-bottom-color:var(--line2)}
td.n,th.n{text-align:right}
.tn{display:none}
dl{display:grid;grid-template-columns:minmax(0,9em) minmax(0,1fr);gap:0 16px}
dt{color:var(--muted)}dd{margin:0}
.teams{display:grid;gap:0 16px;grid-template-columns:repeat(2,minmax(0,1fr));list-style:none;padding:0;max-width:none}
.teams li{border-top:1px solid var(--line)}
main .teams a{display:block;padding:8px 0}
.spark{width:100%;height:auto;max-width:28rem;color:var(--ink);display:block}
@media (min-width:640px){.teams{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media (min-width:960px){.teams{grid-template-columns:repeat(5,minmax(0,1fr))}}
@media (max-width:1040px){
.games{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media (max-width:700px){
header.top .wrap{padding-top:4px;padding-bottom:4px}
main>.wrap,.band .wrap{padding-top:28px}
h2{margin-top:48px}
.games{grid-template-columns:minmax(0,1fr);gap:12px}
.row{padding:16px 18px}
.row.big{padding:22px 20px}
.row.big .pair{gap:12px}
.row.big .pc{font-size:84px}
.row.big .who{font-size:17px}
.row.big .badge{width:44px;height:44px;font-size:14px}
.row.big .m{font-size:20px}
.pc{font-size:46px}
.rec{padding:22px 20px}
.rec-n .big{font-size:60px}
.fact{font-size:40px}
.tw{display:none}.tn{display:block}
.tn table{min-width:0}.tn td,.tn th{white-space:normal}
.kv{grid-template-columns:minmax(0,1fr);gap:2px}
dl{grid-template-columns:minmax(0,1fr)}
}
.notes{list-style:none;margin:0 0 28px;padding:0;max-width:none}
.notes li{display:grid;grid-template-columns:7em minmax(0,1fr);gap:16px;align-items:baseline;padding:16px 0;border-top:1px solid var(--line)}
.notes li:last-child{border-bottom:1px solid var(--line)}
.notes p{margin:0;max-width:none;font-size:16px;line-height:1.7}
.fig{font-family:var(--num);font-stretch:75%;font-weight:700;font-size:30px;line-height:1;font-variant-numeric:proportional-nums lining-nums;white-space:nowrap}
.cols{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:16px 40px;align-items:start;margin:28px 0 16px}
.cols h2{margin:0 0 16px}
.cols .row.big{max-width:none;margin:0}
@media (min-width:1041px){.cols>section:first-child{container-type:inline-size}.cols .row.big .pc{font-size:clamp(72px,min(19cqw,132px),132px)}}
.notes.res li{border-top-color:var(--line2)}
.notes.h{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 32px;margin:28px 0 8px}
.notes.h li{grid-template-columns:minmax(0,1fr);gap:8px;border-bottom:1px solid var(--line)}
.dgrid{margin-top:16px}
.dgrid .row{padding:18px 20px}
.dgrid .pc{font-size:50px}
.daynav{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;margin-top:40px;padding-top:16px;border-top:1px solid var(--line)}
.mo{margin-top:40px}
@media (max-width:1040px){.cols{grid-template-columns:minmax(0,1fr)}.cols section+section h2:first-child{margin-top:24px}.notes.h{grid-template-columns:minmax(0,1fr)}.notes.h li{grid-template-columns:7em minmax(0,1fr);gap:16px}}
@media (max-width:700px){.fig{font-size:26px}.notes li,.notes.h li{grid-template-columns:6.4em minmax(0,1fr);gap:12px}.dgrid .row{padding:16px 18px}}
@media (max-width:420px){.row.big .pc{font-size:72px}header nav ul{gap:0 2px}header nav a{padding:4px 10px}}
.ysum{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:16px 32px;background:var(--tile);border:1px solid var(--line);border-radius:20px;padding:22px 28px;margin:0 0 16px}
.ys-t{margin:0;font-size:22px;font-weight:600;line-height:1.4;max-width:none}
.ys-t .n{font-family:var(--num);font-stretch:75%;font-weight:700}
.ys-t>.n{font-size:1.15em}
.ys-k{white-space:nowrap}.ys-k b{font-size:44px;line-height:1;margin-left:4px;vertical-align:-4px}
.ys-r{display:flex;flex-direction:column;align-items:flex-end;gap:8px}
.sqs{display:flex;flex-wrap:wrap;gap:8px}
.sqs i,.lg i{display:block;flex:none;width:26px;height:26px;border-radius:6px;border:2px solid var(--ink2)}
.sqs i.on,.lg i.on{background:var(--ink2)}
.sqs i.na,.lg i.na{margin:0;border-style:dashed;border-color:var(--muted)}
.lg{display:flex;flex-wrap:wrap;gap:4px 20px;margin:0;font-size:15px;color:var(--ink2);max-width:none}
.lg span{display:inline-flex;align-items:center;gap:8px}.lg i{width:16px;height:16px;border-radius:4px}
.yt{min-width:0;margin:8px 0 0}
.yt th{font-size:15px;padding:10px 16px 10px 0}
.yt td{padding:14px 16px 14px 0;font-size:16px;vertical-align:middle;white-space:normal}
.yt tr:last-child td{border-bottom-color:var(--line2)}
.yt th:first-child{width:30%}
main a.yl{padding:0;text-decoration:none}
.yl{display:flex;flex-direction:column;gap:6px}
a.yl:hover .yn{text-decoration:underline;text-underline-offset:.2em}
.yp2{display:flex;align-items:center;gap:10px;line-height:1.3}
.yt .badge{width:28px;height:28px;font-size:11px}
.yn{font-weight:600;font-size:17px}
.ysc{text-align:right}
td.ysc span{display:block;font-family:var(--num);font-stretch:80%;font-size:22px;line-height:34px;color:var(--muted);font-weight:500}
td.ysc span.w{color:var(--ink);font-weight:700}
.ypr,.ywn{font-size:17px;font-weight:600}
.ypr b,.ywn b{font-family:var(--num);font-stretch:80%;font-size:22px;font-weight:700}
.yt th:nth-child(2),td.ysc{padding-right:32px}
.yrs{text-align:right;padding-right:0!important;width:7em}
.vt{display:inline-grid;place-items:center;width:5.5em;height:36px;border-radius:8px;border:2px solid var(--ink);font-size:16px;font-weight:700;line-height:1;letter-spacing:.08em}
.vt-on{background:var(--ink);color:var(--bg)}
.vt-off{background:transparent;color:var(--ink)}
.vn{color:var(--muted);font-size:15px;line-height:1.4;display:inline-block;max-width:6em}
.mapcard{display:grid;grid-template-columns:minmax(0,1fr) 340px;background:var(--tile);border:1px solid var(--line);border-radius:20px;overflow:hidden;margin-top:20px}
.mapbox{padding:24px 12px 20px 20px;display:flex;align-items:center}
.usmap{display:block;width:100%;height:auto}
.usmap .land{fill:var(--raised);stroke:var(--rest);stroke-width:1.5;stroke-linejoin:round}
.usmap .border{fill:none;stroke:var(--rest);stroke-width:1.5;stroke-dasharray:5 5}
.usmap .mlab{fill:var(--muted);font-size:24px;font-family:var(--num);text-anchor:middle}
.usmap .ld line{stroke:var(--ink2);stroke-width:1.5}
.usmap .ct circle{fill:var(--ink)}
.usmap .dot{stroke:var(--bg);stroke-width:2.5}
.usmap .badge-t{font-family:var(--num);font-stretch:78%;font-weight:700;font-size:15px;text-anchor:middle;letter-spacing:.03em;pointer-events:none}
.usmap .ring{fill:none;stroke:var(--ink);stroke-width:3.5;opacity:0}
.usmap .mb{cursor:pointer;outline:none;text-decoration:none}
.usmap .mb:hover .ring,.usmap .mb.on .ring{opacity:1}
.usmap .mb:focus-visible .ring{opacity:1;stroke:var(--amber)}
.usmap .ph{display:none}
.tpanel{border-left:1px solid var(--line);padding:28px 28px 24px;display:flex;flex-direction:column}
.tp-k{color:var(--muted);font-size:15px;margin:0 0 14px}
.tp-head{display:flex;align-items:center;gap:16px}
.tp-badge{width:72px;height:72px;border-radius:50%;display:grid;place-items:center;flex:none;border:1px solid var(--line2);font-stretch:78%;font-weight:700;font-size:20px;letter-spacing:.04em;line-height:1}
.tp-name{font-size:32px;font-weight:700;line-height:1.2;margin:0}
.tp-sub{display:flex;gap:10px;color:var(--ink2);font-size:15px;margin:4px 0 0}
.tp-dl{display:block;margin:22px 0 18px}
.tp-dl>div{display:grid;grid-template-columns:5.5em minmax(0,1fr);gap:12px;padding:10px 0;border-top:1px solid var(--line);align-items:baseline}
.tp-dl>div:last-child{border-bottom:1px solid var(--line)}
.tp-dl [hidden]{display:none}
.tp-dl dt{color:var(--muted);font-size:15px}
.tp-dl dd{font-size:16px;font-weight:600;white-space:pre-line}
.tp-big{font-family:var(--num);font-stretch:75%;font-size:36px!important;line-height:1;font-weight:700}
main a.tp-link{display:flex;align-items:center;justify-content:center;min-height:48px;padding:6px 16px;border-radius:999px;background:var(--ink);color:var(--bg);font-weight:700;text-decoration:none;font-size:16px;text-align:center}
main a.tp-link:hover{text-decoration:underline;text-decoration-color:var(--bg)}
.tp-note{color:var(--muted);font-size:15px;margin:14px 0 0;line-height:1.6}
.tl{display:none}
#teams+.small{margin-top:24px}
.site-foot{margin-top:96px;background:var(--tile);border-top:1px solid var(--line);color:var(--ink2);font-size:15px}
.site-foot .wrap{padding-top:64px;padding-bottom:36px}
.ft-hero{padding-bottom:48px;border-bottom:1px solid var(--line)}
.ft-brand{display:inline-flex;align-items:center;gap:14px;text-decoration:none;color:var(--ink);line-height:1.2;padding:4px 0}
.ft-brand .mark{width:36px;height:36px;border-width:8px}
.ft-brand .bn{font-weight:700;font-stretch:80%;font-size:30px}
.ft-brand .bz{font-weight:700;font-size:24px}
.ft-promise{font-size:clamp(28px,4.4vw,52px);line-height:1.25;font-weight:700;color:var(--ink);margin:28px 0 16px;max-width:none;text-wrap:balance;word-break:keep-all}
.ft-desc{font-size:17px;color:var(--ink2);margin:0;max-width:40em}
.ft-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:32px;padding:44px 0 36px}
.fh{font-size:15px;font-weight:600;color:var(--muted);margin:0 0 12px;line-height:1.5}
.site-foot ul{display:block;list-style:none;margin:0;padding:0;max-width:none}
.site-foot .ft-col a{display:inline-block;padding:6px 0;line-height:24px;font-size:16px;color:var(--ink);text-decoration:none}
.site-foot .ft-col a:hover{text-decoration:underline}
.ft-col p{margin:0 0 12px;font-size:16px;color:var(--ink);line-height:1.6}
.ft-know{border-top:1px solid var(--line);padding:32px 0 36px}
.ft-know ul{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 32px}
.ft-know li{color:var(--ink);font-size:16px;line-height:1.55}
.ft-legal{display:flex;justify-content:space-between;align-items:baseline;gap:8px 32px;flex-wrap:wrap;border-top:1px solid var(--line);padding-top:20px;color:var(--muted)}
.ft-legal p{margin:0;max-width:none}
.ft-copy{white-space:nowrap}
@media (max-width:1040px){
.mapcard{grid-template-columns:minmax(0,1fr)}
.tpanel{border-left:0;border-top:1px solid var(--line)}
}
@media (max-width:780px){
.mapbox{padding:14px 10px}
.usmap .dk,.usmap .ld,.usmap .ct{display:none}
.usmap .ph{display:inline}
.usmap .mlab{font-size:46px}
.tpanel{display:none}
.tl{display:grid;grid-template-columns:1fr 1fr;gap:0 16px;margin-top:20px}
.tl h3{font-size:18px;margin:0 0 4px}
.tl h4{font-size:15px;font-weight:600;color:var(--muted);margin:14px 0 2px;line-height:1.5}
.tl ul{list-style:none;margin:0;padding:0}
.tl li{border-top:1px solid var(--line)}
main .tl a{display:flex;align-items:center;gap:10px;min-height:44px;padding:4px 0;text-decoration:none;font-size:16px}
.tl .badge{width:28px;height:28px;font-size:11px}
}
@media (max-width:700px){
.ysum{padding:18px 20px}.ys-t{font-size:19px}.ys-k b{font-size:36px}
.ys-r{align-items:flex-start;width:100%}.sqs{gap:6px}.sqs i{width:24px;height:24px}
.yt thead{display:none}
.yt,.yt tbody{display:block}
.yt tr{display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"mt sc" "pr rs" "wn rs";column-gap:16px;padding:14px 0;border-bottom:1px solid var(--line)}
.yt td{border:0;padding:0}
.ymt{grid-area:mt}td.ysc{grid-area:sc;display:block;padding-right:0}
.ypr{grid-area:pr;margin-top:10px}.ywn{grid-area:wn}
.yrs{grid-area:rs;align-self:end;width:auto}
.ypr::before,.ywn::before{content:attr(data-l);display:inline-block;width:5em;font-size:15px;font-weight:400;color:var(--muted)}
.ypr,.ywn{font-size:16px}.ypr b,.ywn b{font-size:19px}
td.ysc span{font-size:20px;line-height:34px}
.vt{width:4.6em;height:34px;font-size:15px}
.site-foot{margin-top:64px}
.site-foot .wrap{padding-top:44px}
.ft-hero{padding-bottom:36px}
.ft-grid{grid-template-columns:1fr 1fr;gap:28px 16px;padding:32px 0 28px}
.ft-grid .ft-col:nth-child(3){grid-column:1/-1}
.ft-know ul{grid-template-columns:1fr}
.ft-legal{flex-direction:column}
}
"""
)

# data pages (standings / record / playoffs): dense tables under a large quotable sentence
CSS += """
.lead{font-size:clamp(24px,3.4vw,34px);line-height:1.4;font-weight:700;max-width:26em;margin:0 0 20px;text-wrap:balance}
.lead .fig{font-size:1.25em;vertical-align:-.03em}
.sec{margin:0 0 56px}
.sec h2{margin:40px 0 12px}
.sec>.lead{margin-top:40px}
.bt{min-width:0;width:100%}
.bt th,.bt td{padding:9px 14px 9px 0;font-size:16px;vertical-align:middle}
.bt th{font-size:15px;white-space:nowrap}
.bt th:last-child,.bt td:last-child{padding-right:0}
.bt td.n{font-family:var(--num);font-stretch:80%;font-size:18px;font-weight:500}
.bt td.w{font-weight:700;color:var(--ink)}
.bt td.rk{width:2.2em;color:var(--muted);font-family:var(--num);font-stretch:80%;font-size:18px}
.bt td.tm{white-space:nowrap}
.bt .tmw{display:inline-flex;align-items:center;gap:10px}
.bt .badge{width:30px;height:30px;font-size:11px}
.bt .sk{display:none;color:var(--muted);font-size:15px}
.bt tr.cut td{border-bottom:2px solid var(--ink2)}
.bt tr.pi td{border-bottom:1px solid var(--line)}
.bt tr.lbl td{white-space:normal;padding:6px 0;color:var(--muted);font-size:15px;border-bottom:1px solid var(--line2);background:none}
.bt tbody tr:last-child td{border-bottom-color:var(--line2)}
.bt tr.tot td{border-top:1px solid var(--line2);font-weight:600}
.bk{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 32px;margin:8px 0 0}
.bk div{padding:16px 0;border-top:1px solid var(--line2)}
.bk .fig{display:block;margin-bottom:8px;color:var(--ink)}
.bk p{margin:0;font-size:16px;line-height:1.6;max-width:none}
.pb{display:block;height:3px;margin-top:5px;background:var(--line);border-radius:2px;width:100%;min-width:3.2em}
.pb i{display:block;height:100%;background:var(--ink2);border-radius:2px;min-width:1px}
.pb.z i{display:none}
.pc2{display:block;line-height:1.2}
.bt td.pp{min-width:5.2em}
.bt td.pp .pc2{font-family:var(--num);font-stretch:80%;font-size:18px;font-weight:500;text-align:right}
.bt td.ch .pc2{font-weight:700;color:var(--ink)}
.bt td.ch .pb i{background:var(--ink)}
.conf{margin-top:48px}
.conf h2{margin:0 0 8px}
.pg-tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0 24px;margin:20px 0 8px}
.tile{display:grid;grid-template-columns:auto minmax(0,1fr);grid-template-areas:"b w" "p p" "s s";align-items:center;gap:8px 12px;padding:18px 0;border-top:1px solid var(--line2)}
.tile .badge{grid-area:b}
.tile .who{grid-area:w;font-size:17px;font-weight:600;line-height:1.3;display:flex;flex-direction:column}
.tile .sd{display:block;margin:0}
.tile .big{grid-area:p;font-family:var(--num);font-stretch:75%;font-weight:700;font-size:64px;line-height:1;font-variant-numeric:proportional-nums lining-nums}
.tile .sub{grid-area:s;color:var(--muted);font-size:15px;line-height:1.5;margin:0}
@media (max-width:1040px){.pg-tiles{grid-template-columns:repeat(2,minmax(0,1fr))}}
.fn{color:var(--muted);font-size:15px;margin:8px 0 0;max-width:42em}
.fn+.fn{margin-top:4px}
@media (max-width:700px){
.bt th,.bt td{padding:9px 10px 9px 0}
.bt .x{display:none}
.bt .sk{display:block;line-height:1.3}
.bt td.n{font-size:16px}
.bt th{white-space:normal;line-height:1.3;vertical-align:bottom}
.bt th.rkh{width:1.6em}
.bt th.l10{white-space:nowrap}
.bt .tmw{gap:8px}
.bt .tmw .nm{line-height:1.25}
.bt .badge{width:28px;height:28px;font-size:10px}
.bk{grid-template-columns:minmax(0,1fr)}
.bt td.pp{min-width:0}
.bt td.pp .pc2{font-size:17px}
.pg-tiles{grid-template-columns:minmax(0,1fr)}
.tile{grid-template-columns:auto minmax(0,1fr) auto;grid-template-areas:"b w p" "s s s";padding:14px 0}
.tile .big{font-size:48px;text-align:right}
}
@media (max-width:420px){
.bt th,.bt td{padding-right:7px}
.bt td.rk{width:2.4em;font-size:16px}
}
"""

# projected bracket (/playoffs/). Every slot is 48px tall with its line at the bottom, so the line that joins two
# slots ends exactly on the line of the next round's slot. West reads left to right, east mirrors it from 760px up.
CSS += """
.bk-l{font-size:20px;line-height:1.5;font-weight:600;margin:0 0 4px;max-width:none}.bk-m{margin:0}
.bkt{--g:14px;display:grid;grid-template-columns:minmax(0,1fr) 150px minmax(0,1fr);grid-template-areas:"w c e";gap:14px;margin:20px 0 0}
.bkt h3{font-size:20px;margin:0 0 8px}
.bkt h4{font-size:15px;line-height:1.4;font-weight:600;margin:0}
.bkt h4 span{font-weight:400;color:var(--muted)}
.bkt ul{list-style:none;margin:0;padding:0;max-width:none}
.side.w{grid-area:w}.side.e{grid-area:e}
.rds{display:grid;grid-template-columns:minmax(164px,1.5fr) minmax(0,1fr) minmax(0,1fr);gap:0 var(--g)}
.rd{display:flex;flex-direction:column}
.rd h4{min-height:48px}.rd h4 span{display:block}
.rd ul{flex:1;display:flex;flex-direction:column}
.rd li{position:relative;flex:1;display:flex;flex-direction:column;justify-content:space-around;min-height:108px}
.rd:not(:last-child) li::after{content:"";position:absolute;right:calc(-1*var(--g));width:var(--g);top:calc(25% + 22px);bottom:calc(25% - 24px);border:2px solid var(--line2);border-left:0}
main a.sl{display:flex;align-items:center;gap:5px;height:48px;padding:0 2px;border-bottom:2px solid var(--line2);font-size:15px;line-height:20px;text-decoration:none;white-space:nowrap}
main a.sl:hover{background:var(--tile)}main a.sl:hover .nm{text-decoration:underline}
.sl .nm{font-weight:600}
.sl .badge{width:26px;height:26px;font-size:10px}
.sl .sn{width:10px;color:var(--muted)}
.sl b{margin-left:auto;font-stretch:75%;font-size:20px}
main .rd+.rd a.sl{padding:0;display:grid;grid-template-columns:auto minmax(0,1fr);grid-template-areas:"b n" "b p";gap:0 8px;align-content:center}
.rd+.rd .badge,.ou .badge{grid-area:b}.rd+.rd .nm,.ou .nm{grid-area:n}.rd+.rd b,.ou b{grid-area:p}
.rd+.rd b{margin:0}
.ou{margin-top:24px}.ou h4 span{margin-left:8px}
.ou ul{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 var(--g)}
main .ou a.sl{border-bottom:1px solid var(--line)}
.champ{grid-area:c;align-self:center;display:flex;flex-direction:column;align-items:center;text-align:center;gap:6px}
.champ h3,.champ p{font-size:15px;font-weight:400;line-height:1.5;color:var(--muted);margin:0}
.champ .badge{width:88px;height:88px;font-size:25px}
main .champ .cn{font-size:24px;line-height:32px;font-weight:700;text-decoration:none}main .champ .cn:hover{text-decoration:underline}
.cp{color:var(--amber);font-stretch:75%;font-size:64px;line-height:1;font-variant-numeric:proportional-nums lining-nums}
.lim{margin:24px 0 0;padding-top:16px;border-top:1px solid var(--line)}
.lim p{margin:0 0 4px;color:var(--ink2)}
.mv{list-style:none;padding:0;max-width:none;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 32px}
.mv li{display:grid;grid-template-columns:auto minmax(0,1fr) auto;grid-template-areas:"b n p" "b n d";align-items:center;gap:0 12px;padding:12px 0;border-top:1px solid var(--line)}
.mv .badge{grid-area:b}.mv .nm{grid-area:n;justify-self:start;font-size:17px;font-weight:600}
.mv-p,.mv-d{text-align:right;white-space:nowrap}
.mv-p{grid-area:p;font-size:18px}.mv-d{grid-area:d;color:var(--muted);font-size:15px;line-height:1.5}
@media (min-width:760px){
.e .rds{grid-template-columns:minmax(0,1fr) minmax(0,1fr) minmax(164px,1.5fr)}
.e .rd{grid-row:1}.e .rd:nth-child(1){grid-column:3}.e .rd:nth-child(2){grid-column:2}.e .rd:nth-child(3){grid-column:1}
.e .rd:not(:last-child) li::after{right:auto;left:calc(-1*var(--g));border:2px solid var(--line2);border-right:0}
}
@media (max-width:1180px){
.bkt{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-areas:"c c" "w e";gap:28px}
.champ{display:grid;grid-template-columns:auto auto auto;grid-template-areas:"b l p" "b n p" "b s p";justify-content:start;gap:0 16px;text-align:left}
.champ .badge{grid-area:b;width:64px;height:64px;font-size:19px}.champ h3{grid-area:l}.champ .cn{grid-area:n}.champ p{grid-area:s}
.cp{grid-area:p;font-size:52px}
}
@media (max-width:1000px){
main .rd+.rd a.sl,main .ou a.sl{display:grid;grid-template-columns:auto minmax(0,1fr);grid-template-areas:"n n" "b p";gap:0 6px;align-content:center}
.rd+.rd .badge,.ou .badge{width:22px;height:22px;font-size:9px}
.ou b{margin:0}
main .ou a.sl{height:56px}
.mv{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media (max-width:759px){
.bkt{grid-template-columns:minmax(0,1fr);grid-template-areas:"c" "w" "e";gap:32px}
.champ{grid-template-columns:auto minmax(0,1fr) auto;justify-content:stretch}
.mv{grid-template-columns:minmax(0,1fr)}
}
@media (max-width:400px){.bkt{--g:10px}.rd+.rd b{font-size:18px}}
@media (max-width:350px){
.rds{grid-template-columns:minmax(130px,1.5fr) minmax(0,1fr) minmax(0,1fr)}
.rd:first-child .badge{display:none}.rd h4{min-height:88px}
.champ{gap:0 10px}.champ .badge{width:44px;height:44px;font-size:14px}.cp{font-size:40px}
}
"""

# play-in (/play-in/): two opening games per conference, lines to the seed a win leads to, one line down for the loser
CSS += """
.pi-2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:40px 56px;margin:28px 0 8px}
.pi-2 h2{margin:0 0 12px;font-size:22px}
.pi-g{display:grid;grid-template-columns:minmax(0,1.5fr) 56px minmax(0,1fr);row-gap:28px}
.pi-g>.a{grid-row:1}.pi-g>.b{grid-row:2}
.pi-b{grid-column:1;border:1px solid var(--line2);border-radius:14px;background:var(--tile);padding:12px 16px 6px}
.pi-b p{margin:0;color:var(--muted);font-size:15px}
.pi-t{display:flex;align-items:center;gap:10px;min-height:56px}.pi-t+.pi-t{border-top:1px solid var(--line)}
.pi-n{width:1.2em;color:var(--muted)}
.pi-w{display:flex;flex-direction:column;line-height:1.3}.pi-w .n{color:var(--muted);font-size:15px}
main .pi-w .nm{font-weight:600;font-size:17px;line-height:24px;text-decoration:none}main .pi-w .nm:hover{text-decoration:underline}
.pi-t b{margin-left:auto;font-stretch:75%;font-size:28px;white-space:nowrap}.pi-t b.end{font-size:18px}
.pi-o{grid-column:3;align-self:center;padding-left:14px}
.pi-o b{display:block;font-size:22px}.pi-o span{display:block;color:var(--ink2);font-size:15px;line-height:1.5}
.pi-l{grid-column:2;align-self:center;height:2px;background:var(--ink)}
.pi-d{grid-column:2;grid-row:1/3;justify-self:center;width:2px;margin:80px 0;background:var(--line2)}
.pi-k{grid-column:2;align-self:center;margin:-30px 0 0;padding-left:4px;font-size:15px;color:var(--ink2)}
.pi-k.d{grid-row:1/3;justify-self:center;margin:0;padding:2px 0;background:var(--bg);color:var(--muted)}
.pi-r{max-width:44em;padding-left:1.4em}.pi-r li{margin:0 0 8px}
@media (max-width:1040px){.pi-2{grid-template-columns:minmax(0,1fr)}}
@media (max-width:700px){
.pi-g{grid-template-columns:minmax(0,1.9fr) 30px minmax(0,1fr)}
.pi-b{padding:10px 10px 4px}.pi-t{gap:7px}.pi-t b{font-size:23px}.pi-t b.end{font-size:16px}
.pi-n{width:1em}main .pi-w .nm{font-size:16px}.pi-o{padding-left:8px}.pi-o b{font-size:17px}
}
"""

# schedules (/schedule/, /team/x/schedule/): month calendar on wide screens, list on phones; /schedule/ is a list only
CSS += """
.sch-g{display:flex;align-items:center;gap:8px;margin:20px 0 0;font-size:15px;color:var(--ink2)}.sch-g i{width:18px;height:18px;border-radius:5px;background:var(--line2)}
.sch-m h2{margin:36px 0 8px}.sch-m .meta{margin:-6px 0 10px}
.sch-wk,.sch-c{list-style:none;margin:0;padding:0;max-width:none;display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:6px}
.sch-wk{color:var(--muted);font-size:15px;text-align:center;margin-bottom:4px}
.sch-c li{position:relative;min-height:128px;border-radius:12px;border:1px solid var(--line);display:flex;flex-direction:column}
.sch-c li.o{border:0}
.sch-c .cd{position:absolute;left:10px;top:8px;font-size:16px;line-height:24px;color:var(--muted)}
.sch-c .g{flex:1;border-radius:11px;padding:34px 10px 8px;display:flex;flex-direction:column}
.sch-c .ha{position:absolute;right:10px;top:8px;font-size:15px;line-height:24px;color:var(--muted)}
.sch-c .h{background:var(--line2)}.sch-c .h .ha,.sch-c .h .sch-k{color:var(--ink)}
.sch-w{display:flex;flex-wrap:wrap;align-items:center;gap:0 6px;margin-bottom:auto}
.sch-w .badge{width:32px;height:32px;font-size:11px}.sch-w .nm{font-size:15px;font-weight:600;line-height:24px}
main .sch-w a,main .sch-o a{text-decoration:none}main .sch-w a:hover,main .sch-o a:hover{text-decoration:underline}
.sch-k{font-size:16px;line-height:1.35;color:var(--ink2)}
.sch-c .g>b{font-size:24px;line-height:1.15;font-stretch:75%}.sch-c .g>b.wl{font-size:17px}
.sch-c .lo>b,.sch-c .lo .sch-k{color:var(--muted)}.sch-c .h.lo>b,.sch-c .h.lo .sch-k{color:var(--ink2)}
.sch-c .nx{outline:3px solid var(--ink)}
.sch-l{list-style:none;margin:0;padding:0;max-width:none;display:none}.sch-l.all{display:block}
.sch-l li{display:grid;grid-template-columns:54px 50px auto minmax(0,1fr) auto;align-items:center;gap:8px;min-height:60px;padding:0 8px;border-top:1px solid var(--line)}
.sch-l.all li{grid-template-columns:60px auto minmax(0,1fr) auto;gap:14px}
.sch-l li.sep{display:block;min-height:0;padding:20px 8px 6px;border:0;color:var(--muted);font-size:15px}
.sch-l li.nx{background:var(--ink);color:var(--bg);border-radius:14px;min-height:72px}.sch-l li.nx .sch-d span,.sch-l li.nx .sch-o span{color:var(--bg)}
.sch-d{display:flex;flex-direction:column;line-height:1.3}.sch-d b{font-size:19px;font-stretch:80%}.sch-d span,.sch-o span,.sch-s{color:var(--muted);font-size:15px}
.sch-t{font-size:17px;font-stretch:85%}.sch-l.all .sch-t{font-size:20px}
.sch-o{display:flex;flex-direction:column;line-height:1.4}.sch-o b{font-size:17px}.sch-o a{display:inline-block;line-height:24px}
.sch-p{font-size:24px;font-stretch:75%}.sch-r{font-size:16px;white-space:nowrap}.sch-r.lo{color:var(--muted);font-weight:400}
.sch-b{display:flex;gap:4px}
.sch-x{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px 32px}.sch-x h3{margin:0 0 4px;font-size:16px;color:var(--muted)}
.sch-x ul{list-style:none;margin:0;padding:0}main .sch-x a{display:flex;align-items:center;gap:10px;min-height:44px;font-size:17px;text-decoration:none}main .sch-x a:hover{text-decoration:underline}
.sch-x .badge{width:30px;height:30px;font-size:11px}
@media (max-width:759px){
.sch-wk,.sch-c,.sch-g{display:none}.sch-l{display:block}
.sch-x{grid-template-columns:repeat(2,minmax(0,1fr));gap:20px 12px}
.sch-l.all li{grid-template-columns:48px auto minmax(0,1fr) auto;gap:8px}.sch-l.all .sch-t{font-size:17px}.sch-b .badge{width:28px;height:28px;font-size:10px}
}
"""

# streaks (/streaks/): one bar per team from a shared axis, wins to the right, losses to the left (owner's pick)
CSS += """
.stk{list-style:none;margin:28px 0 0;padding:0;max-width:none}
.stk li{display:grid;grid-template-columns:150px minmax(0,1fr);gap:12px;align-items:center;min-height:40px}
main .stk .nm{display:flex;align-items:center;gap:10px;min-height:40px;font-size:17px;text-decoration:none}main .stk .nm:hover{text-decoration:underline}
.stk .badge{width:30px;height:30px;font-size:11px}
.stk-x{position:relative;height:40px;margin:0 84px}
.stk-x::before{content:"";position:absolute;left:50%;top:0;bottom:0;width:1px;background:var(--line2)}
.stk-x i{position:absolute;top:8px;bottom:8px;border-radius:4px}
.stk .w i{left:50%;background:var(--ink)}.stk .l i{right:50%;background:var(--rest)}
.stk-x em{position:absolute;top:0;line-height:40px;padding:0 10px;font-style:normal;font-size:16px;white-space:nowrap}.stk .l em{color:var(--ink2)}
@media (max-width:700px){
.stk li{grid-template-columns:98px minmax(0,1fr);gap:0}main .stk .nm{gap:6px;font-size:15px;white-space:nowrap}
.stk .badge{width:28px;height:28px;font-size:10px}.stk-x{margin:0 54px 0 50px}.stk-x em{padding:0 6px;font-size:15px}
}
"""

# overrated records (/overrated/): per team a hollow dot (expected wins) joined to a solid one (actual wins)
CSS += """
.ovr-k{display:flex;flex-wrap:wrap;gap:6px 24px;margin:26px 0 8px;font-size:15px;color:var(--ink2);max-width:none}.ovr-k span{display:flex;align-items:center;gap:8px}
.ovr-k i,.ovr-t .ac,.ovr-t .ex{display:block;flex:none;width:14px;height:14px;border-radius:50%}
.ovr-k .ac,.ovr-t .ac{background:var(--ink)}.ovr-k .ex,.ovr-t .ex{border:2px solid var(--muted);background:var(--bg)}
.ovr{list-style:none;margin:0 0 20px;padding:0;max-width:none}
.ovr li{display:grid;grid-template-columns:150px minmax(0,1fr) 56px;gap:14px;align-items:center;min-height:42px;border-top:1px solid var(--line)}
main .ovr .nm{display:flex;align-items:center;gap:10px;min-height:42px;font-size:16px;white-space:nowrap;text-decoration:none}main .ovr .nm:hover{text-decoration:underline}
.ovr .badge{width:28px;height:28px;font-size:10px}
.ovr-t{position:relative;height:42px;margin:0 8px}.ovr-t i{position:absolute;top:50%}
.ovr-t .ac,.ovr-t .ex{transform:translate(-50%,-50%)}
.ovr-t .ln{height:2px;margin-top:-1px;background:var(--rest)}.ovr .big .ln{height:4px;margin-top:-2px;background:var(--ink)}
.ovr .df{text-align:right;font-size:20px;font-stretch:75%;color:var(--muted)}.ovr .big .df{color:var(--ink)}
@media (max-width:600px){.ovr li{grid-template-columns:106px minmax(0,1fr) 46px;gap:4px}main .ovr .nm{gap:6px;font-size:15px}}
"""

# remaining schedule (/hardest/): bars left (harder) or right (easier) of an average schedule
CSS += """
.hrd-k{display:grid;grid-template-columns:1fr 1fr;gap:20px;width:300px;margin:26px 0 8px 206px;max-width:none;font-size:15px;color:var(--ink2)}.hrd-k span:first-child{text-align:right}
.hrd{list-style:none;margin:0 0 14px;padding:0;max-width:none}
.hrd li{display:grid;grid-template-columns:28px 150px 300px 56px minmax(0,1fr);gap:14px;align-items:center;min-height:42px;border-top:1px solid var(--line);color:var(--muted)}
.hrd .rk{text-align:right}main .hrd .nm{display:flex;align-items:center;gap:10px;min-height:42px;color:var(--ink);font-size:16px;white-space:nowrap;text-decoration:none}main .hrd .nm:hover{text-decoration:underline}
.hrd .badge{width:28px;height:28px;font-size:10px}
.hrd-t{position:relative;height:42px}.hrd-t:before{content:"";position:absolute;left:50%;top:0;bottom:0;width:1px;background:var(--line2)}
.hrd-t i{position:absolute;top:14px;height:14px;background:var(--rest)}.hrd .hard .hrd-t i{background:var(--ink)}
.hrd .df{text-align:right;font-size:20px;font-stretch:75%}.hrd .hard .df,.hrd .easy .df{color:var(--ink)}
.hrd .x{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;text-align:right;font-size:15px;white-space:nowrap}
@media (max-width:860px){.hrd li{grid-template-columns:22px 104px minmax(0,1fr) 46px;gap:0 8px;padding-bottom:8px}main .hrd .nm{gap:6px;font-size:15px}.hrd .x{grid-column:1/-1;grid-template-columns:auto auto auto;justify-content:space-between;text-align:left}
.hrd-k{width:auto;margin:26px 54px 8px 142px}}
"""

# English pages (/en/): practice button under the game, playoff odds table
CSS += """
main .gs-b{padding:10px 20px;border:1px solid var(--line2);border-radius:999px;background:var(--tile);color:var(--ink);font-family:inherit;font-size:16px;font-weight:600;line-height:1.4;cursor:pointer}.gs-b:hover{border-color:var(--ink)}
.en-o{min-width:0;margin:22px 0 12px}.en-o th,.en-o td{padding:0 10px;height:44px;text-align:right;border-top:1px solid var(--line);white-space:nowrap}.en-o thead th{height:auto;padding:8px 10px;border:0;color:var(--muted);font-size:15px;font-weight:600;white-space:normal}
.en-o th:first-child{padding-left:0;text-align:left}.en-o td{font-size:18px;color:var(--ink2)}.en-o td b{color:var(--ink)}.en-o .nm{display:flex;align-items:center;gap:10px;font-size:16px}.en-o .badge{width:28px;height:28px;font-size:10px}
@media (max-width:600px){.en-o .fi{display:none}.en-o th,.en-o td{padding:0 4px}.en-o thead th{padding:8px 4px}.en-o .nm{gap:6px;font-size:15px}.en-o td{font-size:17px}}
"""

# hint under a finished game on phones (home_tip.py)
CSS += """
main .hs-tip{display:grid;gap:8px;justify-items:start;margin:18px 0;padding:16px 18px;border:1px solid var(--line2);border-radius:18px}main .hs-tip p{margin:0}main .hs-tip button{margin:4px 0 0}
"""

# the ?stats=off / ?stats=on confirmation (seo.ga_snippet)
CSS += """
.stats-note{position:fixed;left:16px;right:16px;bottom:16px;z-index:3;max-width:28em;margin:0 auto;padding:12px 18px;border-radius:12px;background:var(--ink);color:var(--bg);font-weight:600;line-height:1.5;text-align:center}
"""

# home page, before the games: today's question as one large card, up to two facts beside it
CSS += """
.hm{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:20px 36px;margin:8px 0 44px}.hm.one{grid-template-columns:minmax(0,1fr)}
main a.hm-g{display:flex;flex-direction:column;align-items:flex-start;gap:10px;padding:24px 28px;border-radius:20px;background:var(--ink);color:var(--bg);text-decoration:none}
.hm-g>span{font-size:15px;color:var(--rest)}.hm-g>b{font-size:26px;line-height:1.35}
.hm-g em{margin-top:auto;padding:9px 20px;border-radius:999px;background:var(--bg);color:var(--ink);font-style:normal;font-size:16px;font-weight:600}
main a.hm-g:hover em{text-decoration:underline}
.hm-f{display:grid}main .hm-f a{display:flex;align-items:center;gap:16px;padding:16px 0;border-top:1px solid var(--line2);color:var(--ink2);font-size:15px;text-decoration:none}main .hm-f a:last-child{border-bottom:1px solid var(--line2)}
.hm-f .badge{width:44px;height:44px;font-size:14px}.hm-f b{display:block;color:var(--ink);font-size:19px;line-height:1.4}main .hm-f a:hover b{text-decoration:underline}
@media (max-width:760px){.hm{grid-template-columns:minmax(0,1fr);gap:12px}main a.hm-g{padding:20px}.hm-g>b{font-size:22px}}
"""

# the way into the streak run game, on both home pages
CSS += """
main a.run-in{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 20px;align-items:center;padding:18px 28px;border:1px solid var(--line2);border-radius:20px;background:var(--tile);color:var(--ink);text-decoration:none}.hm .run-in{grid-column:1/-1}
.run-in b{font-size:22px;line-height:1.35}.run-in span{color:var(--ink2);font-size:16px;line-height:1.5}
.run-in em{grid-column:2;grid-row:1/3;padding:9px 20px;border-radius:999px;background:var(--ink);color:var(--bg);font-style:normal;font-size:16px;font-weight:600;white-space:nowrap}
main a.run-in:hover em{text-decoration:underline}
@media (max-width:600px){main a.run-in{padding:16px 20px;gap:2px 14px}.run-in b{font-size:20px}.run-in em{padding:9px 16px}}
"""

# guess the team (/guess/): clue list, team buttons, result panel
CSS += """
.gs{max-width:760px}.gs p{max-width:none}.gs [hidden]{display:none}
#gs-clues,#gs-fin{scroll-margin-top:16px}
.gs-c{list-style:none;margin:20px 0 0;padding:0;max-width:none;display:grid;gap:8px}
.gs-c li{display:grid;grid-template-columns:22px minmax(0,1fr);gap:12px;align-items:center;min-height:60px;padding:10px 18px;border:1px solid var(--line2);border-radius:12px;font-size:19px;line-height:1.5}
.gs-c li>span{color:var(--muted);font-size:17px}
.gs-c li.new{background:var(--ink);color:var(--bg);font-weight:600}.gs-c li.new>span{color:var(--rest)}
.gs-c li.off{border-style:dashed;color:var(--muted);font-size:16px}
.gs-o{padding-left:22px}
.gs-w{display:inline-grid;grid-template-columns:repeat(10,16px);gap:4px;height:30px;margin-left:14px;vertical-align:middle}
.gs-w i{height:13px;border-radius:3px;background:currentColor}.gs-w .l{align-self:end;opacity:.45}
.gs-s{display:inline-block;width:64px;height:30px;margin-left:14px;border-radius:8px;border:1px solid var(--rest);vertical-align:middle}
.gs-m{display:block;width:min(100%,340px);height:auto;margin:8px 0 2px}.gs-m path{fill:var(--rest)}.gs-m circle{fill:var(--ink);stroke:var(--bg);stroke-width:7}
.gs-l{margin:14px 0 0;font-size:17px}
#gs-pick h2{font-size:17px;margin:22px 0 8px;color:var(--ink2)}
.gs-p{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px}
.gs-p button{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;min-height:76px;padding:8px 2px;border:1px solid var(--line2);border-radius:12px;background:var(--tile);color:var(--ink);font-family:inherit;font-size:15px;font-weight:600;line-height:1.2;cursor:pointer}
.gs-p button:hover{border-color:var(--ink)}.gs-p button:disabled{opacity:.3;cursor:default}
.gs-p .badge{width:32px;height:32px;font-size:11px}
.gs-f{margin:20px 0 0;padding:24px 28px;border-radius:20px;background:var(--ink);color:var(--bg)}
.gs-f:focus{outline:none}.gs-f h2{margin:0 0 6px;font-size:28px}.gs-f p{margin:0 0 16px}
main .gs-f button,main .gs-f a{display:inline-block;margin:0 10px 8px 0;padding:10px 18px;border:1px solid var(--bg);border-radius:999px;font-family:inherit;font-size:16px;font-weight:600;line-height:1.4;text-decoration:none;cursor:pointer}
main .gs-f button{background:var(--bg);color:var(--ink)}main .gs-f a{color:var(--bg)}
@media (max-width:600px){.gs-c li{padding:10px 14px;font-size:17px}.gs-w,.gs-s{display:grid;margin:8px 0 2px}.gs-p{gap:6px}.gs-f{padding:20px}}
"""

# home page: the game most worth watching, both teams face to face, with the record card as a strip below
CSS += """
.nb{white-space:nowrap}
.when{font-size:18px;color:var(--ink2);margin:0}
.strip{margin-top:16px}
.strip .rec .meta{margin:0;padding:0}
@media (min-width:701px){
.strip .rec{display:grid;grid-template-columns:auto auto minmax(0,1fr);grid-template-areas:"l n t" "m n r";column-gap:48px;row-gap:2px;padding:22px 32px}
.strip .lab{grid-area:l;align-self:end;font-size:17px;font-weight:600}.strip .rec .meta{grid-area:m;align-self:start}
.strip .rec-n{grid-area:n;margin:0;align-self:center;flex-wrap:nowrap}.strip .rec-n .big{font-size:60px}
.strip .rec .track{grid-area:t;margin:0 0 8px;align-self:end}.strip .rate{grid-area:r;align-self:start}
}
@media (max-width:900px) and (min-width:701px){.strip .rec{column-gap:28px;padding:20px 24px}}
@media (max-width:700px){.strip .rec .meta{padding-top:8px}.when{font-size:17px}}
.duel{display:grid;gap:0 32px;background:var(--tile);border:1px solid var(--line);border-radius:20px;padding:36px 40px 22px;margin-top:28px}
.duel{grid-template-columns:repeat(12,minmax(0,1fr));grid-template-areas:"a a a a c c c c h h h h" "x x x x x x y y y y y y" "f f f f f f f f f f f f"}
.d-t{display:flex;align-items:center;gap:20px}.d-t.a{grid-area:a}.d-t.h{grid-area:h;flex-direction:row-reverse;text-align:right}
.duel .badge{width:88px;height:88px;font-size:26px}
.d-n{margin:0;font-size:clamp(26px,3vw,40px);font-weight:700;line-height:1.2}.d-n .sd{display:block;margin-top:4px}
.d-c{grid-area:c}
.d-k{margin:0;text-align:center;color:var(--muted);font-size:15px}
.d-p{display:flex;justify-content:space-between;margin:0;max-width:none}
.d-p b{font-stretch:75%;font-size:clamp(56px,6.4vw,88px);line-height:1;font-weight:700;letter-spacing:-.01em}
.d-p .lo{color:var(--muted)}
.duel .track{height:8px;gap:4px;margin:16px 0 0}
.d-e{padding-top:22px;margin-top:32px;border-top:1px solid var(--line)}
.d-e.a{grid-area:x;padding-right:32px}.d-e.h{grid-area:y;padding-left:32px;border-left:1px solid var(--line)}
.d-now{margin:0 0 14px;font-size:17px;color:var(--ink2);max-width:none}
.d-wl{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 20px;margin:0;max-width:none}
.d-wl dt{font-size:17px;font-weight:600;color:var(--ink);line-height:1.4}
.d-wl dd{font-stretch:75%;font-size:64px;font-weight:700;line-height:1.05}
.d-wl .lo dt,.d-wl .lo dd{color:var(--muted)}
.d-flat{margin:0;font-size:22px;font-weight:600}
.duel.flat{grid-template-areas:"a a a a c c c c h h h h" "f f f f f f f f f f f f"}
.d-f{grid-area:f;display:flex;flex-wrap:wrap;justify-content:space-between;gap:2px 24px;margin:26px 0 0;padding-top:14px;border-top:1px solid var(--line);max-width:none;color:var(--muted);font-size:15px}
.d-f a{color:var(--ink2)}
@media (max-width:900px){
.duel.flat{grid-template-areas:"a h" "c c" "f f"}
.duel{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-areas:"a h" "c c" "x y" "f f";gap:0;padding:22px 20px 16px;margin-top:20px}
.d-t,.d-t.h{flex-direction:column;align-items:flex-start;gap:10px}.d-t.h{align-items:flex-end}
.duel .badge{width:56px;height:56px;font-size:17px}
.d-c{margin-top:14px}.d-k{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.d-p b{font-size:64px}
.d-e{margin-top:22px;padding-top:16px}.d-e.a{padding-right:14px}.d-e.h{padding-left:14px}
.d-now{font-size:15px;line-height:1.55;min-height:3.1em}
.d-wl{gap:0 10px}.d-wl dt{font-size:15px}.d-wl dd{font-size:34px}
.d-flat{font-size:17px}
}
"""

# team page: the answer, the conference ladder with the cut line (this team is the inverted rung), the facts
CSS += """
.to-h{display:flex;align-items:center;gap:16px;margin:0 0 28px}
.to-h .badge{width:52px;height:52px;font-size:16px}
.to-h h1{margin:0;font-size:clamp(24px,3vw,32px)}
.ans{font-size:clamp(32px,4vw,48px);line-height:1.25;font-weight:700;margin:0;text-wrap:balance}
.hg{font-stretch:75%;font-weight:700;line-height:.95;font-variant-numeric:proportional-nums lining-nums;margin:0}
.cap{font-size:17px;line-height:1.6;color:var(--ink2);margin:0}
.fs{display:grid;gap:0 32px;margin:0}
.fs>div{border-top:1px solid var(--line2);padding:16px 0 18px}
.fs p{margin:0;max-width:none}
.fs .k{font-size:15px;color:var(--muted)}
.fs .v{font-size:21px;line-height:1.45;font-weight:600}
.fs .s{font-size:16px;line-height:1.6;color:var(--ink2)}
.tlim{font-size:15px;color:var(--muted);margin:16px 0 0;max-width:none}
.to{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);grid-template-areas:"a l" "f l";grid-template-rows:auto 1fr;gap:32px 72px;align-items:start}
.to-a{grid-area:a}.to-f{grid-area:f}.to-l{grid-area:l}
.to-a .hg{font-size:168px;margin:12px 0 14px}
.to-l h2{margin:0 0 2px;font-size:22px}
.to-l .cap{font-size:16px;color:var(--muted);margin:0 0 14px}
.lad-r{font-size:15px;line-height:1.6;color:var(--muted);margin:0;padding:8px 14px}
.lad{list-style:none;margin:0;padding:0;max-width:none}
.lad li{position:relative;display:grid;grid-template-columns:1.6em auto minmax(0,1fr) auto;align-items:center;gap:12px;min-height:50px;padding:0 14px;border:solid var(--line2);border-width:0 3px 1px}
.lad li.in{border-left-color:var(--ink2);border-right-color:var(--ink2)}
.lad .r{font-size:18px;color:var(--muted);text-align:right}
.lad .w{display:flex;flex-wrap:wrap;align-items:baseline;gap:0 12px;font-size:18px;font-weight:600;line-height:1.35}
.lad .w a{text-decoration:none}
.lad li:hover a{text-decoration:underline}
.lad .rl::after{border-radius:8px}
.lad .tg{font-size:15px;font-weight:400;color:var(--ink2)}
.lad .p{font-size:22px;font-weight:600;color:var(--ink2)}
.lad li.me{margin:0 -10px;min-height:72px;padding:0 21px;border:0;border-radius:14px;background:var(--ink);color:var(--bg)}
.lad .me .r,.lad .me .p{color:var(--bg)}
.lad .me .w{font-size:26px;font-weight:700}
.lad .me .p{font-size:42px;font-weight:700}
.lad .me .badge{width:40px;height:40px;font-size:13px}
.lad li.ct{display:flex;flex-wrap:wrap;justify-content:space-between;gap:0 16px;margin:0 -10px;min-height:44px;padding:8px 21px;border:0;border-top:4px solid var(--ink);font-size:16px;line-height:1.5}
.lad .ct b{font-weight:700}
@media (max-width:1040px){
.to{grid-template-columns:minmax(0,1fr);grid-template-areas:"a" "l" "f"}
}
@media (max-width:700px){
.to-h{gap:10px;margin-bottom:20px}.to-h h1{font-size:22px}.to-h .badge{width:44px;height:44px;font-size:14px}
.to-a .hg{font-size:128px;margin:8px 0 12px}
.lad li{min-height:44px;gap:10px;padding:0 10px}
.lad li.me{margin:0 -8px;padding:0 15px;min-height:64px}
.lad li.ct{margin:0 -8px;padding:8px 15px}
.lad .me .w{font-size:23px}.lad .me .p{font-size:36px}
}
"""

# phones: the two games keep the question and the first buttons on the first screen (unopened clues share one row
# as numbered boxes; their text stays for screen readers), and English team names get room
CSS += """
@media (max-width:600px){
.gs-c{display:flex;flex-wrap:wrap}.gs-c li{flex:1 0 100%}
.gs-c li.off{flex:1 1 0;display:flex;justify-content:center;min-height:36px;padding:4px}
.gs-c li.off>div{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.gs-c li:not(.off):not(.new){min-height:0;padding:7px 14px;font-size:16px}
#gs-pick h2{margin:16px 0 10px}
.gs-p{gap:4px}.gs-p button{padding:8px 0}
html[lang=en] #gs-pick{margin:0 -4px}
html[lang=en] .gs-p{grid-template-columns:repeat(4,minmax(0,1fr));gap:4px}
html[lang=en] .gs-p button{padding:8px 0;font-stretch:75%}
}
@media (max-width:860px){
html[lang=en] .hrd li{grid-template-columns:22px 120px minmax(0,1fr) 46px}
html[lang=en] .hrd .nm b{font-stretch:75%}
html[lang=en] .hrd-k{margin:26px 0 8px 104px}
}
"""

HEADER_NAV = [("/", "首頁"), ("/daily/", "每日紀錄"), ("/schedule/", "賽程"), ("/guess/", "猜球隊"), ("/standings/", "排行"), ("/record/", "戰績"),
              ("/playoffs/", "季後賽"), ("/#teams", "球隊"), ("/methodology/", "預測方法")]
OPTIONAL_NAV = ("/daily/", "/schedule/", "/guess/", "/standings/", "/record/", "/playoffs/")     # shown only when the page exists
BAND_END = "<!--band-end-->"


def team_name(abbr: str) -> str:
    return TEAM_NAME_CH[require_abbr(abbr)]


def team_label(abbr: str) -> str:
    a = require_abbr(abbr)
    return f"{esc(TEAM_NAME_CH[a])}<span class=\"ab\"> {esc(a)}</span>"


def team_link(abbr: str) -> str:
    a = require_abbr(abbr)
    return f'<a href="/team/{a.lower()}/">{esc(TEAM_NAME_CH[a])}</a>'


def brand_lockup() -> str:
    """Wordmark from SITE_NAME: a leading Latin run (e.g. "NBA") in Archivo 700, the rest in the CJK stack."""
    name = site.SITE_NAME
    m = re.match(r"^([A-Za-z0-9]+)(.+)$", name)
    if not m:
        return f'<span class="bz">{esc(name)}</span>'
    return f'<span class="bn">{esc(m.group(1))}</span><span class="bz">{esc(m.group(2))}</span>'


def breadcrumb(*items) -> str:
    """One-line text breadcrumb. items: (label, href or None); the last item is the current page."""
    out = []
    for i, (label, href) in enumerate(items):
        if href:
            out.append(f'<a href="{href}">{esc(label)}</a>')
        else:
            out.append(f'<span aria-current="page">{esc(label)}</span>')
    return f'<nav class="crumb" aria-label="麵包屑">{" / ".join(out)}</nav>'


def _header_nav(has_daily: bool = True, data_pages: frozenset = frozenset()):
    have = set(data_pages) | ({"/daily/"} if has_daily else set())
    return [x for x in HEADER_NAV if x[0] not in OPTIONAL_NAV or x[0] in have]


def _nav(items, current_path: str) -> str:
    def mark(p: str) -> str:
        if p == current_path:
            return ' aria-current="page"'
        # a page inside a section (e.g. one day under /daily/) marks the section
        return ' aria-current="true"' if p == "/daily/" and current_path.startswith("/daily/") else ""
    return "".join(f'<li><a href="{p}"{mark(p)}>{esc(t)}</a></li>' for p, t in items)


def footer_html(updated_at: Optional[dt.datetime], now_utc: Optional[dt.datetime], has_daily: bool = True,
                data_pages: frozenset = frozenset()) -> str:
    """Site footer, the same on every page: brand + promise, link columns, the four warnings (plain list),
    disclaimer and copyright. The year comes from now_utc in Taipei time; the data time is the real one."""
    stamp = (f'<p>資料更新<br><span class="n">{esc(fmt_taipei_stamp(updated_at))}</span>（台北）</p>'
             if updated_at else "")
    year = f'<p class="ft-copy">© <span class="n">{taipei(now_utc).year}</span> {esc(site.SITE_NAME)}</p>' \
        if now_utc else ""
    site_li = "".join(f'<li><a href="{p}">{esc("今日預測" if p == "/" else t)}</a></li>'
                      for p, t in _header_nav(has_daily, data_pages) + [("/play-in/", "附加賽"), ("/streaks/", "連勝連敗")]
                      + ([("/overrated/", "戰績被高估")] if "/overrated/" in data_pages else [])
                      + ([("/hardest/", "賽程難度")] if "/hardest/" in data_pages else [])
                      + ([("/en/", "English")] if "/en/" in data_pages else []))
    warns = "".join(f"<li>{esc(w)}</li>" for w in site.WARNINGS)
    return (
        '<footer class="site-foot"><div class="wrap">'
        '<div class="ft-hero"><a class="ft-brand" href="/"><span class="mark" aria-hidden="true"></span>'
        f'{brand_lockup()}</a>'
        '<p class="ft-promise">每場都在開賽前寫下，賽後照實對答案</p>'
        '<p class="ft-desc">每天公布 NBA 每場比賽的勝率與預估分差，所有預測公開留存。</p></div>'
        '<div class="ft-grid">'
        '<nav class="ft-col" aria-label="網站"><p class="fh">網站</p><ul>'
        f'{site_li}</ul></nav>'
        '<nav class="ft-col" aria-label="關於本站"><p class="fh">關於本站</p><ul>'
        '<li><a href="/about/">關於</a></li><li><a href="/privacy/">隱私權</a></li>'
        '<li><a href="/contact/">聯絡</a></li></ul></nav>'
        f'<div class="ft-col"><p class="fh">資料</p><p>比賽資料來自 balldontlie</p>{stamp}</div></div>'
        f'<section class="ft-know" aria-label="使用前請先知道"><p class="fh">使用前請先知道</p><ul>{warns}</ul></section>'
        f'<div class="ft-legal"><p>{esc(site.FOOTER_DISCLAIMER)}</p>{year}</div>'
        '</div></footer>')


def document(head_html: str, body: str, current_path: str, updated_at: Optional[dt.datetime] = None,
             now_utc: Optional[dt.datetime] = None, has_daily: bool = True,
             data_pages: frozenset = frozenset()) -> str:
    # a body may open with a full-bleed band (ends at BAND_END); everything after it sits in the wrap
    band, sep, rest = body.partition(BAND_END)
    if not sep:
        band, rest = "", body
    return (
        '<!doctype html>\n<html lang="zh-Hant-TW">\n<head>\n' + head_html +
        f"\n<style>{CSS}</style>\n</head>\n<body>\n"
        '<a class="skip" href="#main">跳到主要內容</a>\n'
        f'<header class="top"><div class="wrap"><a class="brand" href="/"><span class="mark" aria-hidden="true"></span>{brand_lockup()}</a>'
        f'<nav aria-label="主選單"><ul>{_nav(_header_nav(has_daily, data_pages), current_path)}</ul></nav></div></header>\n'
        f'<main id="main">{band}<div class="wrap">\n{rest}\n</div></main>\n'
        f'{footer_html(updated_at, now_utc, has_daily, data_pages)}\n</body>\n</html>\n')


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


def margin_text(m: float, home: str, away: str) -> str:
    """Predicted margin in words: "塞爾提克贏 16.6 分"; "勢均力敵" when it is under 0.05."""
    if abs(m) < 0.05:
        return "勢均力敵"
    return f"{team_name(home if m > 0 else away)}贏 {abs(m):.1f} 分"


def margin_html(m: float, home: str, away: str) -> str:
    """margin_text with the number in its own span (the one amber number on a tile)."""
    if abs(m) < 0.05:
        return "勢均力敵"
    return f'{esc(team_name(home if m > 0 else away))}贏 <span class="amt n">{abs(m):.1f}</span> 分'


def split_pct(p_home: float) -> tuple:
    ph = max(0, min(100, int(round(p_home * 100))))
    return ph, 100 - ph


def coin_flip(p_home: float) -> bool:
    """A coin flip: within 3 percentage points of 50%."""
    return round(abs(p_home - 0.5) * 100, 6) < 3


def track_html(p_home: float, away: str, home: str, top: bool = False) -> str:
    """The signature: a full-width split bar. Favoured segment ink (signal for the top game), underdog a light
    neutral, a 50% tick above the bar. Coin flips: both segments neutral."""
    ph, pa = split_pct(p_home)
    even = coin_flip(p_home)
    ca = "fav" if (not even and pa > ph) else "dog"
    ch = "fav" if (not even and ph > pa) else "dog"
    label = f"{away}勝率 {pa}%，{home}勝率 {ph}%" + ("，勢均力敵" if even else "")
    return (f'<div class="track{" top" if top and not even else ""}" role="img" aria-label="{esc(label)}">'
            f'<i class="{ca}" style="width:{pa}%"></i><i class="{ch}" style="width:{ph}%"></i><s></s></div>')


def badge_html(abbr: str) -> str:
    bg, fg = badge_colors(abbr)
    return f'<span class="badge" style="background:{bg};color:{fg}" aria-hidden="true">{esc(abbr)}</span>'


def _team(abbr: str, name: str, pct: Optional[int], home: bool, cls: str, link: Optional[str] = None,
          label: str = "") -> str:
    nm = esc(name)
    if link:
        nm = f'<a class="rl" href="{link}" aria-label="{esc(label)}">{nm}</a>'
    who = (f'<span class="who"><span class="nm">{nm}</span>'
           f'<span class="sd">{"主場" if home else "客場"}</span></span>')
    b = f'<b class="pc">{pct}%</b>' if pct is not None else ""
    return f'<div class="team {"h" if home else "a"}{" " + cls if cls else ""}">{badge_html(abbr)}{who}{b}</div>'


def game_row(home: str, away: str, *, p_home: Optional[float] = None, pred_margin: float = 0.0,
             time_txt: Optional[str] = None, link: Optional[str] = None,
             score: Optional[str] = None, verdict: Optional[bool] = None, state: str = "",
             note: str = "", facts: Sequence[str] = (), big: bool = False) -> str:
    """One game as a tile: time / away row, home row (badge, name, win %) / split bar / margin or
    score + verdict / facts. big = the large tile of a game page. p_home None = no prediction shown (the bar is replaced by `note`)."""
    ha, aa = require_abbr(home), require_abbr(away)
    hn, an = team_name(ha), team_name(aa)
    label = f"{an} 對 {hn}：賽前預測與結果"
    has_p = p_home is not None
    ph, pa = split_pct(p_home) if has_p else (None, None)
    even = has_p and coin_flip(p_home)
    a_cls = "eq" if even else ("dim" if has_p and ph > 50 else "")
    h_cls = "eq" if even else ("dim" if has_p and ph < 50 else "")
    cls = "row" + (" big" if big else "") + (" link" if link else "")
    parts = [f'<article class="{cls}">']
    pre = '<span class="pre">賽前勝率</span>' if has_p and score is not None else ""
    left_top = f'<span class="t">{esc(time_txt)}</span>' if time_txt is not None else ""
    if left_top or pre:
        parts.append(f'<div class="g-top"><span>{left_top}</span>{pre}</div>')
    parts.append('<div class="body"><div class="pair">')
    parts.append(_team(aa, an, pa, False, a_cls, link, label))
    parts.append(_team(ha, hn, ph, True, h_cls))
    parts.append("</div>")
    if has_p:
        parts.append(track_html(p_home, an, hn))
    else:
        parts.append(f'<div class="na">{esc(note)}</div>')
    left = ""
    if score is not None:
        left += f'<span class="score n">{esc(score)}</span>'
    if has_p and score is None:
        left += f'<span class="m">{"勢均力敵" if even else margin_html(pred_margin, ha, aa)}</span>'
    elif state and (score is not None or not has_p):
        left += f'<span class="m">{esc(state)}</span>'
    right = f'<span class="verdict">{"猜中" if verdict else "猜錯"}</span>' if verdict is not None else ""
    if left or right:
        parts.append(f'<div class="line"><span>{left}</span>{right}</div>')
    if facts:
        parts.append(f'<p class="ctx">賽前背景：{esc("；".join(facts))}</p>')
    parts.append("</div></article>")
    return "".join(parts)


def note_list(notes: List[Tuple[str, str]], cls: str = "") -> str:
    """A list of short notes, each a bold figure plus one sentence: [("88%", "…")]. Both parts are escaped.
    cls "h" lays the notes out in three columns on wide screens. Empty list -> ""."""
    if not notes:
        return ""
    items = "".join(f'<li><b class="fig n">{esc(f)}</b><p>{esc(t)}</p></li>' for f, t in notes)
    return f'<ul class="notes{" " + esc(cls) if cls else ""}">{items}</ul>'


def table(headers: Sequence[str], rows: Iterable[Sequence[str]], num_cols: Sequence[int] = (),
          wrap: str = "") -> str:
    """Cells are already-safe HTML; headers are escaped here."""
    n = ' class="n"'
    th = "".join(f'<th scope="col"{n if i in num_cols else ""}>{esc(h)}</th>' for i, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(f'<td{n if i in num_cols else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>"
        for r in rows)
    return f'<div class="scroll{" " + wrap if wrap else ""}"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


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
