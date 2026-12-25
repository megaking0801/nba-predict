"""Daily guess-the-team game (webui/public/guess.py, guess_page.py): synthetic seasons, no DB."""
from __future__ import annotations

import datetime as dt
import json
import re
from collections import Counter
from dataclasses import replace

import pytest

from tests import public_fakes as F
from tests.test_public_outlook import NOW, SEASON, TODAY, day, mk, season, view
from webui.public import build, guess as G, guess_page as P, site
from webui.public.stats import taipei

TPE = taipei(NOW).date()


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


@pytest.fixture(autouse=True)
def started(monkeypatch):
    monkeypatch.setattr(G, "EPOCH", TPE - dt.timedelta(days=5))


@pytest.fixture(scope="module")
def games():
    return season()


def test_answers_cover_every_team_and_do_not_come_back_soon():
    seq = [G.answer(n) for n in range(1, 1201)]
    for c in range(0, 1200, 30):
        assert sorted(seq[c:c + 30]) == G.TEAMS
    last = {}
    for i, t in enumerate(seq):
        assert i - last.get(t, -999) > G.APART
        last[t] = i
    assert seq[:30] != seq[30:60]


def test_name_groups_hold_known_teams_once():
    listed = [t for ts in G.NAME_KIND.values() for t in ts]
    assert len(listed) == len(set(listed)) and set(listed) <= set(G.TEAMS)


def test_every_team_gets_five_clues_of_different_topics(games):
    f = G.Facts(view(games), TPE, SEASON)
    assert f.ready
    topic = {fn: name for level in G.LEVELS for name, fn in level}
    assert len(topic) >= 20
    for n in range(1, 43):
        for t in G.TEAMS:
            cs = G.clues(f, t, n)
            assert len(cs) == G.TRIES == len(set(cs))
            assert not [w for w in site.FORBIDDEN_COPY for c in cs if w in text(c)]
            assert "None" not in "".join(cs)
    assert all(len({name for name, _ in level}) > 1 for level in G.LEVELS)


def test_the_kind_of_clue_changes_from_day_to_day(games):
    f = G.Facts(view(games), TPE, SEASON)
    def shape(n):
        return [re.sub(r"[\d.–/:]+", "", text(c)) for c in G.clues(f, "BOS", n)]
    changed = [sum(a != b for a, b in zip(shape(n), shape(n + 1))) for n in range(1, 61)]
    assert min(changed) >= 2 and sum(changed) / len(changed) > 3.5


def test_a_clue_never_names_the_answer(games):
    f = G.Facts(view(games), TPE, SEASON)
    for t in G.TEAMS:
        for level in G.LEVELS:
            for _, fn in level:
                assert P.team_name(t) not in text(fn(f, t) or "")


def test_clue_values():
    rows = [mk(1, "BOS", "NYK", day(1), 30), mk(2, "NYK", "BOS", day(2), 4), mk(3, "BOS", "NYK", day(3), 5), mk(4, "MIA", "BOS", day(6), 12)]
    f = G.Facts(view(rows), day(8), SEASON)
    say = lambda fn, t="BOS": re.sub(r"\s", "", re.sub(r"<[^>]+>", "", fn(f, t) or ""))
    assert say(G.biggest_win) == "贏最多的一場，贏了30分" and say(G.biggest_loss) == "輸最多的一場，輸了12分"
    assert say(G.head_to_head) == "對尼克2勝1敗" and say(G.record) == "戰績2勝2敗"
    assert say(G.home_record) == "主場2勝0敗" and say(G.away_record) == "客場0勝2敗"
    assert say(G.second_nights) == "連兩天比賽的第二天，1勝1敗"
    assert G.close_games(f, "BOS") is None                                   # only two such games
    assert "客場輸熱火" in say(G.last_game)
    assert say(G.neighbour, "LAL") == "同一個城市還有另一隊" == say(G.neighbour, "NYK")
    assert say(G.city, "DEN") == "主場在丹佛" and say(G.first_character, "PHI") == "中文隊名3個字，第一個是「7」"
    assert say(G.rivals, "BOS") == "同組的其他4隊：籃網、尼克、76人、暴龍"
    assert not f.ready


def test_a_day_uses_only_games_that_are_over_when_it_starts(games):
    v = view(games)
    p = G.puzzle(v, TPE)
    assert p.until <= TPE - dt.timedelta(days=2)
    late = [mk(9000 + i, t, "BOS" if t != "BOS" else "NYK", TPE - dt.timedelta(days=1), 60) for i, t in enumerate(G.TEAMS[:4])]
    assert G.puzzle(view(list(games) + late), TPE) == p                      # same question in every build of the day


def test_next_game_starts_today_in_taiwan_and_skips_postponed_ones(games):
    v = view(games)
    f = G.Facts(v, TPE, SEASON)
    assert G.next_game(f, "BOS").startswith(f"{TPE.month}/{TPE.day} 起第一場：")
    off = [replace(g, status="live", status_raw="Postponed") if g.status == "scheduled" else g for g in v.season_games]
    v2 = view([g for g in off])
    v2.season_games = off
    assert G.next_game(G.Facts(v2, TPE + dt.timedelta(days=3), SEASON), "BOS") is None


def test_early_in_a_season_it_uses_the_season_before(games):
    old = [replace(g, season="2025-26", game_date_et=g.game_date_et - dt.timedelta(days=365), bdl_id=g.bdl_id + 50000)
           for g in games if g.status == "final"]
    now = [mk(1, "BOS", "NYK", day(1), 5), mk(2, "LAL", "BOS", TODAY)]
    p = G.puzzle(view(old + now), TPE)
    assert p.season == "2025-26" and not any("起第一場" in c for c in p.clues)
    assert G.puzzle(view(now), TPE) is None and P.guess_page(view(now)) is None


