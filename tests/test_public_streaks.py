"""Streaks (webui/public/streaks.py, streaks_page.py): hand-built finals, no DB."""
from __future__ import annotations

import re

from tests import public_fakes as F
from tests.test_public_outlook import SEASON, TODAY, day, mk, season, view
from webui.public import build, site, streaks as K, streaks_page as P


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def line(*results, start=0, gid=1, season_=SEASON):
    """BOS against NYK: + = BOS wins."""
    return [mk(gid + n, "BOS", "NYK", day(start + n), 5 if r == "+" else -5, season=season_) for n, r in enumerate("".join(results))]


def page(games):
    p = P.streaks_page(view(games))
    assert not [w for w in site.FORBIDDEN_COPY if w in text(p.body)] and "%" not in p.description
    return p


def test_runs_of_both_teams():
    st = K.season_streaks(line("++-+++"), SEASON)
    assert [(s.won, s.n) for s in st["BOS"]] == [(True, 2), (False, 1), (True, 3)]
    assert [(s.won, s.n) for s in st["NYK"]] == [(False, 2), (True, 1), (False, 3)]
    assert st["LAL"] == [] and [s.abbr for s in K.current(st)] == ["BOS", "NYK"]


def test_a_cup_final_a_playoff_game_and_a_suspect_score_do_not_touch_a_streak():
    g = line("+++") + [mk(50, "NYK", "BOS", day(4), 9, cup=True), mk(51, "NYK", "BOS", day(5), 9, st="playoffs"),
                       mk(52, "NYK", "BOS", day(6), 9, suspect=True), mk(53, "NYK", "BOS", day(7), 9, season="2025-26")]
    assert K.season_streaks(g, SEASON)["BOS"][-1].n == 3


def test_streaks_agree_with_the_standings():
    from webui.public.standings import standings
    g = season()
    rows = {r.abbr: r.streak for rs in standings(g, SEASON, {}).values() for r in rs}
    assert {s.abbr: (s.n if s.won else -s.n) for s in K.current(K.season_streaks(g, SEASON))} == rows


def test_order_runs_from_the_longest_winning_to_the_longest_losing_streak():
    now = K.current(K.season_streaks(season(), SEASON))
    signed = [s.n if s.won else -s.n for s in now]
    assert signed == sorted(signed, reverse=True) and len(now) == 30


def test_headline_names_ties_and_counts_many():
    def s(abbr, n, won=True):
        return K.Streak(abbr, SEASON, won, tuple(line("+" * n)))
    assert P.headline([s("BOS", 9), s("MIL", 8, False), s("LAC", 8, False)], False) == "塞爾提克正在 9 連勝；公鹿和快艇都是 8 連敗。"
    many = [s(t, 1) for t in ("ATL", "BOS", "CHI", "CLE")] + [s("NYK", 1, False)]
    assert P.headline(many, False) == "4 隊都是 1 勝；尼克正在 1 敗。"
    assert P.headline([s("BOS", 4)], True) == "例行賽結束時，塞爾提克以 4 連勝作收。"


def test_page_has_every_team_the_season_best_and_the_records():
    p = page(season())
    t = text(p.body)
    assert p.body.count("stk-x") == 30 and "本季最長" in t
    assert "湖人在 1971-72 球季的 33 連勝" in t and "活塞在 2023-24 球季的 28 連敗" in t
    assert "各季最長" not in t                                          # the season before has only a few games here


def test_a_longer_streak_in_our_data_replaces_the_all_time_record():
    t = text(page(line("+" * 34) + [mk(900, "MIA", "ORL", TODAY)]).body)
    assert "塞爾提克在 2026-27 球季的 34 連勝" in t and "尼克在 2026-27 球季的 34 連敗" in t


def test_before_the_first_result_and_after_the_last():
    assert "還沒有賽果" in text(page([mk(1, "BOS", "NYK", TODAY)]).body)
    done = text(page([g for g in season() if g.status == "final"]).body)
    assert "例行賽結束時" in done and "每天更新" not in done


def test_team_page_says_the_running_streak(tmp_path):
    out = tmp_path / "site"
    build.build(F.scenario("sc").run, out, F.NOW)
    assert build.check_site(out) == [] and "/streaks/</loc>" in (out / "sitemap.xml").read_text(encoding="utf-8")
    pages = [(out / f"team/{a.lower()}/index.html").read_text(encoding="utf-8") for a in F.TEAMS]
    assert any(re.search(r"敗，目前 \d+ 連[勝敗]</p>", h) for h in pages)
