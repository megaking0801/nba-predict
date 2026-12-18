from webui.public import seo, site


def test_head_has_og_image_and_twitter_card():
    h = seo.head(seo.Page("/x/", "t", "d", "<p>b</p>"))
    assert f'content="{site.SITE_URL}/static/og.png"' in h
    assert 'name="twitter:card" content="summary_large_image"' in h
    assert 'og:image:width" content="1200"' in h


def test_breadcrumb_ld_matches_visible_crumbs():
    p = seo.Page("/game/1-lal-bos/", "t", "d", "", crumbs=[("首頁", "/"), ("比賽", None)])
    ld = seo.breadcrumb_ld(p)
    assert ld["@type"] == "BreadcrumbList"
    assert [i["name"] for i in ld["itemListElement"]] == ["首頁", "比賽"]
    assert ld["itemListElement"][-1]["item"] == site.SITE_URL + "/game/1-lal-bos/"


def test_head_emits_each_jsonld_dict():
    h = seo.head(seo.Page("/", "t", "d", "", jsonld=[{"@type": "WebSite"}, {"@type": "Organization"}]))
    assert h.count('type="application/ld+json"') == 2


def test_site_ld_names_brand():
    web, org = seo.site_ld()
    assert web["@type"] == "WebSite" and web["name"] == site.SITE_NAME and web["url"] == site.SITE_URL + "/"
    assert org["@type"] == "Organization" and org["logo"] == site.SITE_URL + site.OG_IMAGE


# ---------------------------------------------------------------- A2: page-level fixes
import datetime as dt  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

from tests import public_fakes as F  # noqa: E402
from webui.public import build  # noqa: E402


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    """Same as test_public_render.py: check the bare site without GA/GSC snippets."""
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")


class _Built:
    def __init__(self, out: Path):
        self.out = out
        self.files = {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8")
                      for p in out.rglob("*") if p.is_file() and p.suffix not in (".woff2", ".png")}

    def page(self, path: str) -> str:
        if path == "/":
            return self.files["index.html"]
        return self.files[path.strip("/") + "/index.html"]


def make(db, tmp_path, name="site_public") -> _Built:
    out = tmp_path / name
    build.build(db.run, out, F.NOW)
    return _Built(out)


def test_every_sitemap_url_has_lastmod(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    xml = s.files["sitemap.xml"]
    assert xml.count("<loc>") == xml.count("<lastmod>") > 0


def test_game_page_hides_status_raw_and_links_teams(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    html = s.page("/game/9001-lal-bos/")
    assert "狀態備註" not in html
    ld = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html)]
    ev = next(x for x in ld if x["@type"] == "SportsEvent")
    assert ev["homeTeam"]["url"].endswith("/team/bos/") and ev["url"].endswith("/game/9001-lal-bos/")
    assert any(x["@type"] == "BreadcrumbList" for x in ld)


def test_home_title_has_no_day_word(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    t = re.search(r"<title>(.*?)</title>", s.page("/")).group(1)
    assert "今日" not in t and "明天" not in t


def test_about_is_substantive(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    html = s.page("/about/")
    main = re.search(r"<main.*?</main>", html, re.S).group(0)
    text = re.sub(r"<[^>]+>", "", main)
    cjk = sum(1 for c in text if "一" <= c <= "鿿")
    assert 400 <= cjk <= 600, cjk
    assert "更正" in text and "balldontlie" in text
    assert not [w for w in site.FORBIDDEN_COPY if w in text]
