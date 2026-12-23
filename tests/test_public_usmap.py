"""Home-page team map, team panel, phone list and the site footer (fake data, no DB, no network)."""
from __future__ import annotations

import html as htmllib
import math
import re

import pytest

from jobs.teams import CANONICAL_ABBRS, TEAM_NAME_CH, TEAMS
from tests import public_fakes as F
from tests.test_public_render import make
from webui.public import render, site, usmap
from webui.public.stats import team_record
from webui.public.team_meta import LAYOUT, TEAM_META


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")


def _home(tmp_path, mode="sc"):
    s = make(F.scenario(mode, with_live=mode != "none"), tmp_path)
    return s, s.page("/")


def _teams(h):
    return re.search(r'<section id="teams">.*?</section>', h, re.S).group(0)


# ---------------------------------------------------------------- constants
def test_team_meta_keys_match_jobs_teams():
    assert set(TEAM_META) == set(CANONICAL_ABBRS) == set(usmap.BADGE_POS) == set(usmap.CITY_XY)
    for a, (conf, div, city) in TEAM_META.items():
        assert conf == {"East": "東區", "West": "西區"}[TEAMS[a][3]] and div and city
    assert sorted(t for _, ds in LAYOUT for _, ts in ds for t in ts) == sorted(CANONICAL_ABBRS)
    assert all(len(ts) == 5 for _, ds in LAYOUT for _, ts in ds)


# ---------------------------------------------------------------- map
def test_map_has_30_valid_links_with_chinese_names(tmp_path):
    _, h = _home(tmp_path)
    svg = re.search(r"<svg class=\"usmap\".*?</svg>", _teams(h), re.S).group(0)
    links = re.findall(r'<a class="mb[^"]*" href="([^"]+)" aria-label="([^"]+)"', svg)
    assert len(links) == 30
    assert {href for href, _ in links} == {f"/team/{a.lower()}/" for a in CANONICAL_ABBRS}
    for href, label in links:
        abbr = href.split("/")[2].upper()
        assert htmllib.unescape(label).startswith(TEAM_NAME_CH[abbr])
    assert "加拿大" in svg and 'stroke-dasharray' not in svg            # dash lives in CSS
    assert ".usmap .border" in render.CSS and "stroke-dasharray" in render.CSS


def _dots(h):
    svg = re.search(r"<svg class=\"usmap\".*?</svg>", h, re.S).group(0)
    vb = [float(x) for x in re.search(r'viewBox="([^"]+)"', svg).group(1).split()]
    dots = [(float(x), float(y), float(r)) for x, y, r in
            re.findall(r'<circle class="dot" cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"', svg)]
    return vb, dots, svg


def test_map_badges_do_not_overlap_and_stay_inside_viewbox(tmp_path):
    _, h = _home(tmp_path)
    vb, dots, svg = _dots(h)
    assert len(dots) == 30 and vb[:2] == [0, 0]
    for i, (x1, y1, r1) in enumerate(dots):
        assert r1 + 5 <= x1 <= vb[2] - r1 - 5 and r1 + 5 <= y1 <= vb[3] - r1 - 5      # incl. the focus ring
        for x2, y2, r2 in dots[i + 1:]:
            assert math.hypot(x1 - x2, y1 - y2) >= r1 + r2 + usmap.MIN_GAP
    nums = [float(n) for n in re.findall(r'(?:cx|cy|x|y|x1|y1|x2|y2)="(-?[\d.]+)"', svg)]
    assert all(-1 <= n <= max(vb[2], vb[3]) + 1 for n in nums)
    path = re.search(r'class="land" d="([^"]+)"', svg).group(1)
    pts = [float(n) for n in re.findall(r"-?[\d.]+", path)]
    assert all(0 <= n <= vb[2] for n in pts[0::2]) and all(0 <= n <= vb[3] for n in pts[1::2])


def test_map_is_deterministic():
    infos = {a: usmap.TeamInfo(a, 1, 2, "x") for a in CANONICAL_ABBRS}
    assert usmap.teams_section(infos, "BOS") == usmap.teams_section(infos, "BOS")


def test_map_rejects_non_canonical_team():
    infos = {a: usmap.TeamInfo(a, 0, 0, "x") for a in CANONICAL_ABBRS}
    with pytest.raises(ValueError):
        usmap.teams_section({**infos, "NY": infos["NYK"]}, "BOS")
    with pytest.raises(ValueError):
        usmap.teams_section(infos, "NY")


