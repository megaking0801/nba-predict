"""Remaining-schedule difficulty (webui/public/hardest.py): synthetic seasons, no DB."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import replace

import pytest

from jobs.ratings import Elo
from tests import public_fakes as F
from tests.test_public_outlook import TODAY, day, mk, season, view
from webui.public import build, hardest as H, pages, site


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


@pytest.fixture(scope="module")
def games():
    return season()


def later(n):
    return TODAY + dt.timedelta(days=n)


def test_difference_is_expected_wins_against_an_average_schedule():
    elo = Elo()
    for _ in range(12):
        elo.update("DEN", "WAS", 20)                                   # DEN strong, WAS weak; the average stays put
    v = view([mk(1, "LAL", "DEN", later(1)), mk(2, "BOS", "WAS", later(1)), mk(3, "BOS", "WAS", later(2))])
    rs = {r.abbr: r for r in H.rows(v, elo)}
    base = sum(elo.get(t) for t in H.TEAM_META) / 30
    lal = 1 / (1 + 10 ** ((base + elo.hca - elo.get("DEN")) / 400))
    assert rs["LAL"].loss == pytest.approx(lal) and rs["LAL"].diff < 0 < rs["BOS"].diff
    usual = sum(r.loss for r in rs.values()) / len(rs)
    assert rs["BOS"].diff == pytest.approx((usual - rs["BOS"].loss) * 2)
    assert (rs["BOS"].games, rs["BOS"].home, rs["BOS"].back_to_back) == (2, 2, 1) and rs["WAS"].home == 0
    assert rs["LAL"].strong == 1 and "MIA" not in rs


def test_only_regular_season_games_still_to_play_count():
    v = view([mk(1, "LAL", "DEN", day(1), 5), mk(2, "LAL", "DEN", later(1)), mk(3, "LAL", "DEN", later(2), st="playoffs")])
    assert [r.games for r in H.rows(v, Elo())] == [1, 1]


def test_headline_and_signs():
    def r(abbr, diff):
        return H.Rest(abbr, 50, 25, 20, 8, 0.5, diff)
    assert H.headline([r("MEM", -1.8), r("MIL", 1.1)]) == (
        "灰熊最難，公鹿最輕鬆。同一支中等球隊去打，灰熊的賽程會比一般少贏 1.8 場，公鹿的多贏 1.1 場。")
    assert "差不多難" in H.headline([r("MEM", -0.3), r("MIL", 0.4)])
    assert [H.signed(x) for x in (-1.76, 1.13, 0.04, -0.04)] == ["−1.8", "+1.1", "0.0", "0.0"]


def test_page_lists_thirty_teams_hardest_first(games):
    v = view(games)
    rs = H.current(v)
    p = H.hardest_page(v, rs)
    assert p.body.count("<li") == 30 and [r.diff for r in rs] == sorted(r.diff for r in rs)
    assert abs(sum(r.loss for r in rs) / 30 - 0.5) < 0.05
    assert re.findall(r'class="nm" href="/team/(\w+)/schedule/"', p.body) == [r.abbr.lower() for r in rs]
    assert not [w for w in site.FORBIDDEN_COPY if w in text(p.body) + p.title + p.description]
    assert "%" not in p.title + p.description


def test_page_and_links_go_away_near_the_end_of_the_season(games, tmp_path):
    ended = [g for g in games if g.status == "final"]
    for name, gs, there in (("a", ended, False), ("b", games, H.has_hardest(H.current(view(games))))):
        out = tmp_path / name
        out.mkdir()
        build.write_site(pages.build_pages(view(gs)), out)
        assert build.check_site(out) == [] and (out / "hardest/index.html").exists() == there
        for f in ("index.html", "about/index.html") + (("schedule/index.html", "team/bos/schedule/index.html") if there else ()):
            assert ('href="/hardest/"' in (out / f).read_text(encoding="utf-8")) == there, f
    assert there
    few = [replace(r, games=H.MIN_LEFT - 1) if r.abbr == "BOS" else r for r in H.current(view(games))]
    assert not H.has_hardest(few) and H.hardest_page(view(games), few) is None


def test_small_data_builds_without_the_page(tmp_path):
    out = tmp_path / "site"
    build.build(F.scenario("sc").run, out, F.NOW)
    assert not (out / "hardest").exists() and build.check_site(out) == []
