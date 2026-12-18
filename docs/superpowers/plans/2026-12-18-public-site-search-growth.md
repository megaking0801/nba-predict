# Public Site Search Growth Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the technical/trust fixes (A), generated game write-ups and daily archive pages (B), and standings / prediction-record / playoff-simulation pages (C) to the static public site.

**Architecture:** Everything stays inside the existing static generator `webui/public/*`: new pure functions build HTML strings, `pages.build_pages()` assembles `seo.Page` objects, `build.py` writes files. No DB writes, no model changes; one new SELECT (season schedule) for C.

**Tech Stack:** Python 3.11 (CI) — no backslashes inside f-string `{}` expressions; pytest; existing render helpers.

**Spec:** `docs/superpowers/specs/2026-12-18-public-site-search-growth-design.md`

## Global Constraints
- `site.FORBIDDEN_COPY` must never appear in output; no new `ALLOWED_PHRASES` entries.
- DB text always through `render.esc()`; `queries.py` SELECT-only, one plain string literal per statement, only `public.bdl_*`.
- Python 3.11 syntax; verify with `/usr/bin/python3 -c "compile(...)"` (3.9) on changed `webui/public/*.py`.
- Visual tokens and bans of the night-scoreboard design unchanged; CJK text ≥15px; amber only where `AMBER_RULES` allows.
- Any new layout: three candidates on localhost, owner picks, then implement (Tasks A0, B0, C0 are gates).
- Each phase ends with full `python -m pytest tests -q` green, `scripts/preview_public_site.py` OK, then ask the owner before push.
- Subagent model by difficulty: haiku = mechanical edits with exact spec; sonnet = feature code + tests; opus = statistics review of the simulation only.

## Review Focus
- Game with `tipoff_utc` NULL (postponed/unscheduled): JSON-LD, blurb, daily grouping must not crash; expected: no SportsEvent, grouped by ET date fallback like `_day()`, blurb skips time words.
- Coin-flip game (|p−50| < 3): blurb must not name a favourite; expected the 「勢均力敵」 sentence family.
- `score_suspect` final or non-`counted` game: blurb and daily record must not say 猜中/猜錯; expected neutral result sentence.
- Day with zero predictions, or season with zero finals (preseason / empty DB): no daily page, standings shows 0–0 rows, playoffs page omitted; build still succeeds (`test_empty_db_builds_cleanly` style).
- Team names containing nothing unsafe but DB status text arbitrary: anything from DB in JSON-LD/blurbs goes through `esc()` / `json.dumps`.

---

## Phase A — technical fixes and trust pages

### Task A0: Share image candidates (gate) — sonnet
**Files:** throwaway in `$CLAUDE_JOB_DIR/tmp/og/{a,b,c}/card.html` + `card.png`
- [ ] **Step 1:** Build three distinct 1200×630 HTML cards (site name 「NBA勝負預報」, one tagline line, existing palette tokens and Archivo numerals from `render.PALETTE` / `static/fonts`), screenshot each with headless Chrome `--window-size=1200,630`.
- [ ] **Step 2:** Serve on localhost, owner picks one. Copy the chosen PNG to `webui/public/static/og.png` (≤150 KB; `pngquant` not available → keep simple flat design so size stays small).

### Task A1: Head tags, multi JSON-LD, breadcrumbs, site entity — sonnet
**Files:** Modify `webui/public/seo.py`, `webui/public/build.py:29` (`STATIC_FILES`), `webui/public/site.py`; Test `tests/test_public_seo_growth.py` (new)

**Interfaces:**
- Produces: `seo.Page.jsonld: Optional[Union[dict, List[dict]]]`; new field `seo.Page.crumbs: Optional[List[Tuple[str, Optional[str]]]] = None`; `seo.breadcrumb_ld(page: Page) -> Optional[dict]`; `seo.site_ld() -> List[dict]` (WebSite + Organization); constants `site.OG_IMAGE = "/static/og.png"`, `site.OG_W, site.OG_H = 1200, 630`.
- `head()` emits one `<script type="application/ld+json">` per dict (explicit jsonld first, then BreadcrumbList when `crumbs` set), plus `og:image` (absolute URL), `og:image:width`, `og:image:height`, `twitter:card=summary_large_image` on every canonical page.

