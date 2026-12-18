"""Prediction record page (/record/): totals, months and calibration bins share one counting rule."""
from __future__ import annotations

import datetime as dt
import re

import pytest

from tests import public_fakes as F
from webui.public import build, pages, record_page, site, stats


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")


def _pages(db):
    v = build.load_view(db.run, F.NOW)
    return v, {p.path: p for p in pages.build_pages(v)}


def _text(html):
    return re.sub(r"<[^>]+>", "", html)


def test_headline_totals_equal_home_record():
    db = F.scenario("sc")
    F.many_scored(db, 30)
    v, ps = _pages(db)
    home = stats.record(v.window_games, v.window_live, v.registry.model_name,
                        v.today_et - dt.timedelta(days=site.RECORD_DAYS - 1), v.today_et)
    rec = record_page.season_record(v)
    assert (rec.right, rec.wrong, rec.n_scored) == (home.right, home.wrong, home.n_scored)
    assert home.n_scored >= 30
    body = _text(ps["/record/"].body)
    assert f"本季 {rec.n_scored} 場賽前預測猜中 {rec.right} 場" in body


def test_months_and_bins_sum_to_total():
    db = F.scenario("sc")
    F.many_scored(db, 45, correct_every=4)
    v, _ = _pages(db)
    rec = record_page.season_record(v)
    months = record_page.monthly(v)
    assert sum(m.n for _, m in months) == rec.n_scored
    assert sum(m.right for _, m in months) == rec.right
    bins = record_page.calibration(v)
    assert [b.label for b in bins] == ["50–60%", "60–70%", "70–80%", "80% 以上"]
    assert sum(b.n for b in bins) == rec.n_scored
    assert sum(b.right for b in bins) == rec.right


def test_bin_edges_use_favourite_probability():
    assert record_page.bin_index(0.5) == 0 and record_page.bin_index(0.5999) == 0
    assert record_page.bin_index(0.6) == 1 and record_page.bin_index(0.4) == 1      # away favourite at 0.6
    assert record_page.bin_index(0.79) == 2 and record_page.bin_index(0.2) == 3
    assert record_page.bin_index(0.8) == 3 and record_page.bin_index(1.0) == 3


def test_small_cells_show_count_only():
    db = F.scenario("sc")
    F.many_scored(db, 5)                       # far below MIN_SAMPLE_FOR_RATE per cell
    _v, ps = _pages(db)
    body = ps["/record/"].body
    assert "—" in body
    assert f"累積滿 {site.MIN_SAMPLE_FOR_RATE} 場" in _text(body)
    assert "%" not in re.search(r'<table.*?</table>', body.split("每月成績")[1], re.S).group(0)


def test_rates_shown_once_cell_reaches_sample():
    db = F.scenario("sc")
    F.many_scored(db, 60)
    v, ps = _pages(db)
    bins = record_page.calibration(v)
    big = [b for b in bins if b.n >= site.MIN_SAMPLE_FOR_RATE]
    assert big
    assert "猜中率" in _text(ps["/record/"].body)


def test_meta_crumbs_and_links():
    v, ps = _pages(F.scenario("sc"))
    p = ps["/record/"]
    assert p.crumbs == [("首頁", "/"), ("預測戰績", None)]
    assert "%" not in p.description and p.lastmod is not None
    assert 'href="/methodology/"' in p.body
    for path in ("/about/", "/methodology/", "/"):
        assert 'href="/record/"' in ps[path].body, path


def test_backtest_summary_matches_methodology_numbers():
    v, ps = _pages(F.scenario("sc"))
    meth = _text(ps["/methodology/"].body)
    rec = _text(ps["/record/"].body)
    untouched = [r for r in v.bt_rows if r.model_name == "margin_sc" and r.segment == "untouched"]
    hit = stats.metrics(untouched).hit
    assert f"{hit * 100:.1f}%" in rec and f"{hit * 100:.1f}%" in meth


def test_page_omitted_without_model_or_record():
    _v, ps = _pages(F.scenario("none", with_live=False))
    assert "/record/" not in ps
    db = F.scenario("sc", with_live=False)
    _v, ps = _pages(db)
    assert "/record/" not in ps
    assert 'href="/record/"' not in ps["/"].body and 'href="/record/"' not in ps["/about/"].body


def test_elo_mode_page_and_sitemap(tmp_path):
    out = tmp_path / "site_public"
    build.build(F.scenario("elo").run, out, F.NOW)
    assert build.check_site(out) == []
    assert "/record/</loc>" in (out / "sitemap.xml").read_text()
