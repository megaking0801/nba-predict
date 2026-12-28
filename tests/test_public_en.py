"""English pages (webui/public/en_guess.py, en_pages.py): synthetic seasons, no DB."""
from __future__ import annotations

import datetime as dt
import json
import re

import pytest

from tests import public_fakes as F
from tests.test_public_outlook import NOW, season, view
from webui.public import build, en_guess as E, en_pages as P, guess as G, pages, site
from webui.public.stats import ET

DAY = NOW.astimezone(ET).date()
CJK = re.compile(r"[\u3000-\u9fff\uff00-\uffef]")


@pytest.fixture(autouse=True)
def started(monkeypatch):
    monkeypatch.setattr(E, "EPOCH", DAY - dt.timedelta(days=5))


@pytest.fixture(scope="module")
def games():
    return season()


@pytest.fixture(scope="module")
def out(games, tmp_path_factory):
    old = E.EPOCH, G.EPOCH
    E.EPOCH = G.EPOCH = DAY - dt.timedelta(days=5)
    try:
        d = tmp_path_factory.mktemp("en") / "site"
        d.mkdir()
        build.write_site(pages.build_pages(view(games)), d)
        return d
    finally:
        E.EPOCH, G.EPOCH = old


def read(out, path):
    return (out / path.strip("/") / "index.html").read_text(encoding="utf-8")


def visible(html):
    html = re.sub(r"<(script|style).*?</\1>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_names_cover_every_team_and_every_word_is_translated(games):
    assert set(E.NAMES) == set(G.TEAMS) and len({E.nickname(t) for t in G.TEAMS}) == 30
    named = [t for ts in E.NAME_KIND.values() for t in ts]
    assert len(named) == len(set(named)) and all(not E.nickname(t).endswith("s") for t in E.NAME_KIND["does not end in S"])
    assert {E.nickname(t) for t in G.TEAMS if not E.nickname(t).endswith("s")} == {"Heat", "Magic", "Jazz", "Thunder"}
    f = G.Facts(view(games), DAY, "2026-27")
    for kinds in E.LEVELS:
        for _, fn in kinds:
            for t in G.TEAMS:
                said = fn(f, t)
                assert said is None or not CJK.search(said), (fn.__name__, t)


def test_ordinals():
    assert [E.ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 30)] == ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "30th"]


def test_puzzle_is_stable_and_uses_games_up_to_two_days_before(games):
    p = E.puzzle(view(games), DAY)
    assert p == E.puzzle(view(games), DAY) and p.number == 6 and len(p.clues) == 5 and (DAY - p.until).days >= 2
    assert E.puzzle(view(games), E.EPOCH - dt.timedelta(days=1)) is None


def test_the_answers_are_not_those_of_the_chinese_game():
    ours, theirs = ([G.answer(n, s) for n in range(1, 61)] for s in ("five clues", "guess"))
    assert ours != theirs and sorted(ours[:30]) == G.TEAMS and all(ours[i] not in ours[i + 1:i + 10] for i in range(50))


def test_game_page_carries_four_days_and_no_plain_answer(out):
    h = read(out, "/en/")
    data = json.loads(re.search(r"var P=(\[.*?\]),T=", h, re.S).group(1))
    assert [x["d"] for x in data] == [(DAY - dt.date(1970, 1, 1)).days + k for k in (-1, 0, 1, 2)]
    for x in data:
        assert G.TEAMS[((x["a"] - x["n"]) % 30) * 13 % 30] == G.answer(x["n"], "five clues")
    assert h.count('data-t="') == 30 and "__" not in re.search(r'<script id="guess-js">.*?</script>', h, re.S).group(0)


def test_english_pages_are_english(out):
    for path in (P.GAME, P.STRENGTH, P.ODDS, P.ABOUT):
        h = read(out, path)
        assert '<html lang="en">' in h and site.EN_OG_IMAGE in h and 'content="en_US"' in h
        assert set(CJK.findall(visible(h))) <= set("中文版"), path
        assert not CJK.search(re.search(r"<title>(.*?)</title>", h).group(1))
        assert "%" not in re.search(r'name="description" content="([^"]*)"', h).group(1)
    assert build.check_site(out) == [] and "/en/schedule-strength/" in (out / "sitemap.xml").read_text(encoding="utf-8")


def test_game_page_says_it_is_like_wordle(out):
    html = read(out, "/en/")
    assert "<title>Guess the NBA Team: A Daily Game Like Wordle | Five Clues</title>" in html
    said = re.search(r'<meta name="description" content="([^"]*)"', html).group(1)
    assert "like Wordle" in said and len(said) <= 160
    text = visible(html)
    assert "Like Wordle, there is one puzzle a day" in text
    assert "not affiliated with Wordle or The New York Times" in text
    assert "Wordle" not in re.search(r"<h1.*?</h1>", html, re.S).group(0)  # the game's own name stays Five Clues


def test_language_pairs_point_at_each_other(out):
    for en, zh in P.SAME_IN_CHINESE.items():
        a, b = read(out, en), read(out, zh)
        for h in (a, b):
            assert f'hreflang="en" href="{site.SITE_URL}{en}"' in h and f'hreflang="zh-Hant-TW" href="{site.SITE_URL}{zh}"' in h
    assert "hreflang=" not in read(out, "/standings/") and '<a href="/en/">English</a>' in read(out, "/standings/")


def test_practice_covers_full_past_seasons_only(monkeypatch, games):
    assert E.practice(view(games)) == [] or all(len(p.clues) == 5 for p in E.practice(view(games)))
    monkeypatch.setattr(E, "FULL_SEASON", 1)
    past = [g for g in season() if g.status == "final"]
    from dataclasses import replace
    old = [replace(g, bdl_id=g.bdl_id + 500000, season="2024-25", game_date_et=g.game_date_et - dt.timedelta(days=730)) for g in past]
    ps = E.practice(view(list(games) + old))
    mine = [p for p in ps if p.season == "2024-25"]
    assert sorted(p.answer for p in mine) == G.TEAMS and all(len(p.clues) == 5 and "<svg" not in "".join(p.clues) for p in mine)
    assert {p.season for p in ps} <= {"2024-25", "2025-26"} and "2026-27" not in {p.season for p in ps}


def test_simulated_odds_never_claim_certainty(out):
    assert [P._odds(p) for p in (0, 0.004, 0.005, 0.5, 0.994, 0.995, 1)] == ["&lt;1%", "&lt;1%", "1%", "50%", "99%", "&gt;99%", "&gt;99%"]
    table = re.search(r'<table class="en-o">.*?</table>', read(out, "/en/playoff-odds/"), re.S).group(0)
    assert table.count("<tr>") == 31 and ">100%<" not in table and ">0%<" not in table


def test_possessives():
    assert [P._own(t) for t in ("MEM", "MIA", "UTA")] == ["Grizzlies'", "Heat's", "Jazz's"]


def test_without_enough_games_there_are_no_english_pages(tmp_path):
    d = tmp_path / "site"
    build.build(F.scenario("sc").run, d, F.NOW)
    assert not (d / "en").exists() and build.check_site(d) == [] and 'href="/en/"' not in (d / "index.html").read_text(encoding="utf-8")
