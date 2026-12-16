"""train_sc --model auto: picks the model from the confirmation decision; never writes without one.
No DB, no network."""
from __future__ import annotations

import pytest

from jobs import train_sc
from tests.test_sc_gates import NOW, _gate_dict, make_conn

QUIET = lambda *a, **k: None
WRITES = ("INSERT", "UPDATE", "DELETE")


@pytest.mark.parametrize("kw", [dict(finished=False, decision=None), dict(decision="none"),
                                dict(decision=None)])
def test_auto_without_a_usable_decision_writes_nothing(kw):
    conn = make_conn(**kw)
    out = train_sc.run(conn, model="auto", activate=True, now=NOW, echo=QUIET)
    assert out["status"] == "no_decision" and out["promote"] is False
    assert not any(s.startswith(WRITES) for s in conn.sqls())
    assert not any("bdl_games" in s for s in conn.sqls()), "must stop before loading any data"


def test_auto_picks_the_confirmed_model(monkeypatch):
    monkeypatch.setattr(train_sc, "check_gates_sc", lambda *a, **k: (True, []))
    conn = make_conn(decision="margin_sc", gate=_gate_dict())
    out = train_sc.run(conn, model="auto", activate=False, now=NOW, echo=QUIET)
    assert out["status"] == "saved_inactive" and out["model"] == "margin_sc"
    assert any(s.startswith("INSERT") for s in conn.sqls())
    assert not any("is_active = TRUE" in s for s in conn.sqls())


def test_auto_elo_decision_trains_elo():
    conn = make_conn(decision="margin_elo")
    out = train_sc.run(conn, model="auto", activate=False, now=NOW, echo=QUIET)
    assert out.get("model") == "margin_elo", out


def test_explicit_model_unchanged_and_unknown_still_refused():
    assert train_sc.run(make_conn(), model="nope", now=NOW, echo=QUIET)["status"] == "refused"


def test_cli_accepts_auto_and_exit_code_zero_on_no_decision(monkeypatch):
    conn = make_conn(decision="none")
    monkeypatch.setattr(train_sc, "connect", lambda readonly=False: conn)
    monkeypatch.setattr(conn, "close", lambda: None, raising=False)
    assert train_sc.main(["--model", "auto"]) == 0
