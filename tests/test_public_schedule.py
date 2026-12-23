"""Schedule pages (webui/public/schedule.py, schedule_page.py): synthetic schedules, no DB."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import replace

import pytest

from jobs.ratings import Elo
from tests import public_fakes as F
from tests.test_public_fan_blocks import live
from tests.test_public_outlook import NOW, TODAY, UTC, day, mk, season, view
from webui.public import hardest as H, build, schedule as S, schedule_page as P, site
from webui.public.render import split_pct


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


@pytest.fixture(scope="module")
def games():
    return season()


def pages(v, page_ids=frozenset()):
    ps = {p.path: p for p in P.schedule_pages(v, set(page_ids), H.current(v))}
    for p in ps.values():
        assert not [w for w in site.FORBIDDEN_COPY if w in text(p.body)], p.path
        assert "%" not in p.description and "None" not in p.body
    return ps


# ---------------------------------------------------------------- data
def test_days_and_clocks_are_taiwan_time():
    g = replace(mk(1, "LAL", "BOS", dt.date(2026, 12, 24)), tipoff_utc=dt.datetime(2026, 12, 25, 3, 30, tzinfo=UTC))
    noon = replace(mk(2, "NYK", "LAL", dt.date(2026, 12, 25)), tipoff_utc=dt.datetime(2026, 12, 25, 17, 0, tzinfo=UTC))
    unknown = replace(mk(3, "LAL", "MIA", dt.date(2026, 12, 28)), tipoff_utc=None)
    its = S.items(view([g, noon, unknown]), "LAL", Elo())
    assert [(i.day.isoformat(), i.clock, i.home, i.opp) for i in its] == [
        ("2026-12-25", "11:30", True, "BOS"), ("2026-12-26", "01:00", False, "NYK"), ("2026-12-28", None, True, "MIA")]
    assert [i.second_night for i in its] == [False, True, False]


def test_a_published_prediction_wins_over_the_estimate_and_both_teams_add_up():
    g, later = mk(1, "LAL", "BOS", TODAY), mk(2, "BOS", "LAL", TODAY + dt.timedelta(days=9))
    v = view([g, later])
    v.window_live = [live(g, p=0.685)]
    lal, bos = S.items(v, "LAL", Elo()), S.items(v, "BOS", Elo())
    assert lal[0].published and lal[0].p == 0.685 and lal[0].pct == split_pct(0.685)[0]
    assert not lal[1].published and lal[1].p == pytest.approx(1 - Elo().expected_home_win("BOS", "LAL"))
    assert [a.pct + b.pct for a, b in zip(lal, bos)] == [100, 100]
    v.mode = "none"
    assert not S.items(v, "LAL", Elo())[0].published


def test_results_and_games_that_are_neither_ahead_nor_decided():
    rows = [mk(1, "LAL", "BOS", day(1), 7), mk(2, "BOS", "LAL", day(3), 7), mk(3, "LAL", "MIA", day(5), 3, suspect=True),
            mk(4, "LAL", "NYK", day(7), status="live"),
            replace(mk(5, "LAL", "CHI", TODAY, status="live"), tipoff_utc=NOW - dt.timedelta(hours=1)),
            replace(mk(6, "LAL", "DEN", TODAY), tipoff_utc=NOW - dt.timedelta(minutes=5)),
            replace(mk(7, "LAL", "UTA", TODAY, status="live"), tipoff_utc=NOW - dt.timedelta(hours=1), status_raw="Postponed"),
            mk(8, "LAL", "SAC", TODAY + dt.timedelta(days=3), status="live")]
    v = view(rows)
    its = S.items(v, "LAL", Elo())
    assert [i.won for i in its] == [True, False] + [None] * 6 and all(i.p is None for i in its)
    assert [P._state(i, v) for i in its[2:]] == ["比分待確認", "延期或未定", "進行中", "已開賽", "延期或未定", "延期或未定"]
    assert P._score(its[0]) == "107–100" and P._score(its[1]) == "100–107"


def test_difficulty_puts_the_strongest_opponents_first():
    teams, elo = sorted(P.TEAM_NAME_CH), Elo()
    rows = [mk(100 + n, teams[n], teams[n + 1], TODAY) for n in range(0, 30, 2)]
    for _ in range(12):
        elo.update(teams[1], teams[5], 20)
    hard = H.rows(view(rows), elo)
    order = [r.abbr for r in hard]
    assert order[-1] == teams[4]                                       # at home against the worst team
    assert min((teams[n] for n in range(0, 30, 2)), key=order.index) == teams[0]       # hosts: against the best team
    assert P.difficulty_text(order[0], hard) == "剩下的賽程在 30 隊中第 1 難。"
    assert P.difficulty_text(order[-1], hard) == "剩下的賽程在 30 隊中第 1 輕鬆。"
    assert P.difficulty_text(order[0], hard[:9]) == ""


# ---------------------------------------------------------------- pages
def test_every_game_is_in_both_the_calendar_and_the_list(games):
    v = view(games)
    body = pages(v)["/team/lal/schedule/"].body
    n = sum("LAL" in (g.home, g.away) for g in v.season_games)
    assert len(re.findall(r'<div class="g[ "]', body)) == n == body.count('class="sch-d"')
    assert body.count(" nx\"") == 1 and body.count("class=nx") == 1
    cal = re.findall(r'<ol class="sch-c">(.*?)</ol>', body, re.S)
    assert all(c.count("<li") % 7 == 0 for c in cal)


def test_the_phone_list_starts_with_the_next_game(games):
    body = pages(view(games))["/team/lal/schedule/"].body
    first = re.search(r'<ol class="sch-l">(.*?)</ol>', body, re.S).group(1)
    assert first.startswith("<li class=nx>") and first.count("這個月打完的") == 1
    assert first.index("這個月打完的") > first.rindex('class="sch-p n"')


def test_two_games_on_one_taiwan_day_are_both_shown():
    rows = season(rounds=40)
    a = replace(mk(1, "LAL", "BOS", dt.date(2027, 1, 5)), tipoff_utc=dt.datetime(2027, 1, 6, 1, 0, tzinfo=UTC))
    b = replace(mk(2, "MIA", "LAL", dt.date(2027, 1, 6)), tipoff_utc=dt.datetime(2027, 1, 6, 15, 0, tzinfo=UTC))
    body = pages(view(rows + [a, b]))["/team/lal/schedule/"].body
    assert re.search(r'<span class="cd n">6</span><div class="g h[^>]*>.*?09:00.*?</div><div class="g">?.*?23:00', body, re.S)


def test_headline_names_the_next_game(games):
    v = view(games)
    nxt = next(i for i in S.items(v, "LAL", Elo()) if i.p is not None)
    t = text(pages(v)["/team/lal/schedule/"].body)
    assert f"下一場：台灣時間 {nxt.day.month}/{nxt.day.day}（" in t and f"{nxt.clock}，" in t


def test_league_page_shows_seven_days_from_the_first_game(games):
    v = view(games)
    p = pages(v)["/schedule/"]
    assert p.body.count('class="sch-l all"') == 7 and p.body.count("sch-b") == 7 * 15
    assert "下一個比賽日" not in text(p.body) and "還有 15 場" not in text(p.body)      # tips off 08:30 tomorrow, Taipei
    assert "明天 11/25（三）有 15 場，第一場 08:30 開打" in text(p.body)
    assert len(set(re.findall(r'href="(/team/[a-z]{3}/schedule/)"', p.body))) == 30


def test_links_go_to_a_game_page_only_when_it_exists(games):
    v = view(games)
    g = next(g for g in v.season_games if g.status == "scheduled" and "LAL" in (g.home, g.away))
    assert "/game/" not in pages(v)["/team/lal/schedule/"].body
    assert f"/game/{g.bdl_id}-" in pages(v, {g.bdl_id})["/team/lal/schedule/"].body


def test_after_the_last_game_it_shows_results_only():
    done = [g for g in season() if g.status == "final"]
    ps = pages(view(done))
    t = text(ps["/team/lal/schedule/"].body)
    assert "目前沒有排定的下一場比賽" in t and "預估贏" not in t and "難" not in t
    assert "目前沒有排定的比賽" in text(ps["/schedule/"].body)


def test_playoff_games_are_named():
    done = [g for g in season() if g.status == "final"]
    body = pages(view(done + [mk(1, "LAL", "DEN", TODAY, st="playoffs")]))["/team/lal/schedule/"].body
    assert "主場，季後賽" in text(body)


def test_no_schedule_means_no_pages_and_no_links():
    assert P.schedule_pages(view([]), set(), []) == []
    assert P.schedule_pages(view([mk(1, "LAL", "DEN", TODAY)]), set(), []) == []


def test_build_has_the_pages_and_no_dead_links(tmp_path):
    out = tmp_path / "site"
    build.build(F.scenario("sc").run, out, F.NOW)
    assert (out / "schedule/index.html").exists() == ("/schedule/</loc>" in (out / "sitemap.xml").read_text(encoding="utf-8"))
    assert build.check_site(out) == []
