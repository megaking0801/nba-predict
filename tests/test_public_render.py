"""Rendering / SEO / copy rules for the public site, driven by fake data (no DB)."""
from __future__ import annotations

import datetime as dt
import html as htmllib
import json
import re
from pathlib import Path

import pytest

from jobs.teams import TEAM_NAME_CH
from tests import public_fakes as F
from webui.public import build, pages, render, site, stats


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    """Render tests check the bare site (no third-party scripts); GA/GSC output is covered in
    test_public_deploy_followups.py."""
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")

NOW = F.NOW
GAME_IDS_SC = {F.G_FINAL_PRED, F.G_FINAL_WRONG, F.G_TODAY, F.G_TOMORROW_INELIGIBLE, F.G_LIVE,
               F.G_SUSPECT, F.G_CUP}


class Site:
    def __init__(self, out: Path, plist):
        self.out, self.pages = out, plist
        allf = [p for p in out.rglob("*") if p.is_file()]
        self.binary = {p.relative_to(out).as_posix(): p.read_bytes() for p in allf if p.suffix in (".woff2", ".png")}
        self.files = {p.relative_to(out).as_posix(): p.read_text(encoding="utf-8")
                      for p in allf if p.suffix not in (".woff2", ".png")}

    def page(self, path: str) -> str:
        rel = "404.html" if path == "/404.html" else path.strip("/") + "/index.html"
        if path == "/":
            rel = "index.html"
        return self.files[rel]

    @property
    def htmls(self):
        return {k: v for k, v in self.files.items() if k.endswith(".html")}

    def game_ids(self):
        return {int(m.group(1)) for k in self.files for m in [re.match(r"game/(\d+)-", k)] if m}


def make(db, tmp_path, now=NOW, name="site_public") -> Site:
    out = tmp_path / name
    plist = build.build(db.run, out, now)
    return Site(out, plist)


def strip_allowed(text: str) -> str:
    for ph in sorted(site.ALLOWED_PHRASES, key=len, reverse=True):
        text = text.replace(ph, "")
    return text


def visible(text: str) -> str:
    text = re.sub(r"<style.*?</style>", "", text, flags=re.S)
    return re.sub(r"<[^>]+>", " ", text)


def record_section(text: str) -> str:
    m = re.search(r'<section[^>]*data-section="record".*?</section>', text, re.S)
    assert m, "no record section"
    return m.group(0)


