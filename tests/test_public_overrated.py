"""Overrated records (webui/public/overrated.py): hand-built finals, no DB."""
from __future__ import annotations

import re
from dataclasses import replace

import pytest

from tests import public_fakes as F
from tests.test_public_outlook import SEASON, day, mk, season, view
from webui.public import build, overrated as O, pages, site


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


@pytest.fixture(scope="module")
def games():
    return season()


def lucky():
    """BOS wins 12 games by 1 and loses 4 by 30."""
    return ([mk(9000 + i, "BOS", "NYK", day(i), 1) for i in range(12)] + [mk(9100 + i, "NYK", "BOS", day(12 + i), 30) for i in range(4)])


def test_expected_wins_come_from_points_only():
    rs = {r.abbr: r for r in O.rows(lucky(), SEASON)}
    b, n = rs["BOS"], rs["NYK"]
    own, other = 12 * 101 + 4 * 100, 12 * 100 + 4 * 130
    assert b.expected == pytest.approx(16 * own ** 14 / (own ** 14 + other ** 14))
    assert (b.w, b.l, b.close_w, b.close_l) == (12, 4, 12, 0) and b.margin == pytest.approx((12 - 120) / 16)
    assert b.gap > 5 and b.gap == pytest.approx(-n.gap) and b.expected + n.expected == pytest.approx(16)
    assert [r.abbr for r in O.rows(lucky(), SEASON)] == ["BOS", "NYK"]


def test_only_games_of_the_standings_count():
    extra = [mk(1, "BOS", "NYK", day(20), 40, cup=True), mk(2, "BOS", "NYK", day(21), 40, st="playoffs"),
             mk(3, "BOS", "NYK", day(22), 40, suspect=True), mk(4, "BOS", "NYK", day(23), 40, season="2025-26")]
    assert O.rows(lucky() + extra, SEASON) == O.rows(lucky(), SEASON)


def test_headline_wording():
    top = O.rows(lucky(), SEASON)[0]
    assert O.headline(top) == f"塞爾提克 12 勝 4 敗，平均每場輸 6.8 分。照得失分算，大約該有 {top.expected:.0f} 勝。"
    assert "平均每場贏 2.0 分" in O.headline(replace(top, margin=2.0)) and "幾乎一樣" in O.headline(replace(top, margin=-0.02))
    assert O.headline(replace(top, expected=11.0)).startswith("目前沒有球隊的戰績明顯被高估")
    assert [O.signed(x) for x in (5.64, -2.2, 0.04, -0.04)] == ["+5.6", "−2.2", "0.0", "0.0"]


def test_page_lists_all_teams_from_most_to_least_flattered(games):
    p = O.overrated_page(view(games))
    gaps = [float(x.replace("−", "-")) for x in re.findall(r'<b class="n df">([^<]+)</b>', p.body)]
    assert len(gaps) == 30 and gaps == sorted(gaps, reverse=True)
    pos = [float(x) for x in re.findall(r'left:([\d.]+)%', p.body)]
    assert min(pos) >= 0 and max(pos) < 100
    assert not [w for w in site.FORBIDDEN_COPY if w in text(p.body)] and "%" not in p.description
    assert "37 隊" in text(p.body) and "每天更新" in text(p.body)


def test_after_the_last_game_it_stops_saying_daily(games):
    p = O.overrated_page(view([g for g in games if g.status == "final"]))
    assert "每天更新" not in text(p.body)


def test_no_page_and_no_links_until_every_team_has_ten_games(games, tmp_path):
    early = [g for g in games if g.game_date_et < day(9) or g.status == "scheduled"]
    assert not O.has_overrated(view(early)) and O.overrated_page(view(early)) is None
    for name, gs, there in (("a", early, False), ("b", games, True)):
        out = tmp_path / name
        out.mkdir()
        build.write_site(pages.build_pages(view(gs)), out)
        assert build.check_site(out) == [] and (out / "overrated/index.html").exists() == there
        for f in ("index.html", "standings/index.html"):
            assert ('href="/overrated/"' in (out / f).read_text(encoding="utf-8")) == there
        assert ('href="/overrated/"' in (out / "about/index.html").read_text(encoding="utf-8")) == there      # footer


def test_small_data_builds_without_the_page(tmp_path):
    out = tmp_path / "site"
    build.build(F.scenario("sc").run, out, F.NOW)
    assert not (out / "overrated").exists() and build.check_site(out) == []