- [ ] **Step 1: failing tests**
```python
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
```
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_public_seo_growth.py -q` → FAIL.
- [ ] **Step 3:** Implement in `seo.py`; add `"og.png"` to `STATIC_FILES` (source `webui/public/static/og.png`).
- [ ] **Step 4:** Tests pass; `check_site` on a preview build reports nothing.
- [ ] **Step 5:** Commit `Add share image, breadcrumb and site JSON-LD to public pages`.

### Task A2: Page-level fixes — haiku
**Files:** Modify `webui/public/pages.py` (`_json_ld`, `game_page`, `team_page`, `home_page`, `methodology_page`, `build_pages`), `webui/public/site.py`; Test `tests/test_public_seo_growth.py`

**Interfaces:** Consumes A1 `Page.crumbs`, `seo.site_ld()`. Produces `site.STATIC_PAGES_UPDATED = dt.date(2026, 12, 18)`.
- Every page that calls `breadcrumb(...)` also passes the same tuple list as `crumbs=`.
- Home page `jsonld=seo.site_ld()`; home `<title>` = `f"NBA 每日勝率預測｜{site.SITE_NAME}"`.
- `_json_ld(g)`: add `"url": site.SITE_URL + game_path(g)`, `"description"` = the page description, `homeTeam/awayTeam` get `"url"` = team page URL; `eventStatus` = `EventPostponed` when `g.status == "postponed"`, `EventCancelled` when `"canceled"`/`"cancelled"`, else `EventScheduled`. No `location`.
- Remove the `狀態備註：{status_raw}` line from `game_page`.
- `build_pages`: indexable pages with `lastmod is None` get `STATIC_PAGES_UPDATED` for `/about/ /privacy/ /contact/`, else `v.updated_at` converted to a date (fallback `v.today_et` when `updated_at` is None).

- [ ] **Step 1: failing tests**
```python
def test_every_sitemap_url_has_lastmod(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    xml = (s.out / "sitemap.xml").read_text()
    assert xml.count("<loc>") == xml.count("<lastmod>")

def test_game_page_hides_status_raw_and_links_teams(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    html = s.htmls["game/9001-lal-bos/index.html"]
    assert "狀態備註" not in html
    ld = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html)]
    ev = next(x for x in ld if x["@type"] == "SportsEvent")
    assert ev["homeTeam"]["url"].endswith("/team/bos/") and ev["url"].endswith("/game/9001-lal-bos/")
    assert any(x["@type"] == "BreadcrumbList" for x in ld)

