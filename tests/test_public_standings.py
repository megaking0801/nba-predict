"""Standings (webui/public/standings.py): hand-built finals, no DB."""
from __future__ import annotations

import datetime as dt
import re

import pytest

from tests import public_fakes as F
from tests.test_public_playoffs import SEASON, mk
from webui.public import build, pages, render, site, standings
from webui.public.standings import Row


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")


def _rows(finals, elo=None):
    return standings.standings(finals, SEASON, elo or {})


def test_wins_losses_gb_streak_last10_exact():
    # BOS (East): W W L W W W (day 0..5); home/away mix.  NYK (East): L W W L L.  LAL (West): one win.
    fin = [
        mk("BOS", "NYK", 0, margin=5),      # BOS W (home) , NYK L (away)
        mk("NYK", "BOS", 1, margin=-3),     # BOS W (away) , NYK L (home)
        mk("BOS", "NYK", 2, margin=-7),     # BOS L (home) , NYK W (away)
        mk("BOS", "NYK", 3, margin=4),      # BOS W, NYK L
        mk("NYK", "BOS", 4, margin=-2),     # BOS W (away), NYK L (home)
        mk("BOS", "LAL", 5, margin=9),      # BOS W (home); LAL L (away)
        mk("LAL", "DEN", 6, margin=3),      # LAL W (home), DEN L
    ]
    east, west = _rows(fin)["東區"], _rows(fin)["西區"]
    bos = next(r for r in east if r.abbr == "BOS")
    nyk = next(r for r in east if r.abbr == "NYK")
    assert (bos.w, bos.l) == (5, 1) and (nyk.w, nyk.l) == (1, 4)
    assert east[0].abbr == "BOS" and east[1].abbr == "NYK"
    assert bos.gb == 0.0
    assert nyk.gb == ((5 - 1) + (4 - 1)) / 2 == 3.5
    assert bos.streak == 3 and nyk.streak == -2          # +n = n straight wins, -n = n straight losses
    assert bos.last10 == (5, 1) and nyk.last10 == (1, 4)
    assert bos.home == (3, 1) and bos.away == (2, 0)
    assert nyk.home == (0, 2) and nyk.away == (1, 2)
    assert round(bos.pct, 3) == 0.833
    lal = next(r for r in west if r.abbr == "LAL")
    assert (lal.w, lal.l, lal.streak) == (1, 1, 1)


def test_last10_is_last_ten_games_only():
    fin = [mk("BOS", "NYK", d, margin=(5 if d < 4 else -5)) for d in range(14)]   # 4 wins then 10 losses
    bos = next(r for r in _rows(fin)["東區"] if r.abbr == "BOS")
    assert (bos.w, bos.l) == (4, 10) and bos.last10 == (0, 10) and bos.streak == -10


def test_cup_final_other_season_suspect_and_playoffs_excluded():
    fin = [mk("BOS", "NYK", 0, margin=5),
           mk("BOS", "NYK", 1, margin=5, cup=True),
           mk("BOS", "NYK", 2, margin=5, season="2025-26"),
           mk("BOS", "NYK", 3, margin=5, suspect=True),
           mk("BOS", "NYK", 4, margin=5, st="playoffs"),
           mk("BOS", "NYK", 5, status="scheduled")]
    bos = next(r for r in _rows(fin)["東區"] if r.abbr == "BOS")
    assert (bos.w, bos.l) == (1, 0)


def test_equal_teams_without_a_deciding_game_stay_alphabetical():
    fin = [mk("ATL", "BOS", 0, margin=5), mk("CLE", "CHI", 0, margin=5)]
    east = _rows(fin)["東區"]
    assert len(east) == 15 and len(_rows(fin)["西區"]) == 15
    assert [r.abbr for r in east[:2]] == ["ATL", "CLE"]       # 1-0, alphabetical
    assert east[2].abbr == "BKN"                              # 0-0 teams next, alphabetical
    assert [(-r.pct, r.abbr) for r in east] == sorted((-r.pct, r.abbr) for r in east)


