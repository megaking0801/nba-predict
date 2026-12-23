"""Playoff / title odds page (/playoffs/): display rules, copy, omission, determinism."""
from __future__ import annotations

import datetime as dt
import html
import re

import pytest

from tests import public_fakes as F
from webui.public import build, outlook, pages, playoffs, playoffs_page, render, site
from webui.public.playoffs import TeamOdds
from webui.public.team_meta import EAST, TEAM_META, WEST


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")


def _pages(db):
    v = build.load_view(db.run, F.NOW)
    return v, {p.path: p for p in pages.build_pages(v)}


def _text(html):
    return re.sub(r"<[^>]+>", "", html)


@pytest.mark.parametrize("p,want", [
    (0.0, "0%"), (0.0001, "<1%"), (0.00499, "<1%"), (0.005, "1%"), (0.0149, "1%"), (0.015, "2%"),
    (0.5, "50%"), (0.9849, "98%"), (0.9949, "99%"), (0.995, ">99%"), (0.9999, ">99%"), (1.0, "100%"),
])
def test_fmt_odds(p, want):
    assert playoffs_page.fmt_odds(p) == want


def test_page_copy_and_seed_source():
    v, ps = _pages(F.scenario("sc"))
    p = ps["/playoffs/"]
    t = _text(p.body)
    assert "依 Elo 模擬 10,000 次" in t
    d = playoffs_page.schedule_date(v)
    assert f"賽程資料更新：{d.month}/{d.day}" in t
    assert d == dt.date(2026, 12, 16)                    # ET date of the data (fetched 14:30Z)
    assert "隨機浮動" in t and "隨機" in t and "破同分" in t
    assert "球季前段" in t and "實際約 88% 進季後賽" in t   # known early-season limit, stated on the page
    assert "每場比賽頁面" in t                             # separate from the per-game predictions
    assert p.crumbs == [("首頁", "/"), ("季後賽對戰表", None)] and p.lastmod == d
    assert "%" not in p.description and p.indexable
    assert 'href="/team/bos/"' in p.body
    assert p.body.count("<table") == 2


def test_page_numbers_match_simulation_with_documented_seed(full_sims):
    v, ps = _pages(F.scenario("sc"))
    odds = playoffs.simulate(v.season_games, v.all_final, v.current_season,
                             playoffs.ratings_now(v.all_final, season=v.current_season), n=10000, seed=20261216,
                             sigma_full=playoffs.estimate_sigma_full(v.all_final, v.current_season))
    top = max(odds, key=lambda t: odds[t].title)
    body = ps["/playoffs/"].body
    assert playoffs_page.fmt_odds(odds[top].title) in body
    # same data -> byte-identical page
    _v2, ps2 = _pages(F.scenario("sc"))
    assert ps2["/playoffs/"].body == body


def test_omitted_when_no_remaining_regular_season_games():
    db = F.scenario("sc")
    db.games = [g for g in db.games if g["status"] == "final" and not g["score_suspect"]]   # suspect = still to play
    _v, ps = _pages(db)
    assert "/playoffs/" not in ps
    db2 = F.scenario("sc")
    db2.games = [g for g in db2.games if g["status"] == "final"]
    assert "/playoffs/" in _pages(db2)[1]


def test_empty_season_page_is_omitted_or_valid():
    db = F.scenario("none", with_live=False)
    db.games = []
    v, ps = _pages(db)
    assert "/playoffs/" not in ps


def test_none_mode_still_has_page():
    _v, ps = _pages(F.scenario("none", with_live=False))
    assert "/playoffs/" in ps


def test_page_in_sitemap_and_links_ok(tmp_path):
    out = tmp_path / "site_public"
    build.build(F.scenario("sc").run, out, F.NOW)
    assert build.check_site(out) == []
    assert "/playoffs/</loc>" in (out / "sitemap.xml").read_text()


def test_forbidden_words_absent():
    _v, ps = _pages(F.scenario("sc"))
    t = _text(ps["/playoffs/"].body)
    assert not [w for w in site.FORBIDDEN_COPY if w in t]
    assert not [w for w in site.WARNINGS if w in t]


# ---------------------------------------------------------------- synthetic odds: bracket, conclusion, movers
def _odds(east, west):
    """Playoff chances by conference, in order of expected wins (60, 58, ...); later rounds are halves."""
    out = {}
    for conf, ps in ((EAST, east), (WEST, west)):
        teams = sorted(t for t in TEAM_META if TEAM_META[t][0] == conf)
        assert len(ps) == len(teams) == 15
        for i, (t, p) in enumerate(zip(teams, ps)):
            out[t] = TeamOdds(10, 10, 60.0 - 2 * i, p, p / 2, p / 4, p / 8, p / 16)
    return out


