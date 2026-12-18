"""Inline SVG map of the 30 home cities plus the team panel and the phone list. Pure strings: no DB, no network.

Geometry is fixed data: a coarse outline of the contiguous US (lon/lat), the Canada border hints, an Albers
equal-area projection and the final badge centres (BADGE_POS, hand-spread from the city points so no two badges
touch; a leader line joins an offset badge to its city dot). The build is deterministic and does no layout work.
Team keys go through jobs.teams.require_abbr; badge colours come from teams_style.badge_colors.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

from jobs.teams import TEAM_NAME_CH, require_abbr

from webui.public.render import badge_html, esc
from webui.public.team_meta import LAYOUT, TEAM_META
from webui.public.teams_style import badge_colors

R = 22                      # badge radius in viewBox units
RING = R + 5                # focus / selected ring radius
MIN_GAP = 9                 # minimum clear space between two badges (units)

US = [(-124.7,48.4),(-123.2,48.2),(-122.8,49.0),(-95.15,49.0),(-95.15,49.38),(-94.8,49.3),(-94.6,48.72),(-93.5,48.55),
(-92.0,48.3),(-90.8,48.2),(-89.6,48.0),(-91.0,47.2),(-92.1,46.75),(-90.4,46.6),(-89.0,46.9),(-88.4,47.4),(-87.7,47.4),
(-87.6,46.9),(-86.5,46.5),(-85.0,46.75),(-84.5,46.5),(-84.1,46.2),(-84.7,45.95),(-85.6,46.05),(-86.6,45.9),(-87.0,45.7),
(-87.6,45.1),(-87.9,44.6),(-87.6,44.3),(-87.7,43.6),(-87.9,43.0),(-87.8,42.3),(-87.6,41.85),(-87.3,41.62),(-86.6,41.85),
(-86.3,42.4),(-86.2,42.9),(-86.5,43.7),(-86.2,44.5),(-85.6,45.05),(-85.2,45.4),(-84.9,45.78),(-84.2,45.6),(-83.4,45.05),
(-83.3,44.3),(-83.9,43.95),(-83.5,43.75),(-82.9,44.05),(-82.5,43.6),(-82.4,43.0),(-82.5,42.6),(-83.1,42.2),(-83.5,41.73),
(-82.7,41.45),(-81.7,41.5),(-80.5,41.95),(-79.8,42.25),(-78.9,42.85),(-79.05,43.25),(-78.0,43.35),(-77.0,43.28),
(-76.4,43.5),(-76.25,44.1),(-75.3,44.8),(-74.7,45.0),(-71.5,45.0),(-71.1,45.3),(-70.8,45.4),(-70.3,45.9),(-70.0,46.7),
(-69.2,47.45),(-68.3,47.35),(-67.8,47.07),(-67.8,45.7),(-67.4,45.2),(-67.0,44.8),(-68.0,44.4),(-69.0,44.05),(-70.2,43.65),
(-70.6,43.1),(-70.8,42.7),(-71.0,42.35),(-70.6,42.0),(-70.0,42.05),(-69.95,41.7),(-70.6,41.55),(-71.2,41.45),(-72.0,41.3),
(-73.0,41.15),(-73.7,40.9),(-74.0,40.6),(-74.0,40.3),(-74.1,39.75),(-74.9,38.93),(-75.1,38.8),(-75.05,38.4),(-75.6,37.6),
(-75.95,37.1),(-76.0,36.9),(-75.6,35.9),(-75.5,35.2),(-76.5,34.7),(-77.9,33.85),(-79.0,33.3),(-79.9,32.7),(-81.0,32.0),
(-81.4,30.7),(-81.4,30.3),(-80.6,28.4),(-80.0,26.7),(-80.15,25.8),(-80.4,25.2),(-81.1,25.15),(-81.8,26.1),(-82.6,27.5),
(-82.8,28.2),(-82.7,29.0),(-83.6,29.6),(-84.0,30.05),(-85.3,29.7),(-86.5,30.4),(-87.3,30.3),(-88.0,30.4),(-89.4,30.3),
(-89.6,30.05),(-89.2,29.3),(-89.8,29.05),(-90.5,29.1),(-91.5,29.5),(-92.5,29.6),(-93.8,29.7),(-94.8,29.3),(-95.9,28.6),
(-97.3,27.7),(-97.4,26.8),(-97.2,25.95),(-98.2,26.1),(-99.5,27.5),(-100.3,28.3),(-100.9,29.4),(-101.4,29.8),(-102.4,29.8),
(-103.1,29.0),(-104.4,29.6),(-104.9,30.6),(-106.5,31.8),(-108.2,31.8),(-108.2,31.33),(-111.1,31.33),(-114.8,32.5),
(-114.7,32.72),(-117.1,32.55),(-117.3,33.1),(-118.0,33.7),(-118.5,34.0),(-119.2,34.15),(-120.6,34.55),(-120.9,35.4),
(-121.9,36.3),(-121.9,36.6),(-122.4,37.2),(-122.5,37.8),(-123.0,38.0),(-123.7,38.9),(-124.4,40.4),(-124.1,41.0),
(-124.2,42.0),(-124.5,42.8),(-124.1,43.7),(-123.9,45.5),(-124.0,46.3),(-124.1,47.0),(-124.6,47.9)]
# Canada border hint: continues past the lakes up the St Lawrence (light dashed) — just the border lines
CAN = [[(-95.15,49.0),(-102,49.0),(-110,49.0),(-118,49.0),(-122.8,49.0)],
       [(-84.5,46.5),(-83.6,46.1),(-82.4,45.3),(-82.1,43.6)], # through Lake Huron (water border)
       [(-82.5,42.6),(-82.7,42.0),(-81.2,42.3),(-79.8,42.6),(-79.05,43.25)],
       [(-79.05,43.25),(-78.0,43.6),(-76.8,43.62),(-76.3,44.1)]]

LL = {"ATL":(33.75,-84.39),"BOS":(42.36,-71.06),"BKN":(40.68,-73.97),"CHA":(35.23,-80.84),"CHI":(41.88,-87.63),
"CLE":(41.50,-81.69),"DAL":(32.78,-96.80),"DEN":(39.74,-104.99),"DET":(42.33,-83.05),"GSW":(37.77,-122.39),
"HOU":(29.76,-95.37),"IND":(39.77,-86.16),"LAC":(33.95,-118.34),"LAL":(34.04,-118.27),"MEM":(35.15,-90.05),
"MIA":(25.78,-80.19),"MIL":(43.04,-87.92),"MIN":(44.98,-93.27),"NOP":(29.95,-90.07),"NYK":(40.75,-73.99),
"OKC":(35.47,-97.52),"ORL":(28.54,-81.38),"PHI":(39.95,-75.17),"PHX":(33.45,-112.07),"POR":(45.52,-122.68),
"SAC":(38.58,-121.49),"SAS":(29.42,-98.49),"TOR":(43.65,-79.38),"UTA":(40.76,-111.89),"WAS":(38.90,-77.04)}


BADGE_POS: Dict[str, Tuple[float, float]] = {'ATL': (708.7, 439.3), 'BKN': (936.6, 282.5), 'BOS': (948.7, 173.9), 'CHA': (804.0, 375.4), 'CHI': (621.5, 275.8), 'CLE': (753.7, 260.5), 'DAL': (501.1, 458.0), 'DEN': (357.8, 304.6), 'DET': (697.0, 217.3), 'GSW': (30.2, 286.7), 'HOU': (530.1, 555.5), 'IND': (670.4, 324.5), 'LAC': (112.4, 424.0), 'LAL': (100.2, 362.3), 'MEM': (623.2, 403.6), 'MIA': (844.4, 605.2), 'MIL': (628.5, 206.3), 'MIN': (552.9, 193.9), 'NOP': (638.1, 549.7), 'NYK': (918.3, 231.7), 'OKC': (478.7, 399.5), 'ORL': (821.3, 526.7), 'PHI': (892.3, 313.4), 'PHX': (215.1, 428.1), 'POR': (99.4, 124.5), 'SAC': (90.1, 249.4), 'SAS': (431.7, 556.4), 'TOR': (769.1, 165.0), 'UTA': (245.7, 266.8), 'WAS': (863.0, 364.4)}

# ---------------------------------------------------------------- projection (Albers, standard parallels 29.5 / 45.5)
_P1, _P2, _P0, _L0 = (math.radians(x) for x in (29.5, 45.5, 37.5, -96.0))
_N = (math.sin(_P1) + math.sin(_P2)) / 2
_C = math.cos(_P1) ** 2 + 2 * _N * math.sin(_P1)
_R0 = math.sqrt(_C - 2 * _N * math.sin(_P0)) / _N


def _proj(lon: float, lat: float) -> Tuple[float, float]:
    ph, la = math.radians(lat), math.radians(lon)
    r = math.sqrt(_C - 2 * _N * math.sin(ph)) / _N
    th = _N * (la - _L0)
    return r * math.sin(th), -(_R0 - r * math.cos(th))


_PTS = [_proj(*p) for p in US]
_MINX, _MAXX = min(p[0] for p in _PTS), max(p[0] for p in _PTS)
_MINY, _MAXY = min(p[1] for p in _PTS), max(p[1] for p in _PTS)
W, PAD = 1000, 40
_K = (W - 2 * PAD) / (_MAXX - _MINX)
H = round((_MAXY - _MINY) * _K + 2 * PAD + 20)


def to_xy(lon: float, lat: float) -> Tuple[float, float]:
    x, y = _proj(lon, lat)
    return (x - _MINX) * _K + PAD, (y - _MINY) * _K + PAD + 10


def _path(poly, close: bool = True) -> str:
    s = "M" + " L".join("%.1f %.1f" % to_xy(*q) for q in poly)
    return s + ("Z" if close else "")


CITY_XY: Dict[str, Tuple[float, float]] = {t: to_xy(lon, lat) for t, (lat, lon) in LL.items()}


# ---------------------------------------------------------------- per-team panel data
@dataclass(frozen=True)
class TeamInfo:
    abbr: str
    wins: int
    losses: int
    next_text: str                  # e.g. "12/18（五）09:00（台北）客場對鵜鶘" or "今明兩天沒有比賽"
    p_pct: Optional[int] = None     # this team's pre-game win % for that game, when a prediction exists


def _info_attrs(i: TeamInfo) -> str:
    a = require_abbr(i.abbr)
    conf, div, city = TEAM_META[a]
    bg, fg = badge_colors(a)
    name = TEAM_NAME_CH[a]
    attrs = {
        "data-t": a, "data-name": name, "data-conf": conf, "data-div": div, "data-city": city,
        "data-rec": f"{i.wins} 勝 {i.losses} 敗", "data-next": i.next_text,
        "data-p": "" if i.p_pct is None else f"{i.p_pct}%", "data-bg": bg, "data-fg": fg,
        "data-href": f"/team/{a.lower()}/",
    }
    return " ".join(f'{k}="{esc(v)}"' for k, v in attrs.items())


def _badge_a(i: TeamInfo, on: bool) -> str:
    a = require_abbr(i.abbr)
    bx, by = BADGE_POS[a]
    bg, fg = badge_colors(a)
    return (f'<a class="mb{" on" if on else ""}" href="/team/{a.lower()}/" '
            f'aria-label="{esc(TEAM_NAME_CH[a])}（{esc(TEAM_META[a][2])}）" {_info_attrs(i)}>'
            f'<circle class="ring" cx="{bx:.1f}" cy="{by:.1f}" r="{RING}"/>'
            f'<circle class="dot" cx="{bx:.1f}" cy="{by:.1f}" r="{R}" fill="{bg}"/>'
            f'<text class="badge-t" x="{bx:.1f}" y="{by + 5:.1f}" fill="{fg}">{a}</text></a>')


def map_svg(infos: Dict[str, TeamInfo], default: str) -> str:
    out = [f'<svg class="usmap" viewBox="0 0 {W} {H}" role="group" '
           f'aria-label="美國與加拿大多倫多地圖，30 支球隊依主場城市排列">',
           f'<path class="land" d="{_path(US)}"/>']
    out += [f'<path class="border" d="{_path(c, False)}"/>' for c in CAN]
    x, y = to_xy(-80.6, 47.6)
    out.append(f'<text class="mlab" x="{x:.0f}" y="{y:.0f}">加拿大</text>')
    lines, cities, dots, badges = [], [], [], []
    for a in sorted(BADGE_POS, key=lambda t: CITY_XY[t][1]):
        hx, hy = CITY_XY[a]
        bx, by = BADGE_POS[a]
        if math.hypot(bx - hx, by - hy) > R * 0.7:
            lines.append(f'<line x1="{hx:.1f}" y1="{hy:.1f}" x2="{bx:.1f}" y2="{by:.1f}"/>')
        cities.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="3.5"/>')
        bg, _fg = badge_colors(a)
        dots.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="11" fill="{bg}"/>')
        badges.append(_badge_a(infos[a], a == default))
    out.append(f'<g class="ld">{"".join(lines)}</g><g class="ct">{"".join(cities)}</g>')
    out.append(f'<g class="dk">{"".join(badges)}</g>')
    out.append(f'<g class="ph" aria-hidden="true">{"".join(dots)}</g></svg>')
    return "".join(out)


def panel_html(i: TeamInfo) -> str:
    a = require_abbr(i.abbr)
    conf, div, city = TEAM_META[a]
    bg, fg = badge_colors(a)
    name = esc(TEAM_NAME_CH[a])
    return (
        '<aside class="tpanel" id="tpanel" aria-live="polite" aria-label="選取的球隊">'
        '<p class="tp-k">目前選取</p>'
        f'<div class="tp-head"><span class="tp-badge" data-f="badge" style="background:{bg};color:{fg}" '
        f'aria-hidden="true">{a}</span><div><p class="tp-name" data-f="name">{name}</p>'
        f'<p class="tp-sub"><span data-f="conf">{esc(conf)}</span><span data-f="div">{esc(div)}</span></p></div></div>'
        '<dl class="tp-dl">'
        f'<div><dt>主場城市</dt><dd data-f="city">{esc(city)}</dd></div>'
        f'<div><dt>本季戰績</dt><dd class="n" data-f="rec">{i.wins} 勝 {i.losses} 敗</dd></div>'
        f'<div><dt>下一場</dt><dd data-f="next">{esc(i.next_text)}</dd></div>'
        f'<div data-row="p"{"" if i.p_pct is not None else " hidden"}><dt>賽前勝率</dt>'
        f'<dd class="n tp-big" data-f="p">{"" if i.p_pct is None else f"{i.p_pct}%"}</dd></div></dl>'
        f'<a class="tp-link" data-f="link" href="/team/{a.lower()}/">看<span data-f="ln">{name}</span>的賽程與預測</a>'
        '<p class="tp-note">滑過或用 Tab 選到地圖上的球隊，這裡就換成那一隊。</p></aside>')


def phone_list() -> str:
    out = ['<div class="tl" aria-label="依分區排列的球隊">']
    for conf, divs in LAYOUT:
        out.append(f'<div class="conf"><h3>{esc(conf)}</h3>')
        for dn, ts in divs:
            out.append(f'<h4>{esc(dn)}</h4><ul>')
            for t in ts:
                out.append(f'<li><a href="/team/{t.lower()}/">{badge_html(t)}<span>{esc(TEAM_NAME_CH[t])}</span></a></li>')
            out.append("</ul>")
        out.append("</div>")
    out.append("</div>")
    return "".join(out)


# Swaps the panel on hover / focus from the data-* attributes of the badge (textContent only: no HTML is built).
SCRIPT = (
    '<script id="map-js">(function(){var p=document.getElementById("tpanel");if(!p)return;'
    'var f=function(k){return p.querySelector("[data-f="+k+"]")};'
    'var bs=document.querySelectorAll(".usmap .mb");'
    'function show(a){var d=a.dataset;var b=f("badge");b.textContent=d.t;b.style.background=d.bg;b.style.color=d.fg;'
    'f("name").textContent=d.name;f("conf").textContent=d.conf;f("div").textContent=d.div;f("city").textContent=d.city;'
    'f("rec").textContent=d.rec;f("next").textContent=d.next;f("p").textContent=d.p;'
    'p.querySelector("[data-row=p]").hidden=!d.p;f("ln").textContent=d.name;f("link").href=d.href;'
    'for(var i=0;i<bs.length;i++)bs[i].classList.toggle("on",bs[i]===a);}'
    'for(var i=0;i<bs.length;i++){(function(a){a.addEventListener("mouseenter",function(){show(a)});'
    'a.addEventListener("focus",function(){show(a)});})(bs[i]);}})();</script>')


def teams_section(infos: Dict[str, TeamInfo], default: str) -> str:
    """The home-page team block (id="teams"). `infos` must hold all 30 canonical teams."""
    default = require_abbr(default)
    if set(infos) != set(BADGE_POS):
        raise ValueError("team map needs exactly the 30 canonical teams")
    return (
        '<section id="teams"><h2>球隊</h2>'
        '<p class="meta">30 隊依主場城市放在地圖上，擠在一起的球隊用細線拉開。點球隊看賽程與預測。</p>'
        f'<div class="mapcard"><div class="mapbox">{map_svg(infos, default)}</div>{panel_html(infos[default])}</div>'
        f'{phone_list()}{SCRIPT}</section>')
