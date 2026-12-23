"""Daily archive pages (/daily/YYYY-MM-DD/ and /daily/), driven by the fake scenario (no DB)."""
from __future__ import annotations

import datetime as dt
import re

import pytest

from tests import public_fakes as F
from webui.public import build, pages, render, site, stats
from webui.public.daily import daily_path, daily_pages

NOW = F.NOW


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")


def _pages(db):
    v = build.load_view(db.run, NOW)
    return v, {p.path: p for p in pages.build_pages(v)}


def _site(db, tmp_path):
    out = tmp_path / "site_public"
    plist = build.build(db.run, out, NOW)
    return out, {p.path: p for p in plist}


def test_daily_path():
    assert daily_path(dt.date(2026, 12, 16)) == "/daily/2026-12-16/"


def test_daily_page_per_predicted_day():
    _v, ps = _pages(F.scenario("sc"))
    for path in ("/daily/2026-12-16/", "/daily/2026-12-17/", "/daily/2026-12-14/", "/daily/"):
        assert path in ps, path
    p = ps["/daily/2026-12-16/"]
    assert "<h1>12 月 16 日 NBA 勝率預測與結果</h1>" in p.body
    assert p.crumbs == [("首頁", "/"), ("每日紀錄", "/daily/"), ("12/16", None)]
    assert 'class="notes' in p.body
    assert "/daily/2026-12-17/" in p.body and "/daily/2026-12-14/" in p.body   # prev / next day


def test_no_page_for_day_without_predictions():
    _v, ps = _pages(F.scenario("sc"))
    assert "/daily/2026-12-18/" not in ps       # only an ineligible prediction
    assert "/daily/2026-12-11/" not in ps       # final game, no prediction
    assert "/daily/2026-04-02/" not in ps       # previous season
    none_ps = _pages(F.scenario("none", with_live=False))[1]
    assert not [k for k in none_ps if k.startswith("/daily/")]


def test_daily_links_only_existing_game_pages(tmp_path):
    out, ps = _site(F.scenario("sc"), tmp_path)
    assert build.check_site(out) == []
    body = ps["/daily/2026-12-16/"].body
    game_paths = {k for k in ps if k.startswith("/game/")}
    hrefs = set(re.findall(r'href="(/game/[^"]+)"', body))
    assert hrefs and hrefs <= game_paths
    assert f"/game/{F.G_NULL_TIPOFF}-" not in body           # no page for this game
    assert "暴龍" not in body                # no tip-off time: not placed on any day


def test_daily_record_matches_home_rule():
    v, ps = _pages(F.scenario("sc"))
    day = dt.date(2026, 12, 16)
    day_games = [g for g in v.window_games if pages._day(g) == day]
    rec = stats.record(day_games, v.window_live, v.registry.model_name, dt.date.min, dt.date.max)
    assert (rec.right, rec.wrong) == (1, 1)                   # suspect score is not counted
    body = ps[daily_path(day)].body
    assert f"{rec.right}–{rec.wrong}" in body
    assert f"猜中 {rec.right} 場、猜錯 {rec.wrong} 場" in re.sub(r"<[^>]+>", "", body)
    # the cup final day has nothing countable: no record sentence
    assert "賽前預測猜中" not in ps["/daily/2026-12-14/"].body


def test_daily_index_lists_months_newest_first():
    db = F.scenario("sc")
    F.many_scored(db, 3)
    _v, ps = _pages(db)
    idx = ps["/daily/"]
    assert "<h1>每日紀錄</h1>" in idx.body
    assert idx.body.index("2026 年 12 月") < idx.body.index("2026 年 11 月")
    links = re.findall(r'href="(/daily/\d{4}-\d{2}-\d{2}/)"', idx.body)
    assert links == sorted(links, reverse=True) and len(links) == len(set(links))


def test_daily_pages_in_sitemap_with_lastmod(tmp_path):
    out, _ps = _site(F.scenario("sc"), tmp_path)
    sm = (out / "sitemap.xml").read_text(encoding="utf-8")
    base = site.SITE_URL
    assert f"<loc>{base}/daily/2026-12-16/</loc><lastmod>2026-12-16</lastmod>" in sm
    assert f"<loc>{base}/daily/</loc><lastmod>2026-12-17</lastmod>" in sm


def test_home_and_game_link_to_daily():
    v, ps = _pages(F.scenario("sc"))
    assert 'href="/daily/2026-12-16/"' in ps["/"].body and 'href="/daily/"' in ps["/"].body
    gp = next(p for k, p in ps.items() if k.startswith(f"/game/{F.G_FINAL_PRED}-"))
    assert 'href="/daily/2026-12-16/"' in gp.body


def test_note_list_escapes():
    out = render.note_list([("<b>", "x & <i>")])
    assert "&lt;b&gt;" in out and "x &amp; &lt;i&gt;" in out and "<i>" not in out
    assert render.note_list([]) == ""


def test_daily_counts_match_tiles():
    _v, ps = _pages(F.scenario("sc"))
    for path, p in ps.items():
        if not re.fullmatch(r"/daily/\d{4}-\d{2}-\d{2}/", path):
            continue
        tiles = p.body.count('<article class="row')
        assert tiles >= 1
        assert f"這天共 {tiles} 場比賽。" in p.body
        assert f"當日 {tiles} 場" in p.body and f"共 {tiles} 場</p>" in p.body
    # the fixture has a game with no tip-off time on 12-16: it is left off every daily page
    assert "暴龍" not in ps["/daily/2026-12-16/"].body
    assert ps["/daily/2026-12-16/"].body.count('<article class="row') == 4


def test_header_nav_has_daily_in_order_and_marks_section(tmp_path):
    from tests.test_public_render import make
    s = make(F.scenario("sc"), tmp_path)
    for path in ("/", "/methodology/", "/daily/", "/daily/2026-12-16/", "/game/9003-chi-nyk/"):
        h = re.search(r"<header.*?</header>", s.page(path), re.S).group(0)
        assert re.findall(r'<a href="([^"]+)"', h) == ["/", "/daily/", "/schedule/", "/standings/", "/record/", "/playoffs/", "/#teams", "/methodology/"], path
        f = re.search(r"<footer.*?</footer>", s.page(path), re.S).group(0)
        assert 'href="/daily/"' in f
    for path in ("/daily/", "/daily/2026-12-16/"):
        h = re.search(r"<header.*?</header>", s.page(path), re.S).group(0)
        assert re.search(r'<a href="/daily/" aria-current="(page|true)">每日紀錄</a>', h)
        assert h.count("aria-current") == 1
    h = re.search(r"<header.*?</header>", s.page("/methodology/"), re.S).group(0)
    assert 'href="/daily/" aria-current' not in h