# ---------------------------------------------------------------- page set / indexing
def test_page_set_sc(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    paths = {p.path for p in s.pages}
    assert {"/", "/methodology/", "/about/", "/privacy/", "/contact/"} <= paths
    assert {f"/team/{a.lower()}/" for a in TEAM_NAME_CH} <= paths
    assert s.game_ids() == GAME_IDS_SC          # no page for null-tipoff / no-pred / previous season
    for name in ("404.html", "robots.txt", "sitemap.xml"):
        assert name in s.files
    assert all(p.indexable for p in s.pages if p.path != "/404.html")
    assert "/game/9003-chi-nyk/" in paths


def test_game_page_exists_before_and_after_the_game_and_stays_indexable(tmp_path):
    db = F.scenario("sc")
    before = make(db, tmp_path, name="site_public_a")
    p_before = next(p for p in before.pages if p.path == "/game/9003-chi-nyk/")
    for g in db.games:
        if g["bdl_id"] == F.G_TODAY:
            g.update(status="final", home_score=100, away_score=90, margin=10)
    for r in db.live:
        if r["bdl_id"] == F.G_TODAY:
            r.update(game_status="final", home_score=100, away_score=90, margin=10, correct_now=True,
                     home_won_now=True)
    after = make(db, tmp_path, name="site_public_b")
    p_after = next(p for p in after.pages if p.path == "/game/9003-chi-nyk/")
    assert p_before.indexable and p_after.indexable
    assert "noindex" not in after.page("/game/9003-chi-nyk/")


def test_none_mode_without_rows_has_no_game_pages_and_only_schedule(tmp_path):
    s = make(F.scenario("none", with_live=False), tmp_path)
    assert s.game_ids() == set()
    home = s.page("/")
    assert 'data-section="record"' not in home
    assert "贏 " not in home
    assert "時間未定" in home        # schedule rows still shown
    assert "尼克" in home


def test_none_mode_keeps_existing_game_pages(tmp_path):
    s = make(F.scenario("none", with_live=True), tmp_path)       # Q-4: pages are kept
    assert s.game_ids() == GAME_IDS_SC
    assert 'data-section="record"' not in s.page("/")
    assert "贏 " not in s.page("/")                               # home shows no predictions


def test_no_game_page_for_no_prediction_games_even_with_many_finals(tmp_path):
    db = F.scenario("sc")
    s = make(db, tmp_path)
    assert F.G_NOPRED_FINAL not in s.game_ids() and F.G_PREV_SEASON not in s.game_ids()
    # but the team page still lists the unlinked recent score
    hou = s.page("/team/hou/")
    assert "/game/9009-" not in hou and "95" in hou


# ---------------------------------------------------------------- global copy rules
@pytest.mark.parametrize("mode", ["sc", "elo", "none"])
def test_no_espn_and_no_forbidden_copy(tmp_path, mode):
    s = make(F.scenario(mode, with_live=mode != "none"), tmp_path)
    for name, text in s.files.items():
        assert "espn" not in text.lower(), name
    for name, text in s.htmls.items():
        rest = strip_allowed(text)
        for w in site.FORBIDDEN_COPY:
            assert w not in rest, f"{name}: {w}"


def test_betting_terms_absent_from_methodology(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    m = s.page("/methodology/")
    assert "盤口" not in strip_allowed(m)


def test_every_page_has_footer_head_and_og(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    for name, text in s.htmls.items():
        assert site.FOOTER_DISCLAIMER in text, name
        assert '<html lang="zh-Hant-TW">' in text, name
        assert re.search(r"<title>[^<]+</title>", text), name
        assert '<meta name="viewport"' in text and '<meta name="description" content="' in text
        if name != "404.html":
            assert '<link rel="canonical" href="https://' in text, name
            for prop in ("og:title", "og:description", "og:url", "og:site_name", "og:locale", "og:type"):
                assert f'property="{prop}"' in text, (name, prop)
            assert 'content="zh_TW"' in text and f'content="{site.SITE_NAME}"' in text


def test_titles_and_descriptions_carry_no_percent_or_recommendation(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    for name, text in s.htmls.items():
        title = re.search(r"<title>([^<]*)</title>", text).group(1)
        desc = re.search(r'name="description" content="([^"]*)"', text).group(1)
        assert "%" not in title + desc and "看好" not in title + desc, name
        assert len(desc) <= 110, (name, len(desc))
    assert re.search(r"<title>NBA 每日勝率預測｜NBA勝負預報</title>", s.page("/"))
    chi, nyk = TEAM_NAME_CH["CHI"], TEAM_NAME_CH["NYK"]
    assert re.search(rf"<title>{chi} vs {nyk} \d+/\d+ 勝率預測｜NBA勝負預報</title>", s.page("/game/9003-chi-nyk/"))
    assert re.search(r"<title>[^<]* \d+/\d+ 比分與賽前預測｜NBA勝負預報</title>", s.page("/game/9001-lal-bos/"))
    bos = s.page("/team/bos/")
    assert f"<title>{TEAM_NAME_CH['BOS']} {F.SEASON} 戰績與近期比分｜NBA勝負預報</title>" in bos
    assert re.search(r'name="description" content="[^"]*例行賽戰績 \d+ 勝 \d+ 敗。最近一場 \d+/\d+ 以 \d+ 比 \d+ (擊敗|不敵)', bos)
    titles = [re.search(r"<title>([^<]*)</title>", t).group(1) for t in s.htmls.values()]
    assert len(titles) == len(set(titles))


def test_about_page_does_not_list_features_the_active_model_may_not_use():
    about = next(p for p in pages.static_pages() if p.path == "/about/").body
    assert "6 項指標" not in about and 'href="/methodology/"' in about


def test_site_name_is_single_constant(tmp_path, monkeypatch):
    monkeypatch.setattr(site, "SITE_NAME", "測試站名")
    s = make(F.scenario("sc"), tmp_path)
    for name, text in s.htmls.items():
        assert "NBA勝負預報" not in text, name
        assert "測試站名" in text, name
    assert "測試站名" in s.page("/game/9003-chi-nyk/")


def test_warnings_present_on_home_method_game(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    for path in ("/", "/methodology/", "/game/9003-chi-nyk/"):
        for w in site.WARNINGS:
            assert w in s.page(path), (path, w)


def test_game_page_states_published_before_tipoff(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    g = s.page("/game/9003-chi-nyk/")
    assert "預測於開賽前公布" in g and "傷兵" not in g


# ---------------------------------------------------------------- escaping
def test_db_strings_are_escaped_everywhere(tmp_path):
    s = make(F.scenario("sc", evil=True), tmp_path)
    escaped = htmllib.escape(F.EVIL, quote=True)
    for name, text in s.files.items():
        assert F.EVIL not in text, name
        assert "<script>alert(1)" not in text, name
    assert escaped in s.page("/methodology/")                # registry version / feature_set


def test_non_canonical_abbr_raises(tmp_path):
    db = F.scenario("sc")
    db.games.append(F.game_row(9999, "XXX", "BOS", dt.date(2026, 12, 16), None))
    with pytest.raises(ValueError):
        make(db, tmp_path)


# ---------------------------------------------------------------- URLs / SEO files
def test_urls_sitemap_robots_404(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    sm = s.files["sitemap.xml"]
    locs = re.findall(r"<loc>([^<]+)</loc>", sm)
    assert len(locs) == len(set(locs))
    canon = set()
    for p in s.pages:
        if p.indexable:
            canon.add(site.SITE_URL + p.path)
    assert set(locs) == canon
    for u in locs:
        assert u.startswith("https://") and u.endswith("/") and u == u.lower()
        rel = u[len(site.SITE_URL):].strip("/")
        assert (rel + "/index.html" if rel else "index.html") in s.files
    assert "/404.html" not in sm
    assert re.search(r"/game/\d+-[a-z]{3}-[a-z]{3}/$", "/game/9003-chi-nyk/")
    assert s.files["robots.txt"].splitlines() == [
        "User-agent: *", "Allow: /", f"Sitemap: {site.SITE_URL}/sitemap.xml"]
    nf = s.files["404.html"]
    assert "<script" not in nf
    assert 'name="robots" content="noindex' in nf
    for href in re.findall(r'href="([^"]+)"', nf):
        if not href.startswith("https://"):
            assert href.startswith(("/", "#")), href


def test_internal_links_and_canonicals(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    assert build.check_site(s.out) == []
    for name, text in s.htmls.items():
        for href in re.findall(r'<a [^>]*href="(/[^"]*)"', text):
            assert href.endswith("/") or href in ("/robots.txt", "/sitemap.xml", "/404.html", "/#teams"), (name, href)
        m = re.search(r'rel="canonical" href="([^"]+)"', text)
        if m:
            rel = name[: -len("index.html")] if name.endswith("index.html") else name
            assert m.group(1) == site.SITE_URL + "/" + rel, (name, m.group(1))


def test_check_site_detects_broken_link(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    about = s.out / "about" / "index.html"
    about.write_text(about.read_text(encoding="utf-8").replace("</main>", '<a href="/nope/">x</a></main>'),
                     encoding="utf-8")
    assert any("/nope/" in e for e in build.check_site(s.out))


def test_noindex_machinery(tmp_path):
    p = pages.seo.Page(path="/x/", title="t", description="d", body="<p>b</p>", indexable=False)
    head = pages.seo.head(p)
    assert 'name="robots" content="noindex' in head
    assert "/x/" not in pages.seo.sitemap_xml([p])


# ---------------------------------------------------------------- JSON-LD
def test_json_ld(tmp_path):
    s = make(F.scenario("sc", evil=True), tmp_path)
    text = s.page("/game/9003-chi-nyk/")
    blob = re.search(r'<script type="application/ld\+json">(.*?)</script>', text, re.S).group(1)
    data = json.loads(blob)
    assert data["@type"] == "SportsEvent" and "location" not in data and "offers" not in data
    assert "image" not in data
    start = dt.datetime.fromisoformat(data["startDate"])
    assert start == dt.datetime(2026, 12, 17, 0, 30, tzinfo=dt.timezone.utc)
    assert "12/17（四）08:30" in text                       # same instant, Taipei display
    assert data["homeTeam"]["name"] == TEAM_NAME_CH["NYK"] and data["awayTeam"]["name"] == TEAM_NAME_CH["CHI"]
    assert "</" not in blob
    assert "SportsEvent" not in s.page("/")                  # home carries only the site entity
    for name, t in s.htmls.items():            # evil data never gets into JSON-LD unescaped
        for b in re.findall(r'ld\+json">(.*?)</script>', t, re.S):
            json.loads(b)
            assert "<script>" not in b


# ---------------------------------------------------------------- time zones
def test_today_et_cases():
    f = stats.et_date
    assert f(dt.datetime(2026, 12, 16, 23, 30, tzinfo=dt.timezone.utc)) == dt.date(2026, 12, 16)
    assert f(dt.datetime(2026, 12, 17, 0, 30, tzinfo=dt.timezone.utc)) == dt.date(2026, 12, 16)
    assert f(dt.datetime(2026, 12, 17, 5, 30, tzinfo=dt.timezone.utc)) == dt.date(2026, 12, 17)
    assert f(dt.datetime(2026, 7, 1, 3, 59, tzinfo=dt.timezone.utc)) == dt.date(2026, 6, 30)   # EDT
    assert f(dt.datetime(2026, 7, 1, 4, 0, tzinfo=dt.timezone.utc)) == dt.date(2026, 7, 1)


def test_home_groups_by_taipei_date_and_window_by_et(tmp_path):
    db = F.scenario("sc")
    s1 = make(db, tmp_path, now=dt.datetime(2026, 12, 16, 23, 30, tzinfo=dt.timezone.utc), name="site_public_1")
    h = s1.page("/")
    assert "12/17（四）" in h and "08:30" in h and TEAM_NAME_CH["NYK"] in h
    s2 = make(db, tmp_path, now=dt.datetime(2026, 12, 17, 0, 30, tzinfo=dt.timezone.utc), name="site_public_2")
    assert TEAM_NAME_CH["NYK"] in s2.page("/") and "08:30" in s2.page("/")        # still ET 12-16
    # ET already 12-17: the 12-16 ET game left the window, tomorrow-ineligible game is "today"
    s3 = make(db, tmp_path, now=dt.datetime(2026, 12, 17, 5, 30, tzinfo=dt.timezone.utc), name="site_public_3")
    h3 = s3.page("/")
    assert "/game/9003-" not in h3 and "/game/9004-" in h3


def test_null_tipoff_listed_as_time_tbd_without_page(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    h = s.page("/")
    assert "時間未定" in h and TEAM_NAME_CH["TOR"] in h
    assert "/game/9006-" not in h


# ---------------------------------------------------------------- home: predictions & record
def test_home_prediction_rendering(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    h = s.page("/")
    assert f"{TEAM_NAME_CH['NYK']}贏 " in h and '<span class="amt n">3.5</span> 分' in h and "62%" in h and "38%" in h     # 62/38 sums to 100
    assert f"{TEAM_NAME_CH['SAC']}贏 6.0 分" in h or "贏 6.0 分" in h or "47" in h
    assert "賽季初期資料累積中" in h
    assert "進行中" in h and "50" in h and "47" in h
    for fixed in ("近 30 天", "戰績以比賽當天賽前公布的預測計算"):
        assert fixed in h
    assert "資料更新" in h and "2026-12-16 22:30" in h             # footer: Taipei time of fetched_at


def _expected_N(db):
    lo, hi = NOW.date() - dt.timedelta(days=29), dt.date(2026, 12, 16)
    return sum(1 for g in db.games if g["status"] == "final" and not g["score_suspect"]
               and not g["is_cup_final"] and lo <= g["game_date_et"] <= hi)


def test_record_small_sample_has_no_percent(tmp_path):
    db = F.scenario("sc")
    s = make(db, tmp_path)
    rec = record_section(s.page("/"))
    n = _expected_N(db)
    assert f"近 30 天 {n} 場完賽，其中 2 場有賽前預測" in rec
    assert "對 1 場、錯 1 場" in rec and f"累積滿 {site.MIN_SAMPLE_FOR_RATE} 場後顯示命中率" in rec
    assert "%" not in rec


def test_record_zero_scored(tmp_path):
    db = F.scenario("sc", with_live=False)
    rec = record_section(make(db, tmp_path).page("/"))
    assert "尚無可計的賽前預測" in rec and "%" not in rec
    assert f"近 30 天 {_expected_N(db)} 場完賽" in rec


def test_record_large_sample_shows_rate_and_excludes_ineligible_cup_suspect(tmp_path):
    db = F.scenario("sc")
    F.many_scored(db, 24)                       # +24 scored (16 right, 8 wrong with every=3)
    # rows that must NOT count: ineligible, cup, suspect, other model
    for i, kw in enumerate((dict(eligible=False), dict(model="margin_elo"))):
        gid = 31000 + i
        g = F.game_row(gid, "BOS", "LAL", dt.date(2026, 12, 1), dt.datetime(2026, 12, 2, 1, 0, tzinfo=F.UTC),
                       "final", 100, 90)
        db.games.append(g)
        db.live.append(F.live_row(g, F.pred_cols(**kw), correct=True, home_won=True))
    s = make(db, tmp_path)
    rec = record_section(s.page("/"))
    right = 16 + 1                               # G_FINAL_PRED right; FINAL_WRONG wrong
    wrong = 8 + 1
    assert f"對 {right} 場、錯 {wrong} 場" in rec
    assert f"{right / (right + wrong) * 100:.1f}%" in rec
    assert f"其中 {right + wrong} 場有賽前預測" in rec


# ---------------------------------------------------------------- game page
def test_final_game_page_result_and_suspect(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    ok = s.page("/game/9001-lal-bos/")
    assert "112" in ok and "104" in ok and "猜中" in ok and "猜錯" not in ok
    assert "賽前模型預估" in ok                  # the 賽前預估 line was replaced by the result note
    bad = s.page("/game/9002-mia-den/")
    assert "猜錯" in bad
    sus = s.page("/game/9007-ind-mil/")
    sus_text = strip_allowed(sus)          # the warning sentence 「猜中率高，不等於能獲利」 contains 猜中
    assert "比分待確認" in sus and "猜中" not in sus_text and "猜錯" not in sus_text
    assert "177" not in sus
    ine = s.page("/game/9004-phx-okc/")
    assert "賽季初期資料累積中" in ine and "贏 " not in ine


def test_game_page_has_h2h_and_last10(tmp_path):
    db = F.scenario("sc")
    s = make(db, tmp_path)
    p = s.page("/game/9001-lal-bos/")
    assert "本季交手" in p and "近 10 場" in p


# ---------------------------------------------------------------- team page
def test_team_page_record_excludes_cup_and_has_elo(tmp_path):
    db = F.scenario("sc")
    s = make(db, tmp_path)
    sas = s.page("/team/sas/")
    assert "例行賽戰績" in sas                   # note: regular-season record only
    assert "<svg" in sas and "Elo 評分" in sas
    w, l = stats.team_record(
        [stats_game for stats_game in build.load_view(db.run, NOW).all_final], "SAS", F.SEASON)
    assert f"{w} 勝 {l} 敗" in sas
    assert "例行賽戰績" in s.page("/team/bos/")


# ---------------------------------------------------------------- methodology
def _bt(db, model, seg, exclude_ids=()):
    return [r for r in db.bt if r["model_name"] == model and r["segment"] == seg
            and not r["score_suspect"] and r["bdl_id"] not in exclude_ids]


def _fmt(rows):
    n = len(rows)
    hit = sum((r["p_home_win"] > 0.5) == (r["margin"] > 0) for r in rows) / n
    brier = sum((r["p_home_win"] - (r["margin"] > 0)) ** 2 for r in rows) / n
    mae = sum(abs(r["pred_margin"] - r["margin"]) for r in rows) / n
    return f"{hit * 100:.1f}%", f"{brier:.4f}", f"{mae:.2f}"


def test_methodology_sc(tmp_path):
    db = F.scenario("sc")
    m = make(db, tmp_path).page("/methodology/")
    for word in ("Elo", "連續兩天出賽", "四天出賽三場"):
        assert word in m
    assert "傷兵" not in m and "市場" not in m
    assert "開發期回測" in m and "未參與開發期間" in m
    for seg in ("dev_period", "untouched"):
        hit, brier, mae = _fmt(_bt(db, "margin_sc", seg))
        assert hit in m and brier in m and mae in m
    assert "永遠猜主隊" in m and "只用 Elo" in m
    # always-home baseline on the same ids
    rows = _bt(db, "margin_sc", "dev_period")
    ah = f"{sum(r['margin'] > 0 for r in rows) / len(rows) * 100:.1f}%"
    assert ah in m
    # coverage straight from DB counts (n_eligible / n_final, n_predicted / n_final)
    assert "涵蓋 24 / 27 場完賽比賽" in m
    # gap disclosure: untouched max date and first live prediction date (Taipei)
    assert "回測涵蓋至 2026-11-10" in m and "2026-12-16" in m and "公開記錄" in m
    assert "paper" in m and "紙上" in m
    assert "%" not in re.search(r"<title>(.*?)</title>", m).group(1)


def test_methodology_elo_mode_wording_and_no_sc1_features(tmp_path):
    db = F.scenario("elo")
    m = make(db, tmp_path).page("/methodology/")
    assert "只依 Elo 差的簡化模型（原定模型未通過驗證）" in m
    assert "連續兩天出賽" not in m and "四天出賽三場" not in m and "休息" not in m
    assert "只用 Elo" not in m                    # the model *is* the Elo baseline
    assert "開發期回測" in m


def test_elo_wording_only_on_method_page(tmp_path):
    s = make(F.scenario("elo"), tmp_path)
    for name, text in s.htmls.items():
        if name != "methodology/index.html":
            assert "簡化模型" not in text, name


def test_methodology_none_mode(tmp_path):
    m = make(F.scenario("none", with_live=False), tmp_path).page("/methodology/")
    assert "模型目前未啟用，本站暫時只提供賽程與比分" in m
    assert "<table" not in m and "開發期回測" not in m


def test_methodology_missing_elo_baseline_row(tmp_path):
    m = make(F.scenario("sc", with_elo_rows=False), tmp_path).page("/methodology/")
    assert "本次回測未提供" in m


def test_paper_disclosure_only_on_method_page(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    for name, text in s.htmls.items():
        low = visible(text).lower() + text.lower()
        if name == "methodology/index.html":
            assert "paper" in low and "紙上" in text
        else:
            assert "paper" not in low and "紙上" not in text, name


# ---------------------------------------------------------------- empty / stability / visual
def test_empty_db_builds_cleanly(tmp_path):
    db = F.FakeDb()
    s = make(db, tmp_path)
    for name, text in s.htmls.items():
        assert not re.search(r"\b(nan|None|NaN)\b", text), name
    assert "模型目前未啟用" in s.page("/methodology/")
    assert len([p for p in s.pages if p.path.startswith("/team/")]) == 30


def test_schedule_only_when_only_games_exist(tmp_path):
    db = F.scenario("none", with_live=False)
    db.registry = []
    s = make(db, tmp_path)
    assert "模型目前未啟用" in s.page("/methodology/")
    assert not re.search(r"\b(nan|None|NaN)\b", s.page("/"))


def test_only_home_changes_when_fetched_at_changes(tmp_path):
    db = F.scenario("sc")
    a = make(db, tmp_path, name="site_public_a")
    for g in db.games:
        g["fetched_at"] = dt.datetime(2026, 12, 16, 14, 45, tzinfo=dt.timezone.utc)
    b = make(db, tmp_path, name="site_public_b")
    changed = {k for k in a.files if a.files[k] != b.files[k]}
    # the footer carries the data time on every page, so every HTML page changes; nothing else does
    assert changed == set(a.htmls)


def _lum(hex_):
    hex_ = hex_.lstrip("#")
    r, g, b = (int(hex_[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _ratio(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_css_has_no_literal_colours_outside_tokens():
    css = render.CSS
    body = re.sub(r":root\[?[^{]*\{[^}]*\}", "", css)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsl", body)
    for banned in ("transition", "animation", "box-shadow", "gradient"):
        assert banned not in css


def test_css_and_no_external_resources(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    home = s.page("/")
    assert "color-scheme:dark" in home and "min-width" in home
    assert "overflow-x:auto" in home.replace(" ", "")
    for name, text in s.htmls.items():
        assert "<script src" not in text and "@import" not in text and "<link rel=\"stylesheet\"" not in text
        body = re.sub(r"<link rel=\"canonical\"[^>]*>|<meta property=\"og:[^>]*>", "", text)
        body = re.sub(r'<script type="application/ld\+json">.*?</script>', "", body, flags=re.S)
        assert "http://" not in body and "https://" not in body, name
        body = re.sub(r'<script id="map-js">.*?</script>', "", body, flags=re.S)     # the home page's own inline map script
        assert "<script" not in body, name


# ---------------------------------------------------------------- redesign
def test_font_emitted_and_referenced(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    assert s.binary["static/fonts/archivo-latin.woff2"][:4] == b"wOF2"
    assert "static/fonts/OFL.txt" in s.files
    for name, text in s.htmls.items():
        assert 'url("/static/fonts/archivo-latin.woff2")' in text, name
        assert "font-display:swap" in text
    assert "Cache-Control: public, max-age=31536000, immutable" in s.files["_headers"]


def test_check_site_detects_missing_font(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    (s.out / "static" / "fonts" / "archivo-latin.woff2").unlink()
    assert any("missing static file" in e for e in build.check_site(s.out))


def _h1(text):
    return re.sub(r"<[^>]+>", "", re.search(r"<h1>(.*?)</h1>", text, re.S).group(1))


def test_h1_states_max_confidence_game_among_unstarted_and_highlights_it_once(tmp_path):
    db = F.scenario("sc")
    h = make(db, tmp_path).page("/")
    # the live game (70% for the away side) has started, so it can never be the finding (F6)
    assert f"勝率差距最大的是{TEAM_NAME_CH['NYK']}主場，62%" in _h1(h)
    assert h.count("勝率差距最大，台北") == 1 and h.count("row top") == 1
    top_row = re.search(r'<article class="row top[^"]*">.*?</article>', h, re.S).group(0)
    assert "62%" in top_row and "/game/9003-chi-nyk/" in top_row


def test_h1_picks_other_game_when_more_confident(tmp_path):
    db = F.scenario("sc")
    for r in db.live:
        if r["bdl_id"] == F.G_TODAY:
            r["p_home_win"] = 0.93
    h = make(db, tmp_path).page("/")
    assert f"勝率差距最大的是{TEAM_NAME_CH['NYK']}主場，93%" in _h1(h)
    assert h.count("勝率差距最大，台北") == 1
    top_row = re.search(r'<article class="row top[^"]*">.*?</article>', h, re.S).group(0)
    assert "/game/9003-chi-nyk/" in top_row


def test_h1_without_predictions_is_plain_sentence(tmp_path):
    h = make(F.scenario("none", with_live=False), tmp_path).page("/")
    assert re.fullmatch(r"(今天|明天) \d+ 場比賽|今明兩個比賽日沒有已排定的比賽|\d+ 場比賽的開賽時間未定", _h1(h))
    assert "勝率差距最大" not in h and "row top" not in h


def test_verdict_text_for_final_games_and_margin_wording(tmp_path):
    db = F.scenario("sc")
    for g in db.games:
        if g["bdl_id"] == F.G_TODAY:
            g.update(status="final", home_score=100, away_score=90, margin=10)
    for r in db.live:
        if r["bdl_id"] == F.G_TODAY:
            r.update(game_status="final", home_score=100, away_score=90, margin=10, correct_now=True,
                     home_won_now=True)
    h = make(db, tmp_path).page("/")
    assert "猜中" in h and "90 – 100" in h
    assert render.margin_text(16.64, "BOS", "WAS") == f"{TEAM_NAME_CH['BOS']}贏 16.6 分"
    assert render.margin_text(-3.4, "CHA", "LAC") == f"{TEAM_NAME_CH['LAC']}贏 3.4 分"
    assert render.margin_text(0.04, "BOS", "WAS") == "勢均力敵"
    assert render.margin_text(-0.04, "BOS", "WAS") == "勢均力敵"
    row = render.game_row("BOS", "WAS", p_home=0.4, score="1 – 2", verdict=False, time_txt="08:00")
    assert "猜錯" in row and '<span class="verdict">猜錯</span>' in row
    hit = render.game_row("BOS", "WAS", p_home=0.4, score="1 – 2", verdict=True, time_txt="08:00")
    assert '<span class="verdict">猜中</span>' in hit        # a miss is styled exactly like a hit