def test_data_attributes_are_escaped():
    infos = {a: usmap.TeamInfo(a, 0, 0, "x") for a in CANONICAL_ABBRS}
    infos["BOS"] = usmap.TeamInfo("BOS", 0, 0, '"><img src=x onerror=alert(1)>')
    out = usmap.teams_section(infos, "BOS")
    assert "<img" not in out and "&quot;&gt;&lt;img" in out


# ---------------------------------------------------------------- panel
def test_panel_default_team_and_record_match_team_record(tmp_path):
    db = F.scenario("sc")
    s, h = _home(tmp_path)
    panel = re.search(r'<aside class="tpanel".*?</aside>', h, re.S).group(0)
    # the fake data's top game is CHI @ NYK (NYK favoured): the panel opens on NYK
    assert 'data-f="name">尼克<' in panel and "東區" in panel and "大西洋組" in panel and "紐約" in panel
    from webui.public import queries, build
    from tests.test_public_render import NOW
    v = build.load_view(db.run, NOW)
    w, l = team_record(v.all_final, "NYK", v.current_season)
    assert f'data-f="rec">{w} 勝 {l} 敗<' in panel
    assert 'href="/team/nyk/"' in panel and "看<span data-f=\"ln\">尼克</span>的賽程與預測" in panel
    on = re.findall(r'<a class="mb on" href="([^"]+)"', h)
    assert on == ["/team/nyk/"]
    # next game with Taipei time and a pre-game win % (NYK plays at home, 62%)
    assert "（台北）" in re.search(r'data-f="next">([^<]*)<', panel).group(1)
    assert 'data-f="p">62%<' in panel


def test_panel_omits_win_percent_without_prediction_and_defaults_to_first_team(tmp_path):
    _, h = _home(tmp_path, "none")
    panel = re.search(r'<aside class="tpanel".*?</aside>', h, re.S).group(0)
    assert 'data-row="p" hidden' in panel and 'data-f="p"></dd>' in panel
    assert 'data-f="name">老鷹<' in panel                     # ATL: alphabetical first, no top game
    assert not re.search(r"\bnull\b|undefined|NaN|—", panel)


def test_without_script_every_badge_links_and_phone_list_has_30(tmp_path):
    _, h = _home(tmp_path)
    t = _teams(h)
    lst = re.search(r'<div class="tl".*?</ul></div></div>', t, re.S).group(0)
    assert len(re.findall(r'<li><a href="/team/[a-z]{3}/"', lst)) == 30
    assert "東區" in lst and "西區" in lst and "大西洋組" in lst and "西南組" in lst
    assert t.count('<script id="map-js">') == 1
    assert "min-height:44px" in render.CSS


# ---------------------------------------------------------------- footer
def test_footer_on_every_page(tmp_path, monkeypatch):
    s, _ = _home(tmp_path)
    assert s.htmls
    for name, text in s.htmls.items():
        m = re.search(r"<footer.*?</footer>", text, re.S)
        assert m, name
        f = m.group(0)
        assert text.count("<footer") == 1
        for w in site.WARNINGS:
            assert w in f, (name, w)
        assert "每場都在開賽前寫下，賽後照實對答案" in f and "<ol" not in f and "border-left" not in f
        assert site.FOOTER_DISCLAIMER in f and "© <span class=\"n\">2026</span> NBA勝負預報" in f
        assert "比賽資料來自 balldontlie" in f and "資料更新" in f and "2026-12-16 22:30" in f
        for href in ("/", "/#teams", "/methodology/", "/about/", "/privacy/", "/contact/"):
            assert f'href="{href}"' in f
        assert "<li>" in f and f.count("<li>") == 10 + 3 + 2


def test_footer_year_comes_from_now_in_taipei():
    import datetime as dt
    ts = dt.datetime(2026, 12, 31, 17, 0, tzinfo=dt.timezone.utc)          # Taipei: 2027-01-01 01:00
    assert '<span class="n">2027</span>' in render.footer_html(None, ts)
    assert "資料更新" not in render.footer_html(None, ts)                    # no time known: no claim


def test_warnings_not_repeated_in_page_bodies(tmp_path):
    s, _ = _home(tmp_path)
    for path in ("/", "/methodology/", "/game/9003-chi-nyk/", "/about/"):
        body = re.sub(r"<footer.*?</footer>", "", s.page(path), flags=re.S)
        for w in site.WARNINGS:
            assert w not in body, (path, w)