def test_home_title_has_no_day_word(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    t = re.search(r"<title>(.*?)</title>", s.htmls["index.html"]).group(1)
    assert "今日" not in t and "明天" not in t
```
(`make`, `F` = existing helpers used in `tests/test_public_render.py`; reuse them.)
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** full public tests pass (`tests/test_public_*.py`); fix pinned strings in existing tests only where they assert the removed `狀態備註` or old home title.
- [ ] **Step 5:** Commit `Fill sitemap lastmod and tidy game page metadata`.

### Task A3: About page — sonnet
**Files:** Modify `webui/public/pages.py:static_pages`; Test `tests/test_public_seo_growth.py`
- About body 400–600 CJK characters, sections `<h2>`: 網站在做什麼／資料來源（balldontlie）／預測怎麼產生（白話：比賽結果與賽程累積的 Elo 評分＋休息天數等 6 項指標推算分差，再換成勝率）／紀錄原則（開賽前公布、不修改、猜錯照樣公開）／更正政策（發現資料錯誤會修正並在該頁註明修正日期）／聲明（`site.FOOTER_DISCLAIMER`）。No personal name. Link to `/methodology/` and `/record/` only after C3 exists (leave `/record/` out in this task).
- [ ] **Step 1: failing test** `test_about_is_substantive`: visible CJK char count of `/about/` between 400 and 600, contains 「更正」 and `balldontlie`, no `FORBIDDEN_COPY` word.
- [ ] **Steps 2–4:** fail → write → pass. **Step 5:** Commit `Expand the about page`.

### Task A4: Phase A verification and release — main session
- [ ] `python -m pytest tests -q` → all pass; 3.9 compile check; `scripts/preview_public_site.py`; screenshot `/about/` at 390 px.
- [ ] Ask owner to push; after push watch `ci` + `site_public`, curl live `sitemap.xml` (lastmod count == loc count) and one game page JSON-LD.

---

## Phase B — generated write-ups and daily archive

### Task B0: Layout candidates for the write-up block and daily page (gate) — 3 × sonnet in parallel
- [ ] Three distinct candidates (throwaway, fake data from `scripts/preview_public_site.py` scenario) for: game-page 「賽前短評」 block (pre-game and post-game state) and `/daily/YYYY-MM-DD/` page; serve on localhost; owner picks.

### Task B1: Write-up generator — sonnet
**Files:** Create `webui/public/blurb.py`; Test `tests/test_public_blurb.py`

**Interfaces:**
- Consumes: `model.Game`, `model.Pred`, `model.LiveGame`, `context.Context.facts`-level data (Elo gap, last-N W–L, back-to-back flags, season W–L, `h2h()` list).
- Produces: `pregame_blurb(lg: LiveGame, ctx: Context, h2h_games: List[Game]) -> List[str]` (2–4 sentences, plain text, caller escapes) and `result_blurb(lg: LiveGame) -> Optional[str]` (None unless final, non-suspect).
- Template choice: `variant = bdl_id % len(templates)` per fact family; 3–5 templates per family; families: favourite+%, predicted margin, Elo gap, recent form, back-to-back, season record, head-to-head.
- Rules: never 因為/所以/理由; coin-flip (|p−0.5| < 0.03) uses a dedicated family and names no favourite; `eligible=False` → no prediction sentences; `counted=False` or suspect → result sentence without 猜中/猜錯.

- [ ] **Step 1: failing tests**
```python
def test_no_forbidden_or_causal_words():
    for lg in F.many_live_games(60):
        text = "".join(blurb.pregame_blurb(lg, ctx, []) + [blurb.result_blurb(lg) or ""])
        assert not any(w in text for w in site.FORBIDDEN_COPY + ["因為", "所以", "理由"])

def test_template_variety_across_games():
    firsts = {blurb.pregame_blurb(lg, ctx, [])[0][:6] for lg in F.many_live_games(30)}
    assert len(firsts) >= 3

def test_coin_flip_names_no_favourite():
    s = "".join(blurb.pregame_blurb(F.live(p_home=0.51), ctx, []))
    assert "勢均力敵" in s

def test_ineligible_has_no_percent():
    assert "%" not in "".join(blurb.pregame_blurb(F.live(eligible=False), ctx, []))

def test_result_blurb_neutral_when_not_counted():
    r = blurb.result_blurb(F.live(final=True, counted=False))
    assert r and "猜中" not in r and "猜錯" not in r
```
(Add `many_live_games(n)` / `live(**kw)` builders to the existing fakes module if missing.)
- [ ] **Steps 2–4:** fail → implement → pass.
- [ ] **Step 5:** Wire into `game_page` (escaped `<p>`s under `<h2>賽前短評</h2>`, result sentence on top when final), per B0 layout; meta description uses the first blurb sentence (≤80 chars). Commit `Add generated pre-game write-ups to game pages`.

### Task B2: Daily archive pages — sonnet
**Files:** Create `webui/public/daily.py`; Modify `webui/public/pages.py` (`build_pages`, home and game page links); Test `tests/test_public_daily.py`

**Interfaces:**
- Produces: `daily_path(day: dt.date) -> str` = `f"/daily/{day.isoformat()}/"`; `daily_pages(v: View, page_ids: set, ctx: Context) -> List[seo.Page]` (one per Taipei day of the current season with ≥1 eligible prediction, plus index `/daily/` grouped by month, newest first).
- Day grouping = `pages._day()` (Taipei date of tipoff; reuse, don't copy). Games listed: every current-season game on that day from `v.all_final` ∪ `v.window_games` ∪ prediction games, deduped by `bdl_id`; link only when `bdl_id in page_ids`.
- Day record = `stats.record` rule (active model + `counted`); 2–3 sentence summary: game count, largest-gap game, day record (omit record sentence when 0 counted).
- Prev/next links to adjacent generated days. Home links to today's daily page when it exists; game page links to its day.

- [ ] **Step 1: failing tests** `test_daily_page_per_predicted_day`, `test_no_page_for_day_without_predictions`, `test_daily_links_only_existing_game_pages` (run `check_site` → `[]`), `test_daily_record_matches_home_rule`, `test_daily_index_lists_months_newest_first`, `test_daily_pages_in_sitemap_with_lastmod`.
- [ ] **Steps 2–4:** fail → implement → pass.
- [ ] **Step 5:** Commit `Add daily archive pages`.

### Task B3: Phase B verification and release — main session
- [ ] Same as A4 plus screenshots of one game page and one daily page at 360/390/1280; owner approves push.

---

## Phase C — standings, prediction record, playoff simulation

### Task C0: Gates — main session
- [ ] **Read-only schedule check** via `scripts/run.sh`: count current-season regular-season games with `status <> 'final'`; pass if ≥ 0.95 × (1230 − finals). Fail → drop C4, tell owner.
- [ ] **Layout candidates** (3 × sonnet in parallel) for `/standings/`, `/record/`, `/playoffs/`, nav with three new items at 360 px; owner picks.

### Task C1: Season schedule query — haiku
**Files:** Modify `webui/public/queries.py`, `webui/public/build.py:load_view`, `webui/public/model.py` (View field); Test existing isolation tests + `tests/test_public_queries_schedule.py`
- Produces: `queries.season_schedule(run, season: str) -> List[Game]` (all `bdl_games` rows of the season, any status, ordered by `game_date_et, tipoff_utc NULLS LAST, bdl_id`; SQL tagged `-- q:season_schedule`); `View.season_games: List[Game]`.
- [ ] Test with `FakeDb` that the query is SELECT-only, single literal, returns scheduled + final games. Commit `Load the full season schedule for the public build`.

### Task C2: Standings page — sonnet
**Files:** Create `webui/public/standings.py`; Modify `pages.py`; Test `tests/test_public_standings.py`
- Produces: `standings(finals: List[Game], season: str, elo_now: Dict[str, float]) -> Dict[str, List[Row]]` keyed `"東區"`/`"西區"` (conference from `team_meta`); `Row(abbr, w, l, pct, gb, last10, streak, home, away, elo)`; `standings_page(v, series) -> seo.Page` at `/standings/`.
- Regular season only, cup final excluded, sort by pct desc then abbr; footnote 「同勝率未套用官方破同分規則」; GB = ((lead_w − w) + (l − lead_l)) / 2.
- [ ] Tests: hand-built finals → exact W/L/GB/streak; cup final excluded; empty season → 30 rows 0–0. Commit `Add standings page`.

### Task C3: Prediction record page — sonnet
**Files:** Create `webui/public/record_page.py`; Modify `pages.py` (link from about, home, methodology); Test `tests/test_public_record_page.py`
- Produces: `record_page(v) -> seo.Page` at `/record/`: headline sentence 「本季 N 場賽前預測猜中 X 場」, monthly table, calibration table with bins `[0.5,0.6) [0.6,0.7) [0.7,0.8) [0.8,1.0]` on the favourite's probability, cells under `site.MIN_SAMPLE_FOR_RATE` show count only; backtest summary reused from methodology helpers.
- Same counting rule as home (`stats.record`); totals must equal home record over the same window → test.
- [ ] Commit `Add prediction record page`.

### Task C4: Playoff simulation — sonnet implements, opus reviews
**Files:** Create `webui/public/playoffs.py`; Modify `pages.py`; Test `tests/test_public_playoffs.py`
- Produces: `simulate(season_games: List[Game], finals: List[Game], ratings: Elo, n: int = 10000, seed: int) -> Dict[str, TeamOdds]`; `TeamOdds(exp_w: float, playoff: float, r2: float, conf_final: float, finals: float, title: float)`; `playoffs_page(v, odds, schedule_updated: dt.date) -> seo.Page` at `/playoffs/`.
- Per game p = `ratings.expected_home_win(home, away)`, ratings frozen at last final; remaining = current regular-season games not final (exclude cup final); seeds 1–6 direct, play-in 7v8 (winner = 7), 9v10, loser78 v winner910 (winner = 8); best-of-7 with 2-2-1-1-1 home pattern for higher seed; ties broken by random order; `seed = int(data_date.strftime("%Y%m%d"))`; numpy allowed only if already in `requirements.txt`, else stdlib `random.Random(seed)`.
- Page copy: 「依 Elo 模擬 {n:,} 次」, 「賽程資料更新：{date}」, tie-break and frozen-rating notes; separate from the active model's per-game predictions. Omit page when no remaining games or schedule gate failed.
- [ ] Tests: deterministic for same seed; sums — per conference Σ playoff = 8 (±1e-9 × n), Σ title over all = 1; a team with ratings +400 above all others gets title > 0.5; exp_w ≥ current wins; no remaining games → page omitted.
- [ ] **Opus review** of `playoffs.py` (bracket logic, home pattern, probability sums, seed handling) before commit. Commit `Add playoff and title odds simulation page`.

### Task C5: Navigation and entry points — haiku
**Files:** Modify `webui/public/render.py` (nav), `pages.py` (home entries), A3 about link to `/record/`; Test update nav tests.
- Nav order: 首頁、排行、戰績、季後賽、球隊、預測方法 (per C0 pick at 360 px; tap targets ≥24 px). Commit `Link the new data pages from navigation`.

### Task C6: Phase C verification and release — main session
- [ ] Same as B3 for the three new pages; owner approves push; live check.
