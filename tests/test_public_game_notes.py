"""Game page: result note + pre-game notes block, two-column wrapper, meta description (fake scenario, no DB)."""
from __future__ import annotations

import dataclasses
import html
import re

import pytest

from tests import public_fakes as F
from webui.public import blurb, build, pages, site
from webui.public.pages import _note_desc

NOW = F.NOW


@pytest.fixture(autouse=True)
def _unset_tracking(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", "")
    monkeypatch.setattr(site, "GSC_VERIFICATION_TOKEN", "")


def _view():
    return build.load_view(F.scenario("sc").run, NOW)


def _pages():
    return {p.path: p for p in pages.build_pages(_view())}


def _body(ps, bdl_id):
    return ps[next(k for k in ps if k.startswith(f"/game/{bdl_id}-"))]


def _blocks(body):
    return re.findall(r'<ul class="notes[^"]*">.*?</ul>', body, flags=re.S)


def test_final_counted_shows_result_before_pregame_notes():
    p = _pages()["/game/9001-lal-bos/"]
    assert "<h2>賽後結果</h2>" in p.body and "<h2>賽前短評</h2>" in p.body
    assert p.body.index("賽後結果") < p.body.index("賽前短評")
    assert 'class="cols"' in p.body
    assert "猜中" in _blocks(p.body)[0]
    assert "賽前預估：" not in p.body          # the result note already states it


def test_upcoming_game_has_no_result_section():
    body = _body(_pages(), 9003).body
    assert "賽後結果" not in body and "<h2>賽前短評</h2>" in body


def test_ineligible_game_has_no_percent_in_notes():
    for blk in _blocks(_body(_pages(), 9004).body):
        assert "%" not in blk and "勝率" not in blk


def test_meta_description_is_date_teams_and_first_note():
    n = 0
    for k, p in _pages().items():
        if not k.startswith("/game/") or "賽前短評" not in p.body:
            continue
        texts = [html.unescape(t) for t in re.findall(r"<p>(.*?)</p>", "".join(_blocks(p.body)))]
        first = next(t for t in texts if "%" not in t)      # descriptions never carry a percent sign
        head, _, note = p.description.partition("。")
        assert re.match(r"\d\d/\d\d（.）(\d\d:\d\d)? .+ 對 .+", head)
        assert note == _note_desc([blurb.Note("1", first)]) and "%" not in p.description
        n += 1
    assert n >= 3


def test_note_desc_truncates_at_comma():
    t = "甲" * 40 + "，" + "乙" * 30 + "，" + "丙" * 30 + "。"
    d = _note_desc([blurb.Note("1", t)])
    assert len(d) <= 80 and d.endswith("。") and "丙" not in d
    assert _note_desc([]) == ""


def test_notes_escaped(monkeypatch):
    monkeypatch.setattr(blurb, "pregame_notes", lambda lg, ctx, h: [blurb.Note("<b>9</b>", "<script>x</script>。")])
    monkeypatch.setattr(blurb, "result_note", lambda lg: blurb.Note("1", "<i>y</i>。"))
    body = _pages()["/game/9001-lal-bos/"].body
    assert "<script>x" not in body and "&lt;script&gt;x" in body and "<i>y" not in body and "<b>9" not in body


def test_null_tipoff_game_has_no_day_crumb():
    v = _view()
    lg = next(x for x in v.page_live if x.game.bdl_id == 9003)
    g0 = dataclasses.replace(lg.game, tipoff_utc=None)
    lg0 = dataclasses.replace(lg, game=g0)
    day = pages._day(g0)
    pg = pages.game_page(lg0, v, {g0.bdl_id}, daily_days=frozenset({day}))
    assert pg.crumbs == [("首頁", "/"), ("比賽", None)]
    assert "/daily/" not in pg.body


# ---------------------------------------------------------------- no duplicate facts between notes and 賽前背景
def _bg(body):
    m = re.search(r'<h2>賽前背景</h2><ul class="facts">(.*?)</ul>', body, flags=re.S)
    return m.group(1) if m else None


def test_background_drops_facts_whose_family_is_in_notes(monkeypatch):
    monkeypatch.setattr(blurb, "pregame_notes", lambda lg, ctx, h: [])
    assert "本季戰績" in (_bg(_body(_pages(), 9003).body) or "")
    monkeypatch.setattr(blurb, "pregame_notes", lambda lg, ctx, h: [blurb.Note("1", "本季。", "season")])
    after = _body(_pages(), 9003).body
    bg = _bg(after)
    assert bg is not None and "本季戰績" not in bg and "Elo" in bg


def test_background_omitted_when_every_fact_is_covered(monkeypatch):
    monkeypatch.setattr(blurb, "pregame_notes", lambda lg, ctx, h: [
        blurb.Note("1", "x。", f) for f in ("elo", "b2b", "form", "season", "rest")])
    after = _body(_pages(), 9003).body
    assert "賽前背景" not in after and 'class="facts"' not in after and "開賽前的兩隊近況數據" not in after


def test_notes_carry_family_and_facts_by_family_matches_facts():
    v = _view()
    ctx = pages.Context(v.all_final, [lg.game for lg in v.page_live])
    for lg in v.page_live:
        for n in blurb.pregame_notes(lg, ctx, []):
            assert n.family in {"prob", "margin", "elo", "form", "b2b", "season", "h2h"}
        assert [t for _, t in ctx.facts_by_family(lg.game)] == ctx.facts(lg.game)
