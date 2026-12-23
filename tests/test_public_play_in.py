"""Play-in page (/play-in/): states over the season, copy, links. Synthetic schedules, no DB."""
from __future__ import annotations

import datetime as dt
import re

import pytest

from tests import public_fakes as F
from tests.test_public_outlook import TODAY, day, mk, season, view
from webui.public import build, play_in_page as P, site
from webui.public.render import team_name
from webui.public.seeding import DRAW, Tie, seeding
from webui.public.team_meta import EAST, WEST


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


@pytest.fixture(scope="module")
def played():
    return [g for g in season() if g.status == "final"]


def page(games, over=False):
    p = P.play_in_page(view(games), over)
    assert not [w for w in site.FORBIDDEN_COPY if w in text(p.body)] and "%" not in p.description
    return p


def four(games, conf):
    return seeding([g for g in games if g.season == "2026-27" and g.season_type == "regular"]).order[conf][6:10]


def play_in(games, first_home_wins=True):
    """All six play-in games as real rows; returns (rows, conference -> [7 seed, 8 seed])."""
    rows, ends, gid = [], {}, 9000
    for conf in (WEST, EAST):
        a, b, c, d = four(games, conf)
        m = 5 if first_home_wins else -5
        w1, l1 = (a, b) if first_home_wins else (b, a)
        rows += [mk(gid, a, b, TODAY, m, st="playin"), mk(gid + 1, c, d, TODAY, 7, st="playin"),
                 mk(gid + 2, l1, c, TODAY + dt.timedelta(days=2), -3, st="playin")]
        ends[conf] = [w1, c]
        gid += 10
    return rows, ends


def test_during_the_season_it_says_what_if_it_ended_today(played):
    p = page(played)
    a, b, c, d = map(team_name, four(played, WEST))
    t = text(p.body)
    assert f"如果例行賽今天結束，西區附加賽是{a}對{b}、{c}對{d}" in t
    assert "計至 11/23（美東）" in t and "沒有計入傷兵" in t
    assert p.body.count('class="pi-t"') == 8 and p.body.count("pi-b") == 4
    assert 'href="/playoffs/"' in p.body and 'href="/standings/"' in p.body


def test_early_in_the_season_only_the_rules_are_shown():
    p = page([g for g in season() if g.status == "final" and g.game_date_et < day(P.MIN_GAMES - 1)])
    t = text(p.body)
    assert "pi-t" not in p.body and "各隊打滿 10 場後" in t
    assert "NBA 附加賽怎麼打？" in t and "台灣時間 4/14 到 4/17" in t


def test_after_the_regular_season_the_pairings_are_final_and_nothing_links_to_the_projection(played):
    p = page(played, over=True)
    t = text(p.body)
    assert "如果例行賽今天結束" not in t and "依例行賽最終戰績排名" in t
    assert "/playoffs/" not in p.body and "直接晉級的線" not in t
    assert p.body.count('class="pi-t"') == 8


def test_a_played_game_decides_who_is_through(played):
    rows, ends = play_in(played)
    p = page(played + rows[:1], over=True)          # only the first western game
    winner = ends[WEST][0]
    assert p.body.count(">晉級<") == 1 and "淘汰</b>" not in p.body
    assert re.search(rf'/team/{winner.lower()}/">[^<]+</a>.*?<b class="end">晉級</b>', p.body)


@pytest.mark.parametrize("home_wins", [True, False])
def test_when_all_six_are_played_it_names_the_four_teams(played, home_wins):
    rows, ends = play_in(played, home_wins)
    p = page(played + rows, over=True)
    assert p.body.count(">晉級<") == 4 and p.body.count(">淘汰<") == 4
    side = P.sides(view(played + rows))
    for s in side:
        assert {t for t in s.four if s.chance[t] == 1.0} == set(ends[s.conf])
    assert "附加賽打完了：西區由" in text(p.body)


def test_edges_and_ties_are_worded_from_the_table():
    order = [f"T{i}" for i in range(15)]
    order[5], order[6], order[9], order[10] = "DAL", "POR", "GSW", "PHX"
    rec = {t: (20, 10) for t in order}
    rec["POR"], rec["GSW"], rec["PHX"] = (19, 10), (15, 14), (15, 14)
    s = P.Side(WEST, order, rec, {}, [Tie(("GSW", "PHX"), "對戰成績"), Tie(("T0", "T1"), "得失分差")])
    assert P.edge_text(s) == "直接晉級的線：第 6 名獨行俠比第 7 名拓荒者多 0.5 場勝差。附加賽的線：第 10 名勇士和第 11 名太陽戰績相同。"
    assert P.tie_text(s) == "勇士、太陽勝率相同，先比對戰成績排出順序。"            # the tie at the top does not matter here
    s2 = P.Side(WEST, order, rec, {}, [Tie(("GSW", "PHX"), DRAW)])
    assert "官方規則也分不出" in P.tie_text(s2)


def test_page_is_in_the_build_and_linked(tmp_path):
    out = tmp_path / "site"
    build.build(F.scenario("sc").run, out, F.NOW)
    assert "/play-in/</loc>" in (out / "sitemap.xml").read_text(encoding="utf-8")
    for f in ("index.html", "standings/index.html", "playoffs/index.html"):
        main = re.search(r"<main.*?</main>", (out / f).read_text(encoding="utf-8"), re.S).group(0)
        assert 'href="/play-in/"' in main, f
    assert build.check_site(out) == []
