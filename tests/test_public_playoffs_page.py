"""Playoff / title odds page (/playoffs/): display rules, copy, omission, determinism."""
from __future__ import annotations

import datetime as dt
import re

import pytest

from tests import public_fakes as F
from webui.public import build, pages, playoffs, playoffs_page, site


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")


def _pages(db):
    v = build.load_view(db.run, F.NOW)
    return v, {p.path: p for p in pages.build_pages(v)}


def _text(html):
    return re.sub(r"<[^>]+>", "", html)


@pytest.mark.parametrize("p,want", [
    (0.0, "0%"), (0.0001, "<1%"), (0.00499, "<1%"), (0.005, "1%"), (0.0149, "1%"), (0.015, "2%"),
    (0.5, "50%"), (0.9849, "98%"), (0.9949, "99%"), (0.995, ">99%"), (0.9999, ">99%"), (1.0, "100%"),
])
def test_fmt_odds(p, want):
    assert playoffs_page.fmt_odds(p) == want


def test_page_copy_and_seed_source():
    v, ps = _pages(F.scenario("sc"))
    p = ps["/playoffs/"]
    t = _text(p.body)
    assert "依 Elo 模擬 10,000 次" in t
    d = playoffs_page.schedule_date(v)
    assert f"賽程資料更新：{d.month}/{d.day}" in t
    assert d == dt.date(2026, 12, 16)                    # ET date of the data (fetched 14:30Z)
    assert "隨機浮動" in t and "隨機" in t and "破同分" in t
    assert "球季前段" in t and "實際約 88% 進季後賽" in t   # known early-season limit, stated on the page
    assert "每場比賽頁面" in t                             # separate from the per-game predictions
    assert p.crumbs == [("首頁", "/"), ("季後賽", None)] and p.lastmod == d
    assert "%" not in p.description and p.indexable
    assert 'href="/team/bos/"' in p.body
    assert p.body.count("<table") == 2


def test_page_numbers_match_simulation_with_documented_seed():
    v, ps = _pages(F.scenario("sc"))
    odds = playoffs.simulate(v.season_games, v.all_final, v.current_season,
                             playoffs.ratings_now(v.all_final, season=v.current_season), n=10000, seed=20261216,
                             sigma_full=playoffs.estimate_sigma_full(v.all_final, v.current_season))
    top = max(odds, key=lambda t: odds[t].title)
    body = ps["/playoffs/"].body
    assert playoffs_page.fmt_odds(odds[top].title) in body
    # same data -> byte-identical page
    _v2, ps2 = _pages(F.scenario("sc"))
    assert ps2["/playoffs/"].body == body


def test_omitted_when_no_remaining_regular_season_games():
    db = F.scenario("sc")
    db.games = [g for g in db.games if g["status"] == "final" and not g["score_suspect"]]   # suspect = still to play
    _v, ps = _pages(db)
    assert "/playoffs/" not in ps
    db2 = F.scenario("sc")
    db2.games = [g for g in db2.games if g["status"] == "final"]
    assert "/playoffs/" in _pages(db2)[1]


def test_empty_season_page_is_omitted_or_valid():
    db = F.scenario("none", with_live=False)
    db.games = []
    v, ps = _pages(db)
    assert "/playoffs/" not in ps


def test_none_mode_still_has_page():
    _v, ps = _pages(F.scenario("none", with_live=False))
    assert "/playoffs/" in ps


def test_page_in_sitemap_and_links_ok(tmp_path):
    out = tmp_path / "site_public"
    build.build(F.scenario("sc").run, out, F.NOW)
    assert build.check_site(out) == []
    assert "/playoffs/</loc>" in (out / "sitemap.xml").read_text()


def test_forbidden_words_absent():
    _v, ps = _pages(F.scenario("sc"))
    t = _text(ps["/playoffs/"].body)
    assert not [w for w in site.FORBIDDEN_COPY if w in t]
    assert not [w for w in site.WARNINGS if w in t]
