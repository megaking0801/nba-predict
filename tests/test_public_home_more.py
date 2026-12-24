"""Home-page entrances (webui/public/home_more.py): synthetic seasons, no DB."""
from __future__ import annotations

import datetime as dt
import json
import re

import pytest

from tests import public_fakes as F
from tests.test_public_outlook import NOW, TODAY, day, mk, season, view
from tests.test_public_overrated import lucky
from webui.public import build, guess as G, home_more as M, pages, site
from webui.public.stats import taipei

TPE = taipei(NOW).date()


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", "", html, flags=re.S)))


@pytest.fixture(autouse=True)
def started(monkeypatch):
    monkeypatch.setattr(G, "EPOCH", TPE - dt.timedelta(days=5))


@pytest.fixture(scope="module")
def games():
    return season()


def test_card_shows_todays_question_and_carries_the_next_days(games):
    v = view(games)
    h = M.block(v)
    p = G.puzzle(v, TPE)
    assert f"每日猜球隊，第 {p.number} 題" in h and p.clues[0] + "。是哪一隊？" in h and p.clues[1] not in h
    days = json.loads(re.search(r"var P=(\[.*?\]),d=", h, re.S).group(1))
    assert [x["d"] for x in days] == [(TPE - dt.date(1970, 1, 1)).days + k for k in range(3)]
    assert days[1]["q"].startswith(G.puzzle(v, TPE + dt.timedelta(days=1)).clues[0])
    assert not [w for w in site.FORBIDDEN_COPY if w in text(h)]


def test_first_clues_are_plain_text_that_fit_in_a_link(games):
    f = G.Facts(view(games), TPE, "2026-27")
    for _, fn in G.LEVELS[0]:
        for t in G.TEAMS:
            assert not re.search(r"<(?!/?b\b)", fn(f, t) or "")


def test_longest_streak_is_news_from_three_games_on():
    ahead = [mk(99, "BOS", "NYK", TODAY)]
    def facts(n, margin=5):
        return text("".join(M._facts(view([mk(i, "BOS", "NYK", day(i), margin) for i in range(n)] + ahead))))
    assert "塞爾提克 4 連勝" in facts(4) and facts(2) == ""
    two = [mk(i, "BOS", "NYK", day(i), 5) for i in range(3)] + [mk(50 + i, "LAL", "UTA", day(i), 5) for i in range(3)]
    assert "塞爾提克和湖人都是 3 連勝" in text("".join(M._facts(view(two + ahead))))
    assert M._facts(view(two)) == []                                          # the regular season is over: no running streak


def test_overrated_team_only_with_a_clear_gap(games, monkeypatch):
    v = view(list(games) + lucky())
    r = M.overrated.rows(v.all_final, v.current_season)[0]
    monkeypatch.setattr(M.overrated, "BIG", r.gap - 0.01)
    assert f"該有 {r.expected:.0f} 勝，不是 {r.w} 勝" in text(M.block(v))
    monkeypatch.setattr(M.overrated, "BIG", r.gap + 0.01)
    assert "不是" not in text(M.block(v))


def test_nothing_to_say_leaves_only_the_way_into_the_game():
    h = M.block(view([mk(1, "BOS", "NYK", TODAY)]))
    assert h.count("<a ") == 1 and 'class="run-in" href="/run/"' in h and 'class="hm one"' in h


def test_block_sits_before_the_games_and_links_work(games, tmp_path):
    out = tmp_path / "site"
    out.mkdir()
    build.write_site(pages.build_pages(view(games)), out)
    h = (out / "index.html").read_text(encoding="utf-8")
    assert h.count('class="hm') >= 1 and h.index('id="hm-g"') < h.index("今明賽程與預測")
    assert build.check_site(out) == []


def test_small_data_home_page_has_no_question(tmp_path):
    out = tmp_path / "site"
    build.build(F.scenario("sc").run, out, F.NOW)
    assert 'id="hm-g"' not in (out / "index.html").read_text(encoding="utf-8") and build.check_site(out) == []


def test_card_style_beats_the_general_link_style():
    """main a:not(.rl) sets display and padding of every link; a selector without the element name loses to it."""
    from webui.public import render
    assert "main a:not(.rl){display:inline-block" in render.CSS
    assert "main a.hm-g{display:flex" in render.CSS and "main .hm-g{" not in render.CSS