SAFE = [1.0] * 8 + [0.0] * 7
CLOSE = [1.0, 1.0, 0.97, 0.95, 0.9, 0.7, 0.6, 0.55, 0.5, 0.45, 0.2, 0.1, 0.05, 0.03, 0.0]     # 5 safe, 6 in between


@pytest.mark.parametrize("east,west,want", [
    (SAFE, SAFE, "兩區各有 8 隊進季後賽的機率在 90% 以上，其他隊都在 10% 以下。"),
    (CLOSE, CLOSE, "西區季後賽最後 3 席有 6 隊在爭，東區最後 3 席有 6 隊在爭。"),
    (SAFE, CLOSE, "西區季後賽最後 3 席有 6 隊在爭；東區有 8 隊進季後賽的機率在 90% 以上，其他隊都在 10% 以下。"),
    ([8 / 15] * 15, SAFE, "西區有 8 隊進季後賽的機率在 90% 以上，其他隊都在 10% 以下；東區 8 席有 15 隊在爭。"),
    (SAFE, [8 / 15] * 15, "西區季後賽 8 席有 15 隊在爭；東區有 8 隊進季後賽的機率在 90% 以上，其他隊都在 10% 以下。"),
])
def test_conclusion_is_true_in_every_state(east, west, want):
    assert playoffs_page.conclusion(_odds(east, west))[0] == want


def test_conclusion_when_few_teams_are_in_between():
    names = [render.team_name(t) for t in sorted(t for t in TEAM_META if TEAM_META[t][0] == WEST)]
    one_left = [1.0] * 7 + [0.8, 0.1, 0.1] + [0.0] * 5              # 1 spot, 1 team between 10% and 90%
    lead, named = playoffs_page.conclusion(_odds(SAFE, one_left))
    assert lead.startswith(f"西區季後賽最後 1 席還沒定，機率最高的是{names[7]}；") and named == ""
    full = [0.95] * 8 + [0.3, 0.1] + [0.0] * 5                      # 8 teams at 90%+, one more still alive
    lead, named = playoffs_page.conclusion(_odds(SAFE, full))
    assert lead.startswith(f"西區已有 8 隊進季後賽的機率在 90% 以上，{names[8]}還有機會；") and named == ""


def test_conclusion_uses_the_displayed_percent():
    # 89.6% is shown as 90%, 10.4% as 10%: neither may be called "in between"
    ps = [1.0] * 7 + [0.896, 0.104] + [0.0] * 6
    assert playoffs_page.conclusion(_odds(ps, ps))[0].startswith("兩區各有 8 隊")
    _lead, named = playoffs_page.conclusion(_odds(CLOSE, SAFE))
    assert named.count("、") == 6 and "高於 10%、低於 90%" in named     # 5 between 6 names, 1 in the rule


def test_bracket_seeds_by_expected_wins_and_advances_the_likelier_feeder():
    odds = _odds(CLOSE, SAFE)
    e = sorted(t for t in TEAM_META if TEAM_META[t][0] == EAST)      # projected order by construction
    # the 5th team reaches round 2 more often than the 4th, the 3rd the conference final more often than the 2nd
    odds[e[4]] = TeamOdds(10, 10, odds[e[4]].exp_w, 0.9, 0.6, 0.1, 0.0, 0.0)
    odds[e[2]] = TeamOdds(10, 10, odds[e[2]].exp_w, 0.97, 0.5, 0.45, 0.0, 0.0)
    rounds, rest = playoffs_page.bracket(odds, EAST)
    assert rounds[0] == [e[k] for k in (0, 7, 3, 4, 2, 5, 1, 6)]
    assert rounds[1] == [e[0], e[4], e[2], e[1]]
    assert rounds[2] == [e[0], e[2]]
    assert rest == e[8:]
    # all level: the higher seed goes on
    flat = playoffs_page.bracket({t: TeamOdds(0, 0, 41.0 - i / 100, 0.5, 0.0, 0.0, 0.0, 0.0)
                                  for i, t in enumerate(sorted(TEAM_META))}, EAST)[0]
    assert flat[1] == [flat[0][0], flat[0][2], flat[0][4], flat[0][6]] and flat[2] == [flat[0][0], flat[0][6]]


