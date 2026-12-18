"""Generated pre-game / result notes: wording rules, template variety, Review Focus branches."""
from __future__ import annotations

import datetime as dt
from dataclasses import replace

from jobs.teams import CANONICAL_ABBRS
from webui.public import blurb, site
from webui.public.context import Context
from webui.public.model import Game, LiveGame, Pred

UTC = dt.timezone.utc
SEASON = "2026-27"
TEAMS = sorted(CANONICAL_ABBRS)
BANNED = site.FORBIDDEN_COPY + ["因為", "所以", "理由", "導致"]


def _game(bdl_id, home, away, day, status="scheduled", hs=None, as_=None, suspect=False, cup=False,
          tipoff=True):
    margin = None if hs is None or as_ is None else hs - as_
    tip = dt.datetime.combine(day, dt.time(23, 0), tzinfo=UTC) if tipoff else None
    return Game(bdl_id, SEASON, "regular", day, tip, home, away, status, None, hs, as_, margin,
                suspect, cup)


def _pred(p=0.62, m=3.5, eligible=True):
    return Pred("margin_sc", "v1", None, m, 12.0, p, eligible, True)


def _live(g, p=0.62, m=3.5, eligible=True, counted=True, correct=None):
    return LiveGame(g, _pred(p, m, eligible), None, correct, counted)


def _history():
    """Each team plays a handful of earlier finals so every background fact exists."""
    out, n, d0 = [], 100, dt.date(2026, 11, 1)
    for i in range(12):
        for j in range(0, len(TEAMS) - 1, 2):
            a, b = TEAMS[(j + i) % len(TEAMS)], TEAMS[(j + i + 1) % len(TEAMS)]
            n += 1
            out.append(_game(n, a, b, d0 + dt.timedelta(days=i * 2), "final", 100 + i, 98 + (i % 3) * 5))
    return out


DAY = dt.date(2026, 12, 16)
FINALS = _history()


def _ctx(targets):
    return Context(FINALS, targets)


def _targets(n=60, **kw):
    out = []
    for i in range(n):
        h, a = TEAMS[i % 30], TEAMS[(i * 7 + 1) % 30]
        if h == a:
            a = TEAMS[(i + 2) % 30]
        g = _game(5000 + i, h, a, DAY)
        out.append(_live(g, p=0.5 + ((i * 37) % 41 - 20) / 50.0, m=((i * 13) % 31 - 15) / 2.0, **kw))
    return out


def _notes(lg, h2h=()):
    return blurb.pregame_notes(lg, _ctx([lg.game]), list(h2h))


def _text(notes):
    return "".join(n.text for n in notes)


def test_no_forbidden_or_causal_words():
    lgs = _targets(60)
    ctx = _ctx([x.game for x in lgs])
    for lg in lgs:
        notes = blurb.pregame_notes(lg, ctx, [])
        fin = replace(lg, game=replace(lg.game, status="final", home_score=110, away_score=101, margin=9),
                      correct_now=True)
        r = blurb.result_note(fin)
        text = _text(notes) + (r.text + r.figure if r else "") + "".join(n.figure for n in notes)
        assert not any(w in text for w in BANNED), text


def test_notes_shape_and_short_figures():
    lgs = _targets(40)
    ctx = _ctx([x.game for x in lgs])
    for lg in lgs:
        notes = blurb.pregame_notes(lg, ctx, [])
        assert 2 <= len(notes) <= 4
        for n in notes:
            assert isinstance(n, blurb.Note)
            assert 0 < len(n.figure) <= 8 and n.text.endswith("。")
            assert "<" not in n.text and "<" not in n.figure


def test_template_variety_across_games():
    lgs = _targets(30)
    ctx = _ctx([x.game for x in lgs])
    firsts = {blurb.pregame_notes(lg, ctx, [])[0].text[:6] for lg in lgs}
    assert len(firsts) >= 3


def test_deterministic_per_game():
    lg = _targets(1)[0]
    assert _notes(lg) == _notes(lg)


def test_probability_note_first_and_names_favourite():
    lg = _live(_game(7001, "BOS", "LAL", DAY), p=0.88)
    first = _notes(lg)[0]
    assert first.figure == "88%"
    assert "塞爾提克" in first.text


def test_coin_flip_names_no_favourite():
    lg = _live(_game(7002, "BOS", "LAL", DAY), p=0.51)
    first = _notes(lg)[0]
    assert "勢均力敵" in first.text
    assert "較高" not in first.text and "看好" not in first.text


def test_ineligible_has_no_probability_or_margin():
    lg = _live(_game(7003, "BOS", "LAL", DAY), eligible=False)
    notes = _notes(lg)
    assert notes and len(notes) <= 4
    t = _text(notes) + "".join(n.figure for n in notes)
    assert "%" not in t and "預估" not in t and "預測" not in t and "勝率" not in t


def test_no_facts_returns_empty():
    lg = _live(_game(7004, "BOS", "LAL", DAY), eligible=False)
    assert blurb.pregame_notes(lg, Context([], [lg.game]), []) == []


def test_null_tipoff_does_not_crash_or_use_time_words():
    lg = _live(_game(7005, "BOS", "LAL", DAY, tipoff=False))
    t = _text(_notes(lg))
    assert t and "開賽" not in t


def test_h2h_note_counts_wins():
    g = _game(7006, "BOS", "LAL", DAY)
    prev = [_game(1, "BOS", "LAL", DAY - dt.timedelta(days=30), "final", 110, 100),
            _game(2, "LAL", "BOS", DAY - dt.timedelta(days=20), "final", 100, 105)]
    notes = _notes(_live(g), prev)
    h = [n for n in notes if n.figure.replace("⁠", "") == "2–0"]
    assert h and "2" in h[0].text


def test_result_note_neutral_when_not_counted():
    g = _game(7007, "BOS", "LAL", DAY, "final", 110, 100)
    r = blurb.result_note(_live(g, counted=False, correct=True))
    assert r and "猜中" not in r.text and "猜錯" not in r.text
    assert r.figure.replace("⁠", "") == "100–110"


def test_result_note_says_verdict_when_counted():
    g = _game(7008, "BOS", "LAL", DAY, "final", 110, 100)
    assert "猜中" in blurb.result_note(_live(g, correct=True)).text
    assert "猜錯" in blurb.result_note(_live(g, correct=False)).text


def test_result_note_none_for_suspect_or_not_final():
    sus = _game(7009, "BOS", "LAL", DAY, "final", 110, 100, suspect=True)
    assert blurb.result_note(_live(sus)) is None
    assert blurb.result_note(_live(_game(7010, "BOS", "LAL", DAY))) is None


def test_result_note_cup_final_has_no_verdict():
    g = _game(7011, "BOS", "LAL", DAY, "final", 110, 100, cup=True)
    r = blurb.result_note(_live(g, correct=True))
    assert r and "猜中" not in r.text
