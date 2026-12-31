"""Stage E follow-ups for the public build: --meta-out, _headers, REPEATABLE READ snapshot, GA4 and
Search Console constants (empty = nothing emitted). No DB, no network."""
from __future__ import annotations

import json
import re

import pytest

from tests import public_fakes as F
from webui.public import build, pages, seo, site

GA = "G-ABC123XYZ9"
GSC = "abcDEF0123456789_-abcDEF0123456789abcd"


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    """Each test starts from the "nothing configured" state; tests that need ids set them."""
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")


# ---------------- snapshot ----------------
def test_connect_readonly_uses_repeatable_read_and_sets_it_before_any_query(monkeypatch):
    calls = []

    class Cur:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, sql, params=None): calls.append(("sql", sql))

    class Conn:
        def set_session(self, **kw): calls.append(("session", kw))
        def cursor(self): return Cur()

    monkeypatch.setattr(build, "db_connect", lambda: Conn())
    build.connect_readonly()
    assert calls[0] == ("session", {"isolation_level": "REPEATABLE READ", "readonly": True})
    assert all(k == "sql" for k, _ in calls[1:])


# ---------------- _headers ----------------
def test_headers_file_noindexes_pages_dev_only(tmp_path):
    db = F.scenario()
    build.build(db.run, tmp_path / "site_public", F.NOW)
    text = (tmp_path / "site_public" / "_headers").read_text()
    assert text == seo.headers_txt()
    assert "https://:project.pages.dev/*" in text and "https://:version.:project.pages.dev/*" in text
    assert text.count("X-Robots-Tag: noindex") == 2
    assert "predict.allcorrectlearn.com" not in text           # the production domain is never noindexed
    for line in text.splitlines():
        assert line.startswith(("https://", "/static/*", "  X-Robots-Tag: noindex",
                                "  Cache-Control: public, max-age=31536000, immutable")), line
    assert "/static/*\n  Cache-Control: public, max-age=31536000, immutable" in text


# ---------------- --meta-out ----------------
def test_meta_out_contents(tmp_path, monkeypatch):
    db = F.scenario()
    monkeypatch.setattr(build, "connect_readonly", lambda: type("C", (), {"close": lambda s: None})())
    monkeypatch.setattr(build, "make_run", lambda conn: db.run)
    meta = tmp_path / "build_meta.json"
    rc = build.main(["--out", str(tmp_path / "site_public"), "--meta-out", str(meta),
                     "--now", "2026-12-16T15:00:00+00:00"])
    assert rc == 0
    m = json.loads(meta.read_text())
    assert set(m) == {"data_age_hours", "pages", "indexable", "built_at"}
    # scenario fetched_at 14:30Z, now 15:00Z; the freshest bdl_games row decides
    assert 0 <= m["data_age_hours"] < 24 and isinstance(m["data_age_hours"], (int, float))
    assert m["pages"] >= m["indexable"] > 0
    assert m["built_at"].startswith("2026-12-16T15:00:00")
    blob = meta.read_text().lower()
    assert "postgres" not in blob and "secret" not in blob and "password" not in blob


def test_meta_out_age_is_null_without_data_and_not_written_on_failed_build(tmp_path, monkeypatch):
    age = build.data_age_hours(None, F.NOW)
    assert age is None
    assert build.data_age_hours(F.NOW.replace(hour=3), F.NOW) == 12.0
    db = F.scenario()
    monkeypatch.setattr(build, "connect_readonly", lambda: type("C", (), {"close": lambda s: None})())
    monkeypatch.setattr(build, "make_run", lambda conn: db.run)
    monkeypatch.setattr(build, "check_site", lambda p: ["broken link"])
    meta = tmp_path / "m.json"
    assert build.main(["--out", str(tmp_path / "site_public"), "--meta-out", str(meta)]) == 1
    assert not meta.exists()


# ---------------- GA4 / Search Console ----------------
def _page(**kw):
    return seo.Page(path="/x/", title="t", description="d", body="<p>b</p>", **kw)


def test_configured_ids_are_well_formed():
    import importlib
    live = importlib.reload(site)
    assert re.fullmatch(r"G-[A-Z0-9]{6,12}", live.GA_MEASUREMENT_ID or "G-AAAAAA")
    assert re.fullmatch(r"[A-Za-z0-9_-]{20,100}", live.GSC_VERIFICATION_TOKEN or "a" * 20)


def test_unset_ids_emit_nothing():
    h = seo.head(_page())
    assert "googletagmanager" not in h and "gtag" not in h and "google-site-verification" not in h


def test_gsc_meta_emitted_only_when_set(monkeypatch):
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", GSC)
    h = seo.head(_page())
    assert h.count('<meta name="google-site-verification" content="%s">' % GSC) == 1
    assert "gtag" not in h


@pytest.mark.parametrize("bad", ["x", "has space aaaaaaaaaaaaaaaaaaaa", 'a"><script>alert(1)</script>aaaaaaaa'])
def test_gsc_token_format_validated(monkeypatch, bad):
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", bad)
    with pytest.raises(ValueError):
        seo.head(_page())


def test_ga_snippet_emitted_once_with_only_google_tag_manager(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", GA)
    h = seo.head(_page())
    assert "<script async src=" not in h      # added by the loader, so that ?stats=off can leave it out
    assert h.count(f's.src="https://www.googletagmanager.com/gtag/js?id={GA}"') == 1
    assert h.count(f"gtag('config', '{GA}')") == 1
    domains = set(re.findall(r"https?://([^/\"'?]+)", h)) - {"predict.allcorrectlearn.com"}
    assert domains == {"www.googletagmanager.com"}


@pytest.mark.parametrize("bad", ["UA-12345-1", "G-abc", "G-", "G-ABC123XYZ9999", "G-ABC123';alert(1)//"])
def test_ga_id_format_validated(monkeypatch, bad):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", bad)
    with pytest.raises(ValueError):
        seo.head(_page())


def _privacy():
    return next(p for p in pages.static_pages() if p.path == "/privacy/")


def test_privacy_page_follows_ga_setting(monkeypatch):
    p = _privacy()
    assert "不使用追蹤碼" in p.body and "_ga" not in p.body
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", GA)
    p = _privacy()
    assert "不使用追蹤碼" not in p.body and "不使用追蹤碼" not in p.description
    for needle in ("Google Analytics", "_ga", "cookie", "停用", "保留", "聯絡", site.PRIVACY_UPDATED):
        assert needle in p.body, needle


def test_full_build_with_ga_has_exactly_one_gtag_per_page(tmp_path, monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", GA)
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", GSC)
    out = tmp_path / "site_public"
    build.build(F.scenario().run, out, F.NOW)
    htmls = list(out.rglob("*.html"))
    assert htmls
    for f in htmls:
        t = f.read_text(encoding="utf-8")
        assert t.count("googletagmanager.com/gtag/js") == 1, f
        assert t.count("google-site-verification") == 1, f
        assert "<script async src=" not in t and "<script src" not in t
        body = t.split("</head>")[1]
        body = re.sub(r'<script id="(map|run|home|day)-js">.*?</script>', "", body, flags=re.S)     # the home map, the streak run game, its home screen hint, the day words
        assert "<script" not in body and "http://" not in body