def test_empty_season_is_thirty_zero_rows():
    rows = _rows([])
    assert sum(len(v) for v in rows.values()) == 30
    assert all((r.w, r.l, r.pct, r.gb, r.streak) == (0, 0, 0.0, 0.0, 0)
               for v in rows.values() for r in v)


def test_elo_column_uses_given_ratings():
    rows = _rows([], {"BOS": 1612.4})
    assert next(r for r in rows["東區"] if r.abbr == "BOS").elo == 1612.4


# ---------------------------------------------------------------- page
def _pages(db):
    v = build.load_view(db.run, F.NOW)
    return v, {p.path: p for p in pages.build_pages(v)}


def test_standings_page_in_build_with_meta():
    v, ps = _pages(F.scenario("sc"))
    p = ps["/standings/"]
    assert p.crumbs == [("首頁", "/"), ("戰績排行", None)]
    assert "%" not in p.description and p.indexable
    assert p.title.startswith("NBA 戰績排行") and p.lastmod is not None
    assert "同勝率的球隊依 NBA 官方規則排列" in p.body
    assert p.body.count("<table") == 2
    assert 'href="/team/bos/"' in p.body
    assert "以上 1–6 名直接晉級季後賽；以下 7–10 名打附加賽" in p.body
    assert "以下 11–15 名未進附加賽" in p.body


def test_row_classes_are_styled_only_as_table_rows():
    """A bare .pi / .cut / .lbl rule of another page once turned the 10th row into a grid."""
    assert not re.search(r"(?:^|[},\s])\.(?:pi|cut|lbl)[{\s,:>]", re.sub(r"tr\.(?:pi|cut|lbl)", "tr", render.CSS))


def test_standings_headline_uses_real_rows_and_leads():
    v, ps = _pages(F.scenario("sc"))
    body = re.sub(r"<[^>]+>", "", ps["/standings/"].body)
    east = standings.standings(v.all_final, v.current_season, {})["東區"]
    lead = east[0]
    assert f"東區目前" in body
    assert f"{lead.w} 勝 {lead.l} 敗" in body


def test_empty_season_page_has_no_lead_claim():
    db = F.scenario("sc")
    db.games = [g for g in db.games if g["season"] != F.SEASON]
    v, ps = _pages(db)
    body = ps["/standings/"].body
    assert "領先" not in body
    assert body.count('<tr') >= 30 and "0 勝 0 敗" in re.sub(r"<[^>]+>", "", body)


def test_tied_leaders_do_not_claim_a_single_leader():
    fin = [mk("ATL", "BOS", 0, margin=5), mk("CLE", "CHI", 0, margin=5)]
    html = standings.conference_lead("東區", standings.standings(fin, SEASON, {})["東區"])
    assert "並列第一" in html and "領先" not in html


def test_standings_in_sitemap_and_links_ok(tmp_path):
    out = tmp_path / "site_public"
    build.build(F.scenario("sc").run, out, F.NOW)
    assert build.check_site(out) == []
    assert "/standings/</loc>" in (out / "sitemap.xml").read_text()


def test_negative_games_behind_is_shown_as_zero_and_dash_only_for_leader():
    fin = [mk("ATL", "BOS", d, margin=(5 if d < 4 else -5)) for d in range(6)]            # ATL 4-2
    fin += [mk("CLE", "CHI", 10 + d, margin=(5 if d < 10 else -5)) for d in range(17)]    # CLE 10-7
    east = _rows(fin, {t: 1500.0 for t in standings.TEAM_META})["東區"]
    atl, cle = east[0], next(r for r in east if r.abbr == "CLE")
    assert atl.abbr == "ATL" and cle.gb == ((4 - 10) + (7 - 2)) / 2 == -0.5       # the raw formula
    html = standings.conference_table("東區", east)
    rows = re.findall(r"<tr[^>]*><td class=\"rk\">.*?</tr>", html)
    cells = [re.findall(r"<td[^>]*>(.*?)</td>", r)[5] for r in rows]          # the 勝差 column
    assert cells[0] == "—"
    cle_i = [r.abbr for r in east].index("CLE")
    assert cells[cle_i] == "0" and not any(c.startswith("-") for c in cells)