def _bracket(year, champion="BOS", loser="LAL", last=4):
    """64 filler games between two East teams and a final series of `last` wins."""
    s, d = f"{year}-{(year + 1) % 100}", dt.date(year + 1, 4, 20)
    gs = [mk(year * 1000 + i, "NYK", "MIA", d + dt.timedelta(days=i // 2), 5, season=s, st="playoffs") for i in range(64)]
    return gs + [mk(year * 1000 + 100 + i, champion, loser, d + dt.timedelta(days=40 + i), 5, season=s, st="playoffs") for i in range(last)]


def test_titles_count_only_finished_playoffs_and_include_the_newest(games):
    past = [g for y in range(2020, 2025) for g in _bracket(y)]
    f = G.Facts(view(list(games) + past + _bracket(2025, last=3)), TPE, SEASON)
    assert text(G.titles(f, "BOS")).replace(" ", "") == "最近5季，拿過5次總冠軍" and G.titles(f, "LAL") is None
    f = G.Facts(view(list(games) + past + _bracket(2025)), TPE, "2025-26")
    assert text(G.titles(f, "BOS")).replace(" ", "") == "最近6季，拿過6次總冠軍"
    assert "打進季後賽6次" in text(G.playoff_years(f, "LAL")).replace(" ", "")


def test_after_the_regular_season_nothing_is_said_about_now(games):
    done = [g for g in games if g.status == "final"]
    po = mk(7777, "BOS", "NYK", TPE - dt.timedelta(days=3), 5, st="playin")
    f = G.Facts(view(done + [po]), TPE, SEASON)
    assert f.closed and all(fn(f, t) is None for fn in (G.streak, G.next_game, G.strength_rank) for t in G.TEAMS)
    assert G.last_ten(f, "BOS").startswith("例行賽最後 10 場") and len(G.clues(f, "BOS", 3)) == G.TRIES
    assert G.last_ten(G.Facts(view(done), TPE, SEASON), "BOS").startswith("近 10 場")


def test_the_colour_sample_does_not_match_a_button(games):
    from webui.public.render import badge_colors
    f = G.Facts(view(games), TPE, SEASON)
    assert not {badge_colors(t)[0].upper() for t in G.TEAMS} & {c.upper() for c in G.SAMPLES.values()}
    assert {G.colour(f, t) for t in ("CHI", "MIA", "POR")} == {G.colour(f, "HOU")}


def test_no_puzzle_before_the_first_day(games, monkeypatch):
    monkeypatch.setattr(G, "EPOCH", TPE + dt.timedelta(days=1))
    assert P.guess_page(view(games)) is None and not P.has_guess(view(games))


def _data(body):
    return json.loads(re.search(r"var P=(\[.*?\]),T=\[\[", body, re.S).group(1))


def test_page_carries_yesterday_today_and_two_more_days(games):
    p = P.guess_page(view(games))
    ps = _data(p.body)
    assert [x["d"] for x in ps] == [(TPE - dt.date(1970, 1, 1)).days + k for k in (-1, 0, 1, 2)]
    assert [G.TEAMS[(x["a"] - x["n"]) % 30 * 13 % 30] for x in ps] == [G.answer(x["n"]) for x in ps]     # as the script reads it
    assert p.body.count("data-t=") == 30 and p.body.count("<script") == 2 and "%" not in p.description
    assert p.body.count("</script") == 2 and p.body.endswith("</script>")          # nothing in the clues closes a script early


def test_static_part_shows_one_clue_and_yesterdays_answer_only(games):
    v = view(games)
    static = P.guess_page(v).body.split("<script")[0]
    today, before = G.puzzle(v, TPE), G.puzzle(v, TPE - dt.timedelta(days=1))
    assert static.count("猜錯就打開") == 4 and today.clues[0] in static and today.clues[4] not in static
    assert f"第 {before.number} 題" in static and P.team_name(before.answer) in static.split("上一題的答案")[1]
    first = Counter(re.findall(r'href="/team/([a-z]{3})/"', static))
    assert set(first) == {before.answer.lower()}


def test_first_day_has_no_answer_from_the_day_before(games, monkeypatch):
    monkeypatch.setattr(G, "EPOCH", TPE)
    body = P.guess_page(view(games)).body
    assert "上一題的答案</h2><p>第 0" not in body and "第 1 題" in body and len(_data(body)) == 3


def test_whole_site_with_the_game_has_no_dead_links(games, tmp_path):
    from webui.public import pages
    out = tmp_path / "site"
    out.mkdir()
    build.write_site(pages.build_pages(view(games)), out)
    assert build.check_site(out) == [] and (out / "guess/index.html").exists()
    home = (out / "index.html").read_text(encoding="utf-8")
    assert '<a href="/guess/">猜球隊</a>' in home and "今天的猜球隊" in home


def test_small_data_builds_without_the_page(tmp_path):
    out = tmp_path / "site"
    build.build(F.scenario("sc").run, out, F.NOW)
    assert not (out / "guess").exists() and 'href="/guess/"' not in (out / "index.html").read_text(encoding="utf-8")
    assert build.check_site(out) == []


def test_menu_shows_the_game_only_when_the_page_exists():
    from webui.public import render
    assert ("/guess/", "猜球隊") in render._header_nav(True, frozenset({"/guess/"}))
    assert ("/guess/", "猜球隊") not in render._header_nav(True, frozenset())
