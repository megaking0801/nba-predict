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
