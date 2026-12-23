"""Second-pass redesign checks for the public site: band, track, coin flips, yesterday section, breadcrumb,
point-in-time context facts, signal colour discipline. Fake data only (no DB, no network)."""
from __future__ import annotations

import datetime as dt
import re

import pytest

from jobs.teams import TEAM_NAME_CH
from tests import public_fakes as F
from tests.test_public_render import _ratio, make, strip_allowed  # noqa: F401
from webui.public import render, site
from webui.public.context import Context
from webui.public.model import Game


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")


def _g(i, date, home, away, hs=None, as_=None, season="2026-27", status=None):
    status = status or ("final" if hs is not None else "scheduled")
    margin = None if hs is None else hs - as_
    return Game(i, season, "regular", date, None, home, away, status, None, hs, as_, margin, False, False)


D = dt.date


# ---------------------------------------------------------------- hero + palette
TEXT_TOKENS = ("ink", "ink2", "muted")


def test_palette_text_contrast_on_bg_and_tile():
    pal = render.PALETTE
    for fg in TEXT_TOKENS + ("amber",):
        for bg in ("bg", "tile"):
            assert _ratio(pal[fg], pal[bg]) >= 4.5, (fg, bg, _ratio(pal[fg], pal[bg]))
    assert _ratio(pal["ink"], pal["raised"]) >= 4.5        # the verdict tag text on its raised surface
    assert "color-scheme:dark" in render.CSS and "prefers-color-scheme" not in render.CSS


def test_badge_text_contrast_all_30_teams():
    from jobs.teams import CANONICAL_ABBRS
    from webui.public.teams_style import TEAM_COLORS, badge_colors, contrast
    assert set(TEAM_COLORS) == set(CANONICAL_ABBRS) and len(TEAM_COLORS) == 30
    for a in sorted(CANONICAL_ABBRS):
        bg, fg = badge_colors(a)
        assert contrast(fg, bg) >= 4.5, (a, bg, fg, contrast(fg, bg))
        assert fg in ("#FFFFFF", "#050505")
        other = "#050505" if fg == "#FFFFFF" else "#FFFFFF"
        assert contrast(fg, bg) >= contrast(other, bg)      # the better of the two
    with pytest.raises(Exception):
        badge_colors("XXX")                                  # unknown abbreviation is an error


def test_home_band_has_the_watch_tile_and_record_card_inside_wrap(tmp_path):
    h = make(F.scenario("sc"), tmp_path).page("/")
    assert re.search(r'<main id="main"><section class="band"><div class="wrap">', h)
    band = re.search(r'<section class="band">.*?</section>', h, re.S).group(0)
    assert "<h1>" in band and 'class="track top"' in band and '<article class="duel' in band
    assert 'class="rec"' in band and "近 30 天賽前預測" in band and "每一場都公開記錄" in band
    # small sample (2 scored games): no rate in the card, like the record section
    assert "猜中勝隊率" not in band


def test_record_card_shows_rate_only_with_enough_scored_games(tmp_path):
    db = F.scenario("sc")
    F.many_scored(db, 30)
    band = re.search(r'<section class="band">.*?</section>', make(db, tmp_path).page("/"), re.S).group(0)
    assert "猜中勝隊率" in band and "%" in band


def test_record_numbers_and_bar_are_neutral(tmp_path):
    h = make(F.scenario("sc"), tmp_path).page("/")
    card = re.search(r'<aside class="rec".*?</aside>', h, re.S).group(0)
    nums = re.findall(r'<div><span class="big n">(\d+)</span><span class="zh">(.)</span></div>', card)
    assert [z for _, z in nums] == ["對", "錯"]
    assert not re.search(r"hit|miss|green|red", card)
    assert re.findall(r'<i class="(\w+)"', card) == ["fav", "dog"]      # neutral bright vs dim


def test_wordmark_lockup_and_mark(tmp_path):
    h = make(F.scenario("sc"), tmp_path).page("/")
    assert 'class="rule"' not in h
    assert '<span class="mark" aria-hidden="true"></span><span class="bn">NBA</span><span class="bz">勝負預報</span>' in h


# ---------------------------------------------------------------- amber / colour discipline
# .cp: the title odds in the centre of the bracket, the one signal on /playoffs/ (owner-approved design)
AMBER_RULES = {"a:focus-visible", ".cp", ".rl:focus-visible::after", ".mark", ".amt", ".track.top .fav",
               ".usmap .mb:focus-visible .ring"}      # the map badge reuses the focus-ring rule


