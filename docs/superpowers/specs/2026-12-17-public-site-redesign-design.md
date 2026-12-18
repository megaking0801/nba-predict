# Public site redesign (current: night scoreboard)

Date: 2026-12-17. Approved by the owner after two mockups (v1 with full team-colour bars was rejected as "太花").
Mockup: `2026-12-17-public-site-redesign-mockup.html` is the approved candidate A (「夜場記分板」; sample data, today's numbers are the 12/17 predictions). Earlier rejected looks: v1 team-colour bars (「太花」), v2 grey list (「太素」), v3 grey list with dark band (「還是醜」).

## Why
The site must look crafted, not generated, so it can earn search traffic and later AdSense. Research: the ten
most-starred frontend design skills (Anthropic frontend-design, ui-ux-pro-max, taste, impeccable, hallmark,
Vercel guidelines, huashu-design, elaya, apple-design, oil-ui). Their shared rules for a data/reading site:
restraint, one accent under 5% of a screen, hierarchy by type size/weight/tone instead of colour and boxes.

## Approaches considered
- A. Team-colour scoreboard (v1): rejected by the owner, too busy.
- B. Newspaper data page: quieter, but the hairline-broadsheet look is itself a listed AI default.
- C. Restrained list with one signature (chosen): cool neutral ground, ink text, one signal colour.

## Current design: "夜場記分板" (night scoreboard)
Dark-only (`color-scheme: dark`, no light palette, no media query). One level of tiles; inner sections are separated
by hairlines, never nested boxed cards. No gradients, shadows, glass, emoji, middle dots, link arrows, tracked-caps
eyebrows, numbered lists; the only motion is hover underline.

### Tokens (`render.PALETTE`)
bg `#0A0B0E`, tile `#15171C`, raised `#23272E` (verdict tag surface), line `#262A31`, line2 `#363B44`, ink `#F3F4F6`,
ink2 `#C9CDD4`, muted `#9AA1AC`, rest `#4B515B` (dim bar segment), amber `#FFB84D`. Tests pin: ink / ink2 / muted /
amber >= 4.5:1 on bg and on tile; ink on raised >= 4.5:1; every non-amber token near-neutral (no green or red).
Amber is used in exactly five rules (a test lists them): brand ring `.mark`, predicted-margin number `.amt`, the
feature tile's bar `.track.top .fav`, and the two focus rings. Nothing else is amber.
Type: Archivo (self-hosted latin subset, wdth 75-100) for numerals and Latin, system CJK stack for Chinese; body 16px/1.75;
all content text >= 15px (only the abbreviation inside a badge, 12px, is smaller).

### Layout and signature
- Signature: giant condensed numerals (Archivo, stretch 75%, 700) for both win percentages, with the proportional
  two-segment bar and a 2px centre 50% tick. The favoured side is bright ink, the other muted. Hero numerals use
  `proportional-nums` and -0.01em tracking so the `%` sits close to the digits. Coin flips (|p-50| < 3): both sides
  bright, both bar segments dim, text 「勢均力敵」.
- Team colour appears only in 32px circular badges (56px on large tiles) with the 3-letter abbreviation. Colours are in
  `webui/public/teams_style.py` (30 canonical abbreviations via `require_abbr`); badge text is white or near-black,
  whichever contrasts more with the team colour; a test asserts >= 4.5:1 for all 30 teams.
- Home: date line (muted, normal weight), one sentence headline (same finding logic, Taipei date basis), a plain lede,
  then a hero row: the feature tile (the most lopsided not-yet-started game of the focus day, amber bar, tag
  「勢均力敵」 never) beside the record card (近 30 天賽前預測: 對 / 錯 in identical bright ink, neutral bar, the rate only
  at >= 20 scored games, 「猜錯的也全部記著」). Below: per-day grids of game tiles (3 columns desktop, 2 tablet, 1 phone),
  「昨天的對答案」 as a scoreboard table, the record section (counting rules kept), the team map (`#teams`);
  warnings live in the footer (third pass below).
- Game tile: time, two team rows (badge, name, 客場/主場, percentage), bar, hairline, predicted margin in words with the
  number in amber (or score) and, for counted finals, a verdict tag, then 賽前背景 (max 2 facts on home).
- Verdicts: 猜中 and 猜錯 are one element and one CSS rule (15px/600, ink on raised); only the word differs.
- Game page: breadcrumb, h1, then one large tile like the feature tile (neutral bar), 賽前背景 list, warnings, tables
  (head-to-head, last 10 per team; 3-column phone variant). Team, methodology, about, privacy, contact, 404 use the same
  dark language (plain text pages, hairline tables).
- Kept from earlier passes: top game only among unstarted games, one Taipei date basis, yesterday's section rules,
  point-in-time context facts, breadcrumbs, nav 首頁 / 球隊 / 預測方法 (about, privacy, contact in the footer), 24px tap
  targets, `scope="col"` on every th, forbidden-copy list, font self-hosting with long cache, GA/GSC snippets.

### Fixes applied to candidate A
No green/red anywhere (record numbers, bar, verdicts); no eyebrow labels (no 「模型勝率」, no dotted tag); warnings not
numbered; the old 13px 「我們猜…」 note is gone and all content text is >= 15px on phones; badge contrast computed per team;
amber restricted as above; tightened `%`; dark palette kept as tokens.

### Third pass: three owner-picked pieces (yesterday table, team map, footer)
Picked from mockup candidates B and C; real data, same rules as before.
- 昨天的對答案 (B): a summary strip 「昨天 N 場：猜中 X、猜錯 Y」 (the two numbers the same size) with one square per game
  (filled = 猜中, outlined = 猜錯, dashed = 不計; legend) above a scoreboard table, one row per game: 對戰 (badge, name,
  客場/主場, links to the game page) | 比分 (winner bright) | 我們猜 (「金塊 71%」) | 實際贏家 (「金塊贏 9 分」) | 結果.
  Verdict tags are `.vt` (one shared size/weight/font; `vt-on` solid, `vt-off` outlined). The verdict rules are unchanged
  (`pages._verdict`: counted, eligible, no suspect score, no cup final); a game without one shows 不計 or 比分待確認 as plain
  text. The h2 no longer carries the count (the strip does). Phone: each row becomes a stacked card with inline labels.
  The old sample-data footnote is gone.
- 球隊 (C): `webui/public/usmap.py` emits an inline SVG (contiguous-US outline, dashed Canada border + 「加拿大」, 30 badge
  links `/team/<abbr>/` with the Chinese team name as accessible name, leader lines for badges moved off their city) from
  fixed geometry (`BADGE_POS`), so the build is deterministic and does no layout work. Conference / division / city live in
  `team_meta.py` (keys checked against `jobs.teams`). The right panel shows one team: name, conference + division, city, the
  season W-L from `team_record()`, the next scheduled game (Taipei time; 「今明兩天沒有已排定的比賽」 when the view window has
  none) and the pre-game win % only if a prediction exists, plus 「看<隊名>的賽程與預測」. Default team: the favoured side of
  today's top game, else the alphabetical first abbreviation. Hover / focus on a badge swaps the panel from escaped
  `data-*` attributes (one small inline script, `#map-js`, textContent only); without JS the default team shows and every
  badge still links. The focus ring on a badge is amber (it reuses the focus-ring rule; `AMBER_RULES` lists it).
  <=780px: a small non-interactive map of coloured city dots, panel hidden, and a list by conference and division (rows
  >= 44px). The section keeps `id="teams"`.
- Footer (C), on every page via `render.footer_html`: raised surface, brand mark, the promise line 「每場都在開賽前寫下，
  賽後照實對答案」 and one description sentence; columns 網站 / 關於本站 / 資料 (balldontlie; the real data time in Taipei,
  omitted when unknown); 「使用前請先知道」 with the four `site.WARNINGS` as a plain unnumbered list (no coloured border,
  a hairline instead); bottom row: `FOOTER_DISCLAIMER` and 「© <year> <site name>」 (year from `View.now_utc` in Taipei
  time). The warnings block was removed from page bodies; the footer satisfies the "warnings on every page" tests.
  Consequence: the data time is now on every page, so a data refresh changes every HTML file (not only the home page).

## History (superseded designs, kept briefly)
- v1 team-colour scoreboard: rejected as too busy. v2 "restrained list" (light paper, ink, one orange signal, a 3px top
  rule) and its second pass (full-bleed ink band, 34px numerals): replaced the same day by candidate A below, which the
  owner approved from a mockup (candidate A, "夜場記分板", kept as `2026-12-17-public-site-redesign-mockup.html`) with the fixes listed here.

