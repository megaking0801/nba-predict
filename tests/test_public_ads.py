"""AdSense: ads.txt is always served; the ad script and the privacy text switch together with site.ADS_LIVE."""
from __future__ import annotations

import pytest

from tests import public_fakes as F
from webui.public import build, pages, seo, site

SRC = "pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-7894988609961216"


def _privacy():
    return next(p for p in pages.static_pages() if p.path == "/privacy/")


def _build(tmp_path):
    out = tmp_path / "site_public"
    build.build(F.scenario("sc").run, out, F.NOW)
    return out, [f.read_text(encoding="utf-8") for f in out.rglob("*.html")]


def test_off_serves_ads_txt_but_no_ad_script(tmp_path, monkeypatch):
    monkeypatch.setattr(site, "ADS_LIVE", False)
    out, htmls = _build(tmp_path)
    assert (out / "ads.txt").read_text(encoding="utf-8") == \
        "google.com, pub-7894988609961216, DIRECT, f08c47fec0942fa0\n"
    assert not any("googlesyndication" in t for t in htmls)
    assert "不放廣告" in _privacy().body and "AdSense" not in _privacy().body


def test_live_puts_one_script_on_every_page_and_updates_privacy(tmp_path, monkeypatch):
    monkeypatch.setattr(site, "ADS_LIVE", True)
    _, htmls = _build(tmp_path)
    assert htmls and all(t.split("</head>")[0].count(SRC) == 1 for t in htmls)
    p = _privacy()
    assert "不放廣告" not in p.body and "AdSense" in p.description
    for needle in ("Google AdSense", "第三方廠商", "cookie", "myadcenter.google.com", "aboutads.info", "_ga"):
        assert needle in p.body, needle
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    with pytest.raises(ValueError):
        pages.static_pages()


@pytest.mark.parametrize("bad", ["ca-pub-7894988609961216", "pub-123", 'pub-7894988609961216"><script>'])
def test_publisher_id_format_validated(monkeypatch, bad):
    monkeypatch.setattr(site, "ADSENSE_PUBLISHER_ID", bad)
    with pytest.raises(ValueError):
        seo.ads_txt()