def _css_rules():
    return [(sel.strip(), body) for sel, body in
            re.findall(r"([^{}]+)\{([^{}]*)\}", render.CSS.split("*{box-sizing", 1)[1])]


def test_amber_only_in_allowed_css_rules():
    used = set()
    for sel, body in _css_rules():
        if "var(--amber)" in body:
            assert sel in AMBER_RULES, sel
            used.add(sel)
    assert used == AMBER_RULES
    assert render.PALETTE["amber"] not in re.sub(r":root\{[^}]*\}", "", render.CSS)


def test_no_green_or_red_for_hit_miss_in_css():
    css = render.CSS
    assert "--hit" not in css and "--miss" not in css
    assert not re.findall(r"\.(?:hit|miss|right|wrong)\b", css)
    for tok, hexv in render.PALETTE.items():          # every palette colour is neutral: low saturation
        h = hexv.lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        if tok != "amber":
            assert max(r, g, b) - min(r, g, b) <= 24, (tok, hexv)
    # no colour literal outside the :root tokens (team colours live only in the inline badge style)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", re.sub(r":root\{[^}]*\}", "", css.split("*{box-sizing", 1)[1]))


def test_verdict_tags_identical_markup_and_style():
    hit = render.game_row("BOS", "WAS", p_home=0.4, score="1 – 2", verdict=True, time_txt="08:00")
    miss = render.game_row("BOS", "WAS", p_home=0.4, score="1 – 2", verdict=False, time_txt="08:00")
    tag = lambda r: re.search(r"<span class=\"verdict\">[^<]*</span>", r).group(0)  # noqa: E731
    assert tag(hit).replace("猜中", "X") == tag(miss).replace("猜錯", "X") == '<span class="verdict">X</span>'
    rules = [b for s_, b in _css_rules() if ".verdict" in s_]
    assert len(rules) == 1 and not re.search(r"color:var\(--(amber|hit|miss)", rules[0])


