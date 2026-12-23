"""Official seeding rules (webui/public/seeding.py): hand-built finals, one test per rule."""
from __future__ import annotations

from itertools import count

import pytest

from jobs.ratings import Elo
from tests.test_public_playoffs import mk
from webui.public import seeding as S
from webui.public.team_meta import EAST, TEAM_META, WEST


def _games(*results):
    """(winner, loser[, margin]) in order, winner at home."""
    day = count()
    return [mk(r[0], r[1], next(day), margin=(r[2] if len(r) > 2 else 5)) for r in results]


def _east(*results):
    s = S.seeding(_games(*results))
    return s.order[EAST], s.ties[EAST]


def _by(ties, *teams):
    return next(t.by for t in ties if set(teams) <= set(t.teams))


def test_head_to_head_comes_before_the_division_winner_for_two_teams():
    # MIA and BOS are both 2-1; MIA beat BOS. BOS leads its division, MIA does not (ORL 2-0).
    order, ties = _east(("MIA", "BOS"), ("BOS", "LAL"), ("BOS", "LAC"), ("MIA", "SAC"), ("PHX", "MIA"),
                        ("ORL", "GSW"), ("ORL", "UTA"))
    assert order[:3] == ["ORL", "MIA", "BOS"] and _by(ties, "MIA", "BOS") == "對戰成績"


def test_division_winner_beats_a_team_that_did_not_win_its_division():
    # BOS and MIA 1-1 without a meeting; ORL leads the division of MIA
    order, ties = _east(("BOS", "LAL"), ("LAC", "BOS"), ("MIA", "SAC"), ("PHX", "MIA"), ("ORL", "GSW"))
    assert order[:3] == ["ORL", "BOS", "MIA"] and _by(ties, "MIA", "BOS") == "分組第一"


def test_division_record_counts_only_inside_one_division():
    # NYK and TOR 2-2, split their games; NYK also beat BKN, TOR lost to PHI; BOS wins the division
    order, ties = _east(("NYK", "TOR"), ("TOR", "NYK"), ("NYK", "BKN"), ("LAL", "NYK"), ("PHI", "TOR"),
                        ("TOR", "LAC"), ("BOS", "SAC"), ("BOS", "PHX"), ("BOS", "UTA"))
    assert order.index("NYK") < order.index("TOR")
    assert _by(ties, "NYK", "TOR") == "分組戰績"


def test_point_differential_is_the_last_step():
    # one win each against the same team of the other conference, both division winners
    order, ties = _east(("BOS", "LAL", 3), ("MIA", "LAL", 20))
    assert order[:2] == ["MIA", "BOS"] and _by(ties, "MIA", "BOS") == "得失分差"


def test_three_teams_take_the_division_winner_first_then_restart_for_the_other_two():
    # BOS, MIA, ATL all 2-2. ORL and nobody else leads the Southeast, BOS the Atlantic. MIA beat BOS and lost to ATL.
    order, ties = _east(("MIA", "BOS"), ("ATL", "MIA"), ("BOS", "LAL"), ("BOS", "LAC"), ("SAC", "BOS"),
                        ("MIA", "PHX"), ("GSW", "MIA"), ("ATL", "UTA"), ("DEN", "ATL"), ("OKC", "ATL"),
                        ("ORL", "MEM"), ("ORL", "NOP"), ("ORL", "HOU"))
    assert [t for t in order if t in ("BOS", "MIA", "ATL")] == ["BOS", "ATL", "MIA"]
    assert _by(ties, "BOS", "MIA", "ATL") == "分組第一"


def test_nothing_separates_them_is_a_draw_and_an_empty_season_is_alphabetical():
    order, ties = _east(("BOS", "LAL"), ("MIA", "LAL"))
    assert _by(ties, "BOS", "MIA") == S.DRAW
    s = S.seeding([])
    for conf in (EAST, WEST):
        assert s.order[conf] == sorted(t for t in TEAM_META if TEAM_META[t][0] == conf)


def test_order_does_not_depend_on_the_order_of_the_games():
    g = _games(("MIA", "BOS"), ("ATL", "MIA"), ("BOS", "ATL"), ("LAL", "BOS"), ("CHI", "CLE"), ("CLE", "CHI"))
    assert S.seeding(g) == S.seeding(g[::-1])


# ---------------------------------------------------------------- play-in chances
def test_chances_of_equal_teams_without_home_advantage():
    elo = Elo()
    elo.hca = 0.0
    four = ["POR", "DEN", "OKC", "GSW"]
    assert S.play_in_chances(four, elo) == pytest.approx({"POR": .75, "DEN": .75, "OKC": .25, "GSW": .25})


def test_two_teams_advance_and_home_court_helps_the_higher_place():
    c = S.play_in_chances(["POR", "DEN", "OKC", "GSW"], Elo())
    assert sum(c.values()) == pytest.approx(2.0)
    assert c["POR"] > c["DEN"] > c["OKC"] > c["GSW"]
