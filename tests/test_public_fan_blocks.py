"""Home watch block (home_watch.py) and team outlook block (team_outlook.py): every state, synthetic data, no DB."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import replace

import pytest

from tests.public_fakes import TEAMS
from tests.test_public_outlook import NOW, OPEN, SEASON, TODAY, day, mk, season, view
from webui.public import home_watch as H
from webui.public import outlook as O
from webui.public import pages, site
from webui.public import team_outlook as T
from webui.public.model import LiveGame, Pred
from webui.public.playoffs import TeamOdds
from webui.public.team_meta import EAST, TEAM_META


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html))


def ok_copy(html):
    t = text(html)
    assert not [w for w in site.FORBIDDEN_COPY + ["領先", "·", "・", "→", "None", "nan"] if w in t], t


# ---------------------------------------------------------------- home
TAIPEI_DAY = TODAY + dt.timedelta(days=1)       # the evening games of ET today
WIDE, FLAT = O.Swing(0.6, 0.4), O.Swing(0.5, 0.49)


def live(g, p=0.6, eligible=True):
    return LiveGame(g, Pred("margin_sc", "v1", None, 2.0, 12.0, p, eligible, True), None, None)


def odds(p):
    return TeamOdds(10, 10, 41.0, p, 0.3, 0.2, 0.1, 0.05)


def outlook(swings):
    return O.Outlook({t: odds(0.5) for t in TEAMS}, None, None, {}, swings)


def watch(lgs, swings=None, mode="sc", others=()):
    v = replace(view([]), mode=mode)
    games = [lg.game for lg in lgs] + list(others)
    o = outlook(swings) if swings is not None else None
    w = H.pick(v, games, {lg.game.bdl_id: lg for lg in lgs}, TAIPEI_DAY, o)
    return w, H.block(w, o, True) if w else ""


A, B = mk(1, "BOS", "NYK", TODAY), mk(2, "LAL", "DEN", TODAY)


def test_most_worth_watching_shows_both_teams_after_a_win_and_a_loss():
    w, h = watch([live(A, 0.6), live(B, 0.6)], {1: (WIDE, FLAT), 2: (FLAT, FLAT)})
    t = text(h)
    assert w.lg.game is A and t.startswith("明天最值得看：尼克對塞爾提克台北時間 08:30 開打，明天共 2 場")
    assert "塞爾提克現在有 50% 機會進季後賽贏這場60%輸這場40%" in t
    assert "尼克現在有 50% 機會進季後賽這場輸贏影響很小" in t          # one point of difference is not shown
    assert "以 12 分差試算" in t and "沒有計入傷兵" in t and f'href="{pages.game_path(A)}"' in h
    assert h.count("<h1>") == 1
    ok_copy(h)


def test_a_game_that_moves_the_odds_beats_a_closer_one_that_does_not():
    w, _ = watch([live(A, 0.9), live(B, 0.5)], {1: (WIDE, FLAT), 2: (FLAT, FLAT)})
    assert w.lg.game is A and w.matters


@pytest.mark.parametrize("swings", [None, {}, {1: (FLAT, FLAT), 2: (FLAT, FLAT)}])
def test_without_a_visible_effect_it_only_claims_the_closest_game(swings):
    w, h = watch([live(A, 0.7), live(B, 0.55)], swings)
    t = text(h)
    assert w.lg.game is B and not w.matters and t.startswith("明天勝率最接近：金塊對湖人")
    assert "季後賽" not in t and "傷兵" not in t and 'class="duel flat"' in h
    ok_copy(h)


def test_single_game_and_started_games():
    _, h = watch([live(A)], {1: (WIDE, WIDE)})
    assert text(h).startswith("明天只有一場：尼克對塞爾提克") and "共" not in text(h).split("這場的勝率")[0]
    going = replace(mk(3, "MIA", "ORL", TODAY, status="live"), tipoff_utc=A.tipoff_utc - dt.timedelta(hours=1))
    _, h = watch([live(A)], {1: (WIDE, WIDE)}, others=[going])
    assert text(h).startswith("明天接下來最值得看：")


def test_a_game_without_a_time_or_a_postponed_one_does_not_distort_the_day():
    unknown = replace(mk(3, "MIA", "ORL", TODAY), tipoff_utc=None)
    _, h = watch([live(A)], {1: (WIDE, WIDE)}, others=[unknown])
    assert text(h).startswith("明天最值得看：") and "只有一場" not in text(h)      # the other game may be that day too
    off = replace(mk(3, "MIA", "ORL", TODAY, status="live"), status_raw="Postponed")
    _, h = watch([live(A), live(B)], {1: (WIDE, WIDE)}, others=[off])
    assert text(h).startswith("明天最值得看：") and "明天共 2 場" in text(h)
    _, h = watch([live(A)], {1: (WIDE, WIDE)}, others=[off])
    assert text(h).startswith("明天只有一場：")


def test_no_candidate_means_no_block():
    started = replace(A, tipoff_utc=NOW - dt.timedelta(minutes=1))
    unknown = replace(A, tipoff_utc=None)
    other_day = mk(4, "BOS", "NYK", TODAY + dt.timedelta(days=1))
    for lg in (live(A, eligible=False), live(started), live(unknown), live(other_day)):
        assert watch([lg], {})[0] is None
    assert watch([live(A)], {}, mode="none")[0] is None
    v = view([])
    assert H.pick(v, [A], {}, TAIPEI_DAY, None) is None and H.pick(v, [], {}, None, None) is None


def test_weaker_side_is_dimmed_except_in_a_coin_flip():
    assert '<b class="n lo">30%</b><b class="n">70%</b>' in watch([live(A, 0.7)])[1]
    assert "n lo" not in watch([live(A, 0.51)])[1]


# ---------------------------------------------------------------- team
EAST_TEAMS = sorted(t for t in TEAM_META if TEAM_META[t][0] == EAST)


@pytest.fixture(scope="module")
def games():
    return season()


def team_outlook(chances, prev=None, trend=None, swings=None, last_day=day(34)):
    """East teams get `chances` in order, with expected wins 60, 58, ...; everybody else 50%."""
    now = {t: odds(0.5) for t in TEAMS}
    now.update({t: replace(odds(p), exp_w=60.0 - 2 * i) for i, (t, p) in enumerate(zip(EAST_TEAMS, chances))})
    before = {**now, **{t: odds(p) for t, p in (prev or {}).items()}} if last_day else None
    return O.Outlook(now, before, last_day, trend or {}, swings or {})


CH = [1.0, 0.99, 0.95, 0.9, 0.8, 0.7, 0.6, 0.55, 0.5, 0.45, 0.25, 0.1, 0.02, 0.0, 0.0]


def test_answers_follow_the_displayed_percent():
    want = {1.0: "幾乎沒問題", 0.985: "幾乎沒問題", 0.984: "機會很大", 0.795: "機會很大", 0.6: "進得去的機會比較大",
            0.5: "一半一半", 0.41: "一半一半", 0.40: "還有救，但不容易", 0.15: "還有救，但不容易",
            0.03: "只剩一點機會", 0.02: "幾乎沒機會了", 0.0: "幾乎沒機會了"}
    assert {p: T.answer(p) for p in want} == want


def rungs(h):
    return [int(x) for x in re.findall(r'<span class="r n">(\d+)</span>', h)]


@pytest.mark.parametrize("place,want,above,below", [
    (1, range(1, 12), None, "再下面"), (3, range(1, 12), None, "再下面"), (4, range(2, 12), "第 1 名：", "再下面"),
    (8, range(6, 12), "前 5 名：", "再下面"), (9, range(6, 12), "前 5 名：", "再下面"), (11, range(6, 14), "前 5 名：", "再下面"),
    (15, range(6, 16), "前 5 名：", None)])
def test_ladder_always_shows_the_team_and_the_cut_line(place, want, above, below):
    o = team_outlook(CH)
    h = T._ladder(EAST_TEAMS[place - 1], o, None)
    assert rungs(h) == list(want) and h.count('class="me') == 1 and h.count('class="ct"') == 1
    t = text(h)
    assert (above in t) if above else ("名：" not in t)
    assert (below in t) if below else ("再下面" not in t)
    other = 9 if place <= 8 else 8
    gap = 2 * abs(place - other)
    assert f'預估比第 {other} 名{"多" if place < other else "少"}約 {gap} 勝' in t
    assert t.index("線以上是最可能進的 8 隊") > 0


def test_ladder_marks_the_next_opponent_and_a_level_neighbour():
    o = team_outlook(CH)
    o.now[EAST_TEAMS[8]] = replace(o.now[EAST_TEAMS[8]], exp_w=o.now[EAST_TEAMS[7]].exp_w - 0.4)
    t = text(T._ladder(EAST_TEAMS[7], o, EAST_TEAMS[8]))
    assert "和第 9 名預期勝場差不多" in t and t.count("下一場對手") == 1


def test_block_on_a_normal_day(games):
    a = EAST_TEAMS[10]
    v = view(games)
    g = T.next_game(v, a)
    sw = (WIDE, WIDE)
    trend = {a: [(TODAY - dt.timedelta(days=42), 0.74), (TODAY - dt.timedelta(days=21), 0.17), (TODAY, 0.25)]}
    h = T.block(a, v, team_outlook(CH, prev={a: 0.30}, trend=trend, swings={g.bdl_id: sw}), {g.bdl_id})
    t = text(h)
    assert "進得了季後賽嗎？" in t and "還有救，但不容易25%" in t and f"把剩下的賽程模擬 {T.N_SIMS:,} 次" in t
    assert "贏了約 60%，輸了約 40%，其他比賽也會影響。" in t and pages.game_path(g) in h
    assert "少 5 個百分點從 30% 降到 25%。" in t and "那天沒比賽" not in t      # every team plays every day here
    assert "整季預期40.0 勝目前 10 勝 10 敗" in t
    assert "最近六週最高 74%，最低 17%最高在 10/14，最低在 11/4。每 3 天算一次。" in t
    assert "沒算傷兵" in t and h.count("<h1>") == 1
    ok_copy(h)


def test_facts_without_data_are_left_out(games):
    a = EAST_TEAMS[0]
    v = view([g for g in games if g.game_date_et <= TODAY - dt.timedelta(days=1)])
    t = text(T.block(a, v, team_outlook(CH, last_day=None), set()))
    assert "下一場" not in t and "比賽前比" not in t and "能走多遠進第二輪 30%奪冠機率 5%。" in t
    assert "每一次都進季後賽" in t and "幾乎沒問題100%" in t
    zero = text(T.block(EAST_TEAMS[14], v, team_outlook(CH), set()))
    assert "沒有一次進季後賽" in zero and "幾乎沒機會了0%" in zero and "最近六週" not in zero
    assert "差不多變動不到 3 個百分點。" in zero


def test_change_on_a_day_off_and_next_game_far_away_or_without_time():
    a, b, c, d = EAST_TEAMS[:4]
    far = TODAY + dt.timedelta(days=9)
    v = view([mk(1, b, c, TODAY - dt.timedelta(days=1), 5), replace(mk(2, d, a, far), tipoff_utc=None)])
    o = team_outlook(CH, prev={a: 0.9}, last_day=TODAY - dt.timedelta(days=1))
    t = text(T.block(a, v, o, set()))
    assert "多 10 個百分點從 90% 升到 100%。" in t and "那天沒比賽，是別隊的結果造成的。" in t
    assert f"{(far + dt.timedelta(days=1)).month}/{(far + dt.timedelta(days=1)).day}，時間未定客場打" in t
    assert "贏了約" not in t and "看這場預測" not in t


def test_unfinished_games_are_mentioned_beside_the_change(games):
    v = view(games)
    for prev in ({}, {EAST_TEAMS[5]: 0.5}):
        o = replace(team_outlook(CH, prev=prev), unfinished=2)
        assert "這天還有 2 場沒有賽果。" in text(T._change_fact(EAST_TEAMS[5], v, o))


def test_last_weeks_cover_the_reported_change_and_end_on_the_last_game_day(games):
    v = view(games, today=TODAY + dt.timedelta(days=3), now=NOW + dt.timedelta(days=3))
    o = O.compute_outlook(v)
    for a in TEAMS:
        days, chances = zip(*o.trend[a])
        assert days[-2:] == (o.last_day - dt.timedelta(days=1), o.last_day)
        assert chances[-2:] == (o.prev[a].playoff, o.now[a].playoff)


def test_small_effect_gives_the_win_chance_instead(games):
    a = EAST_TEAMS[0]
    v = view(games)
    g = T.next_game(v, a)
    v = replace(v, window_live=[live(g, 0.7)])
    t = text(T._next_fact(a, v, team_outlook(CH, swings={g.bdl_id: (FLAT, FLAT)}), g, set()))
    assert "這場輸贏幾乎不影響季後賽機率。" in t and f"這場勝率 {70 if g.home == a else 30}%。" in t


def test_trend_label_early_in_the_season():
    a = EAST_TEAMS[9]
    o = team_outlook(CH, trend={a: [(OPEN, 0.7), (OPEN + dt.timedelta(days=9), 0.45)]})
    assert text(T._more_fact(a, o)).startswith("開季以來最高 70%，最低 45%")


def test_every_team_renders_from_a_real_outlook(games):
    v = view(games)
    o = O.compute_outlook(v)
    for a in TEAMS:
        h = T.block(a, v, o, set())
        assert h.count("<h1>") == 1 and h.count('class="me') == 1
        ok_copy(h)


def test_team_page_without_playoff_odds_keeps_the_plain_heading(games):
    v = view([g for g in games if g.status == "final"])
    p = pages.team_page("BOS", v, {}, set(), None)
    assert '<h1>塞爾提克 <span class="ab">BOS</span></h1>' in p.body and "季後賽" not in p.title + p.body
    assert SEASON in p.title