def test_signal_track_only_on_the_one_top_game(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    h = s.page("/")
    assert h.count('class="track top"') == 1
    for name, text in s.htmls.items():
        if name != "index.html":
            assert 'class="track top"' not in text, name
        assert "var(--amber)" not in re.sub(r"<style.*?</style>", "", text, flags=re.S)


# ---------------------------------------------------------------- track / coin flips / numbers
def test_coin_flip_threshold():
    assert render.coin_flip(0.5) and render.coin_flip(0.52) and render.coin_flip(0.471)
    assert not render.coin_flip(0.53) and not render.coin_flip(0.47) and not render.coin_flip(0.62)


def test_coin_flip_row_is_neutral_and_says_so():
    row = render.game_row("BOS", "WAS", p_home=0.51, pred_margin=0.3, time_txt="08:00")
    assert "勢均力敵" in row and 'class="dog"' in row and 'class="fav"' not in row
    assert row.count("team a eq") == 1 and row.count("team h eq") == 1 and "dim" not in row
    assert 'class="track top"' in render.track_html(0.6, "a", "h", True)
    assert 'class="track top"' not in render.track_html(0.51, "a", "h", True)


def test_track_favours_the_higher_side_and_has_tick_and_label():
    row = render.game_row("BOS", "WAS", p_home=0.7, pred_margin=5, time_txt="08:00")
    away_seg, home_seg = re.findall(r'<i class="(\w+)" style="width:(\d+)%">', row)
    assert away_seg == ("dog", "30") and home_seg == ("fav", "70")
    assert "<s></s>" in row and 'role="img"' in row and "勝率 30%" in row and "勝率 70%" in row
    assert 'class="team a dim"' in row                     # underdog number muted via .dim
    css = render.CSS
    assert "width:2px" in css and "top:-5px;bottom:-5px" in css and ".track s{" in css


def test_row_shows_badges_and_pregame_label_for_final():
    row = render.game_row("BOS", "WAS", p_home=0.7, score="90 – 100", verdict=True, time_txt="08:00")
    assert '<span class="badge" style="background:#007A33;color:#FFFFFF" aria-hidden="true">BOS</span>' in row
    assert '<span class="badge" style="background:#002B5C;color:#FFFFFF" aria-hidden="true">WAS</span>' in row
    assert "賽前" in row and "<s></s>" in row                 # F5: track kept, percentages labelled


def test_min_font_size_15_except_abbr():
    for size, sel in [(m.group(2), m.group(1)) for m in re.finditer(r"([^{}]+)\{[^{}]*?font-size:(\d+)px", render.CSS)]:
        if int(size) < 15:
            assert sel.strip() == ".ab" or ".badge" in sel, (sel, size)


# ---------------------------------------------------------------- F6 top game only among unstarted
def test_no_highlight_when_every_game_has_started(tmp_path):
    db = F.scenario("sc")
    for g in db.games:
        if g["bdl_id"] == F.G_TODAY:
            g["status"] = "live"
    for r in db.live:
        if r["bdl_id"] == F.G_TODAY:
            r["game_status"] = "live"
    h = make(db, tmp_path).page("/")
    assert 'class="track top"' not in h and 'class="duel' not in h


def test_stale_scheduled_game_past_tipoff_is_not_top(tmp_path):
    # G_TODAY is still "scheduled" in the data but tip-off (00:30Z) is behind us
    now = dt.datetime(2026, 12, 17, 1, 0, tzinfo=dt.timezone.utc)
    h = make(F.scenario("sc"), tmp_path, now=now).page("/")
    assert 'class="track top"' not in h


# ---------------------------------------------------------------- F1 one date basis
def test_headline_count_matches_the_group_it_names(tmp_path):
    h = make(F.scenario("sc"), tmp_path).page("/")
    m = re.search(r"明天共 (\d+) 場", re.sub(r"<[^>]+>", "", re.search(r'<p class="when">.*?</p>', h, re.S).group(0)))
    n = int(m.group(1)) if m else 1                       # a single game says so in the headline instead
    day_block = h.split('<h3 class="day">12/17（四）</h3>')[1].split('<h3 class="day">')[0]
    assert day_block.count('<article class="row') == n
    assert "時間皆為台北時間" in h


# ---------------------------------------------------------------- F2 yesterday
def _yesterday(h):
    m = re.search(r'<section data-section="yesterday">.*?</section>', h, re.S)
    return m.group(0) if m else ""


def _yrows(y):
    return re.findall(r"<tr><td class=\"ymt\">.*?</tr>", y, re.S)


def test_yesterday_table_one_row_per_game_with_identical_tags(tmp_path):
    h = make(F.scenario("sc"), tmp_path).page("/")
    y = _yesterday(h)
    assert "<h2>昨天的對答案</h2>" in y and "<h2>昨天的對答案 <span" not in y
    assert re.search(r'昨天 <span class="n">3</span> 場：<span class="ys-k">猜中 <b class="n">1</b></span>、'
                     r'<span class="ys-k">猜錯 <b class="n">1</b></span>', y)
    rows = _yrows(y)
    assert len(rows) == 3
    for r in rows:
        assert 'data-l="我們猜"' in r and 'data-l="實際贏家"' in r
    assert [b for b in ("猜中", "猜錯") if f'">{b}</span>' in y] == ["猜中", "猜錯"]
    tags = re.findall(r'<span class="vt (vt-on|vt-off)">(猜中|猜錯)</span>', y)
    assert sorted(tags) == [("vt-off", "猜錯"), ("vt-on", "猜中")]
    assert re.search(r"[^ ]+ <b class=\"n\">\d+%</b>", y) and re.search(r"贏 <b class=\"n\">\d+</b> 分", y)
    base = [b for s_, b in _css_rules() if s_ == ".vt"][0]       # one shared base rule: same size, weight, font
    assert not re.search(r"color:var\(--(amber|hit|miss)", base)
    assert not [1 for s_, b in _css_rules() if s_.startswith(".vt-") and re.search(r"width|height|font", b)]
    # one square per game; the legend explains them
    assert len(re.findall(r'<i class="(?:on|off|na)"></i>', re.search(r'<div class="sqs".*?</div>', y, re.S).group(0))) == 3
    assert "猜中</span><span><i></i>猜錯" in y
    suspect = [r for r in rows if "比分待確認" in r][0]
    assert '<span class="vt ' not in suspect
    assert "雙方" not in y


def test_yesterday_section_omitted_without_finals_or_in_none_mode(tmp_path):
    db = F.scenario("sc")
    db.games = [g for g in db.games if not (g["game_date_et"] == dt.date(2026, 12, 15) and g["status"] == "final")]
    assert _yesterday(make(db, tmp_path).page("/")) == ""
    assert _yesterday(make(F.scenario("none", with_live=False), tmp_path, name="s2").page("/")) == ""


def test_yesterday_cup_final_gets_no_verdict(tmp_path):
    db = F.scenario("sc")
    for g in db.games:
        if g["bdl_id"] == F.G_CUP:
            g["game_date_et"] = dt.date(2026, 12, 15)
    for r in db.live:
        if r["bdl_id"] == F.G_CUP:
            r["game_date_et"] = dt.date(2026, 12, 15)
    y = _yesterday(make(db, tmp_path).page("/"))
    assert len(re.findall(r'<span class="vt ', y)) == 2     # still only the two counted games
    cup = [r for r in _yrows(y) if "不計" in r]
    assert len(cup) == 1 and '<span class="vt ' not in cup[0]     # shown with 不計, no verdict tag


# ---------------------------------------------------------------- F8 breadcrumb / nav / tap targets
def test_breadcrumbs_and_nav(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    g = s.page("/game/9003-chi-nyk/")
    assert '<nav class="crumb" aria-label="麵包屑"><a href="/">首頁</a> / <a href="/daily/2026-12-17/">12/17</a> / <span aria-current="page">比賽</span></nav>' in g
    t = s.page("/team/bos/")
    assert '<nav class="crumb" aria-label="麵包屑"><a href="/">首頁</a> / <span aria-current="page">球隊</span></nav>' not in t
    assert '<a href="/">首頁</a> / <a href="/#teams">球隊</a>' in t
    h = s.page("/")
    assert '<section id="teams">' in h
    header = re.search(r"<header.*?</header>", h, re.S).group(0)
    assert [x for x in re.findall(r'<a href="([^"]+)"', header)] == ["/", "/daily/", "/schedule/", "/standings/", "/record/", "/playoffs/", "/#teams", "/methodology/"]
    footer = re.search(r"<footer.*?</footer>", h, re.S).group(0)
    for href in ("/about/", "/privacy/", "/contact/"):
        assert f'href="{href}"' in footer and f'href="{href}"' not in header


def test_tap_target_rules_in_css():
    css = render.CSS
    assert "nav a{display:inline-block;padding:4px 14px;line-height:24px" in css
    assert "main a:not(.rl){display:inline-block;padding:2px 0;line-height:24px}" in css
    assert "main .teams a{display:block;padding:8px 0}" in css


def test_rows_underline_team_names_on_hover_and_focus(tmp_path):
    assert ".row.link:hover .nm" in render.CSS and ".row.link:focus-within .nm" in render.CSS
    assert 'class="row link' in make(F.scenario("sc"), tmp_path).page("/")


# ---------------------------------------------------------------- F9 copy, F11 tables, F14 game page
def test_warning_copy_exact():
    assert site.WARNINGS == ["本站內容為數據預測，僅供參考，不構成任何金錢建議",
                             "預測不保證準確，猜中率高不等於能獲利"]
    for w in site.WARNINGS:
        assert not any(bad in w for bad in site.FORBIDDEN_COPY), w


def test_all_th_have_scope_col_and_recent_has_phone_table(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    for name, text in s.htmls.items():
        assert "<th>" not in text and not re.search(r"<th(?=[ >])(?![^>]*scope=\"col\")", text), name
    t = s.page("/team/bos/")
    assert 'class="scroll tw"' in t and 'class="scroll tn"' in t
    narrow = re.search(r'<div class="scroll tn">.*?</table>', t, re.S).group(0)
    assert len(re.findall(r"<th ", narrow)) == 3
    assert ".tw{display:none}.tn{display:block}" in render.CSS


def test_game_page_has_no_model_name_and_tbd_once(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    g = s.page("/game/9003-chi-nyk/")
    assert "margin_sc" not in g and "v-2026-12-15" not in g and "sc1-2026-12-15" not in g
    assert "margin_sc" in s.page("/methodology/")
    h = s.page("/")
    assert h.count("時間未定") == 1


# ---------------------------------------------------------------- F13 context facts: point in time
def _season_games():
    return [
        _g(1, D(2026, 11, 1), "BOS", "LAL", 110, 100),
        _g(2, D(2026, 11, 2), "WAS", "NYK", 90, 100),
        _g(3, D(2026, 11, 3), "BOS", "NYK", 105, 100),
        _g(4, D(2026, 11, 3), "WAS", "LAL", 99, 101),
        _g(5, D(2026, 11, 4), "BOS", "MIA", 120, 100),
        _g(6, D(2026, 11, 4), "WAS", "DEN", 90, 110),
    ]


def test_back_to_back_detected_and_rest_days():
    fin = _season_games()
    target = _g(100, D(2026, 11, 5), "BOS", "WAS")       # both played on 11-04: both back-to-back
    facts = Context(fin, [target]).facts(target)
    joined = "；".join(facts)
    assert f"{TEAM_NAME_CH['WAS']}連兩天出賽" in joined and f"{TEAM_NAME_CH['BOS']}連兩天出賽" in joined
    t2 = _g(101, D(2026, 11, 7), "BOS", "WAS")           # 3 days after 11-04: rest 2 days each
    f2 = Context(fin, [t2]).facts(t2)
    assert not any("連兩天" in f for f in f2)
    assert any(f.startswith("休息天數") and "2 天" in f for f in f2)


def test_only_one_team_on_back_to_back():
    fin = _season_games() + [_g(7, D(2026, 11, 5), "BOS", "TOR", 100, 90)]
    t = _g(100, D(2026, 11, 6), "BOS", "WAS")            # BOS played 11-05, WAS last on 11-04
    facts = Context(fin, [t]).facts(t)
    b2b = [f for f in facts if "連兩天" in f]
    assert b2b == [f"{TEAM_NAME_CH['BOS']}連兩天出賽"]


def test_elo_gap_uses_only_earlier_games():
    base = _season_games()
    t = _g(100, D(2026, 11, 5), "BOS", "WAS")
    gap0 = Context(base, [t]).gaps[100]
    # a later final, and the game's own date finals, must not move the gap
    later = base + [_g(8, D(2026, 11, 6), "BOS", "WAS", 150, 60), _g(9, D(2026, 11, 5), "BOS", "TOR", 140, 80)]
    assert Context(later, [t]).gaps[100] == pytest.approx(gap0)
    # an earlier game does move it
    earlier = base + [_g(0, D(2026, 10, 30), "BOS", "TOR", 140, 80)]
    assert Context(earlier, [t]).gaps[100] != pytest.approx(gap0)


def test_nothing_from_the_games_own_score():
    base = _season_games()
    own_a = _g(100, D(2026, 11, 5), "BOS", "WAS", 150, 60)
    own_b = _g(100, D(2026, 11, 5), "BOS", "WAS", 60, 150)
    fa = Context(base + [own_a], [own_a]).facts(own_a)
    fb = Context(base + [own_b], [own_b]).facts(own_b)
    unplayed = _g(100, D(2026, 11, 5), "BOS", "WAS")
    fu = Context(base, [unplayed]).facts(unplayed)
    assert fa == fb == fu


def test_facts_skip_what_cannot_be_computed():
    t = _g(100, D(2026, 10, 22), "BOS", "WAS")           # no earlier games at all
    assert Context([], [t]).facts(t) == []
    # one prior game each is too few for a last-N line but still gives the season record
    fin = [_g(1, D(2026, 10, 20), "BOS", "LAL", 100, 90), _g(2, D(2026, 10, 20), "WAS", "NYK", 90, 100)]
    facts = Context(fin, [t]).facts(t)
    assert not any(f.startswith("近 ") for f in facts) and any(f.startswith("本季戰績") for f in facts)


def test_last_n_and_season_record_text():
    fin = []
    for i in range(10):
        d = D(2026, 10, 22) + dt.timedelta(days=2 * i)
        fin.append(_g(10 + i, d, "BOS", "LAL", 110, 100) if i < 7 else _g(10 + i, d, "BOS", "LAL", 90, 100))
        fin.append(_g(40 + i, d, "WAS", "NYK", 90, 100))
    t = _g(100, D(2026, 12, 1), "BOS", "WAS")
    facts = Context(fin, [t]).facts(t)
    assert f"近 10 場：{TEAM_NAME_CH['WAS']} 0\u2060–\u206010，{TEAM_NAME_CH['BOS']} 7\u2060–\u20603" in facts
    assert f"本季戰績：{TEAM_NAME_CH['WAS']} 0\u2060–\u206010，{TEAM_NAME_CH['BOS']} 7\u2060–\u20603" in facts


def test_home_rows_show_at_most_two_facts_game_page_shows_list(tmp_path):
    s = make(F.scenario("sc"), tmp_path)
    for ctx in re.findall(r'<p class="ctx">賽前背景：(.*?)</p>', s.page("/")):
        assert len(ctx.split("；")) <= 3                      # 2 facts (a b2b fact may itself hold two teams)
    g = s.page("/game/9003-chi-nyk/")
    assert "<h2>賽前背景</h2>" in g and 'class="facts"' in g and "Elo" in g
