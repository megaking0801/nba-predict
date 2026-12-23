"""Header / footer navigation: fixed order, items only when their page exists, aria-current per section."""
from __future__ import annotations

import re

import pytest

from tests import public_fakes as F
from tests.test_public_render import make
from webui.public import render, site

ORDER = ["/", "/daily/", "/schedule/", "/standings/", "/record/", "/playoffs/", "/#teams", "/methodology/"]
LABELS = ["首頁", "每日紀錄", "賽程", "排行", "戰績", "季後賽", "球隊", "預測方法"]


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")


def _hdr(s, path):
    return re.search(r"<header.*?</header>", s.page(path), re.S).group(0)


def _ftr(s, path):
    return re.search(r"<footer.*?</footer>", s.page(path), re.S).group(0)


def test_full_nav_order_and_labels(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    for path in ("/", "/standings/", "/record/", "/playoffs/", "/methodology/", "/about/"):
        h = _hdr(s, path)
        assert re.findall(r'<a href="([^"]+)"', h)== ORDER, path
        assert re.findall(r'<li><a href="[^"]+"[^>]*>([^<]+)</a>', h) == LABELS, path
    f = _ftr(s, "/")
    col = re.search(r'aria-label="網站".*?</ul>', f, re.S).group(0)
    assert re.findall(r'href="([^"]+)"', col) == ORDER + ["/play-in/", "/streaks/"]


@pytest.mark.parametrize("path,label", [("/standings/", "排行"), ("/record/", "戰績"), ("/playoffs/", "季後賽")])
def test_aria_current_per_section(tmp_path, path, label):
    s = make(F.scenario("sc"), tmp_path)
    h = _hdr(s, path)
    assert h.count("aria-current") == 1
    assert re.search(rf'<a href="{path}" aria-current="page">{label}</a>', h)


def test_items_only_when_page_exists(tmp_path):
    s = make(F.scenario("none", with_live=False), tmp_path)          # no model: no record page
    h = _hdr(s, "/")
    assert 'href="/record/"' not in h and 'href="/record/"' not in _ftr(s, "/")
    assert 'href="/standings/"' in h and 'href="/playoffs/"' in h
    db = F.scenario("sc")
    db.games = [g for g in db.games if g["status"] == "final" and not g["score_suspect"]]   # nothing left to play
    s2 = make(db, tmp_path, name="site2")
    assert 'href="/playoffs/"' not in _hdr(s2, "/") and 'href="/playoffs/"' not in _ftr(s2, "/")
    assert 'href="/standings/"' in _hdr(s2, "/")


def test_document_without_data_pages_keeps_old_nav():
    html = render.document("", "<p>x</p>", "/", None, None, True)
    h = re.search(r"<header.*?</header>", html, re.S).group(0)
    assert re.findall(r'<li><a href="([^"]+)"', h) == ["/", "/daily/", "/#teams", "/methodology/"]


def test_nav_tap_targets_and_wrap_css():
    css = render.CSS
    assert "nav a{display:inline-block;padding:4px 14px;line-height:24px" in css      # >= 32px tall
    assert "header nav a{padding:4px 10px}" in css or "header nav a{padding:4px 9px}" in css


def test_home_entry_links(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    body = re.search(r"<main.*?</main>", s.page("/"), re.S).group(0)
    for href in ("/record/", "/standings/", "/playoffs/", "/play-in/", "/streaks/"):
        assert f'href="{href}"' in body, href