def test_tree_slots_show_the_chance_of_their_own_round():
    odds = _odds(CLOSE, CLOSE)
    tree = playoffs_page._tree(odds)
    sides = re.findall(r'<section class="side \w".*?</section>', tree, re.S)
    assert [re.search(r"<h3>(.*?)</h3>", s).group(1) for s in sides] == [WEST, EAST]
    for conf, s in zip((WEST, EAST), sides):
        rounds, rest = playoffs_page.bracket(odds, conf)
        want = [(t, odds[t].playoff) for t in rounds[0]] + [(t, odds[t].r2) for t in rounds[1]] \
            + [(t, odds[t].conf_final) for t in rounds[2]] + [(t, odds[t].playoff) for t in rest[:3]]
        got = re.findall(r'<a class="sl" href="/team/(\w+)/".*?<b class="n">(.*?)</b></a>', s)
        assert [(a.upper(), html.unescape(p)) for a, p in got] == [(t, playoffs_page.fmt_odds(p)) for t, p in want]
        assert [int(x) for x in re.findall(r'class="sn n">(\d+)<', s)] == [1, 8, 4, 5, 3, 6, 2, 7]
        labels = re.findall(r'aria-label="([^"]*)"', s)[1:]
        assert len(labels) == 17 and labels[0].startswith("第 1 名 ")
        assert "打進第二輪機率" in labels[8] and "打進分區冠軍賽機率" in labels[12]
    t = _text(tree)
    assert "名次依預期勝場排" in t and "較可能走到那一輪的一隊" in t
    assert "沒有計入傷兵" in t and "實際約 88% 進季後賽" in t and "附加賽" in t
    assert tree.index("沒有計入傷兵") > tree.rindex('class="side')       # right under the bracket


def test_champion_block_hides_a_runner_up_without_a_chance():
    odds = {t: TeamOdds(0, 0, 41.0, 0.5, 0.0, 0.0, 0.0, 1.0 if t == "BOS" else 0.0) for t in TEAM_META}
    assert "其次" not in playoffs_page._champion(odds)
    assert "其次是" in playoffs_page._champion(_odds(CLOSE, CLOSE))


def test_movers_section():
    now, prev = _odds(CLOSE, CLOSE), _odds(CLOSE, CLOSE)
    day = dt.date(2026, 12, 21)
    mk = lambda pr, d: outlook.Outlook(now=now, prev=pr, last_day=d, trend={}, swings={})   # noqa: E731
    assert "沒有球隊的變動達到 3 個百分點" in _text(playoffs_page._movers(mk(prev, day)))
    assert playoffs_page._movers(mk(None, None)) == ""                 # nothing played yet
    part = outlook.Outlook(now=now, prev=prev, last_day=day, trend={}, swings={}, unfinished=2)
    assert "這天還有 2 場沒有賽果" in _text(playoffs_page._movers(part))
    assert "沒有賽果" not in _text(playoffs_page._movers(mk(prev, day)))
    a, b = sorted(t for t in TEAM_META if TEAM_META[t][0] == EAST)[5:7]    # 70% and 60% now
    prev[a] = TeamOdds(10, 10, 50.0, 0.5, 0, 0, 0, 0)
    prev[b] = TeamOdds(10, 10, 50.0, 0.68, 0, 0, 0, 0)
    t = _text(playoffs_page._movers(mk(prev, day)))
    assert t.startswith("12/21 的比賽讓誰變最多")
    assert t.index(f"{render.team_name(a)}50% 變 70%升 20 個百分點") < t.index(f"{render.team_name(b)}68% 變 60%降 8 個百分點")


def test_title_and_description_lead_with_the_bracket():
    _v, ps = _pages(F.scenario("sc"))
    p = ps["/playoffs/"]
    assert p.title.startswith("NBA 季後賽機率與對戰表 2026-27") and "奪冠機率每日更新" in p.title
    assert p.description.startswith("NBA 季後賽對戰表") and "奪冠機率" in p.description and "每日更新" in p.description
    assert re.search(r"<h1>(.*?)</h1>", p.body).group(1) == "NBA 季後賽對戰表 2026-27"
    assert "這是預估對戰，不是目前排名" in p.body
    assert "<script" not in p.body and p.body.count('class="sl"') == 34
    assert ">季後賽對戰表與奪冠機率</a>" in ps["/"].body


def test_site_builds_when_an_unresolved_game_outlives_the_regular_season(tmp_path):
    """After the first play-in final the page is gone; nothing may still link to it (a dead link fails the build)."""
    db = F.scenario("sc")
    db.games.append(F.game_row(7777, "MIA", "ORL", F.NOW.date() - dt.timedelta(days=1),
                               F.NOW - dt.timedelta(hours=16), "final", 99, 90, season_type="playin"))
    v, ps = _pages(db)
    assert playoffs.has_remaining(v.season_games, v.current_season) and "/playoffs/" not in ps
    assert not [p for p, page in ps.items() if 'href="/playoffs/"' in page.body]
    out = tmp_path / "site"
    build.build(db.run, out, F.NOW)
    assert build.check_site(out) == []


def test_outlook_is_computed_once_per_build(monkeypatch):
    calls = []
    real = outlook.compute_outlook
    monkeypatch.setattr(outlook, "compute_outlook", lambda v: calls.append(1) or real(v))
    _pages(F.scenario("sc"))
    assert calls == [1]
