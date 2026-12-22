"""One-shot confirmation (margin_sc): guards, claim-before-metrics, decision table. Fakes only:
this file never touches a DB and never writes margin-sc-confirmation.json outside tmp_path."""
from __future__ import annotations

import ast
import datetime as dt
import hashlib
from functools import lru_cache
from pathlib import Path

import pandas as pd
import pytest

from jobs import bdl_gates, config, sc_confirm
from jobs.score_features import build_score_table, bundles_from_rows
from tests.sc_fakes import H, RecConn, synthetic_rows

ROOT = Path(__file__).resolve().parents[1]
GOOD_HASH = sc_confirm.criteria_hash()
SEG_ROWS = [{"bdl_id": i, "game_date_et": dt.date(2026, 1, 1), "status": "final", "margin": 5,
             "score_suspect": False} for i in range(1, 6)]


class Env:
    """connect() factory producing named RecConns that share one event log."""

    def __init__(self, *, nonfinal=0, claim_rowcount=1, existing=None, max_final=dt.date(2026, 12, 15),
                 total=1500, final=None):
        self.log, self.conns = [], []
        self.nonfinal, self.claim_rowcount, self.existing = nonfinal, claim_rowcount, existing
        self.max_final, self.total = max_final, total
        self.final = total if final is None else final

    def connect(self):
        n = len(self.conns) + 1
        c = RecConn([
            H("status <> 'final'", [(self.nonfinal,)]),
            H("SELECT max(game_date_et)", [(self.max_final,)]),
            H("count(*) FILTER", [(self.total, self.final)]),
            H("INSERT INTO public.bdl_oneshot", [], None, rowcount=self.claim_rowcount),
            H("FROM public.bdl_oneshot", [self.existing] if self.existing else [],
              ["criteria_hash", "result", "attempts", "finished_at", "rows_hash", "source_sha256"]),
        ], name=f"c{n}", log=self.log)
        self.conns.append(c)
        return c


@pytest.fixture
def wired(monkeypatch, tmp_path):
    env = Env()
    calls = {"metric": 0, "load": 0}

    def load(conn):
        calls["load"] += 1
        env.log.append(("load", conn.name))
        return pd.DataFrame({"game_id": ["a"], "season": ["2025-26"], "date": [dt.date(2026, 1, 1)]}), SEG_ROWS

    def metrics(table):
        calls["metric"] += 1
        env.log.append(("metric",))
        return {"decision": "margin_sc", "sc": {"mae": 10.6}, "elo": {"mae": 10.7}, "const": {"mae": 11.7}}

    monkeypatch.setattr(sc_confirm, "load_confirm_inputs", load)
    monkeypatch.setattr(sc_confirm, "compute_metrics", metrics)
    return env, calls, tmp_path / "margin-sc-confirmation.json"


def go(env, out, **kw):
    kw.setdefault("environ", {})
    kw.setdefault("confirm_hash", GOOD_HASH)
    return sc_confirm.run(env.connect, out_path=out, **kw)


# ---------------- refusals (nothing connects, nothing printed) ----------------
def test_refuses_if_output_exists(wired, capsys):
    env, calls, out = wired
    out.write_text("{}")
    assert go(env, out) == 2
    assert not env.conns and calls == {"metric": 0, "load": 0}
    assert "mae" not in capsys.readouterr().out.lower()


def test_refuses_without_confirm_hash_or_wrong_hash(wired):
    env, calls, out = wired
    assert go(env, out, confirm_hash=None) == 2
    assert go(env, out, confirm_hash="0" * 64) == 2
    assert not env.conns and not out.exists()


def test_refuses_under_pytest_env(wired):
    env, calls, out = wired
    assert go(env, out, environ={"PYTEST_CURRENT_TEST": "x::y"}) == 2
    assert not env.conns and calls["metric"] == 0


def test_refuses_if_claim_conflict(wired, capsys):
    env, calls, out = wired
    env.claim_rowcount = 0
    env.existing = ("h", {"decision": "margin_sc"}, 1, dt.datetime(2026, 12, 16, tzinfo=dt.timezone.utc), "r", {})
    assert go(env, out) == 2
    assert calls["metric"] == 0 and not out.exists()
    assert "mae" not in capsys.readouterr().out.lower()


def test_precondition_nonfinal_past_games_abort_before_claim(wired, capsys):
    env, calls, out = wired
    env.nonfinal = 3
    assert go(env, out) == 3
    assert not any("INSERT INTO public.bdl_oneshot" in s for c in env.conns for s in c.sqls())
    assert calls == {"metric": 0, "load": 0}
    text = capsys.readouterr().out
    assert "3" in text and "mae" not in text.lower()


# ---------------- claim ordering ----------------
def test_claim_commits_before_any_metric(wired, capsys):
    env, calls, out = wired
    assert go(env, out) == 0
    log = env.log
    claim_idx = next(i for i, e in enumerate(log) if e[0] == "sql" and "INSERT INTO public.bdl_oneshot" in e[2])
    claim_conn = log[claim_idx][1]
    commit_idx = next(i for i, e in enumerate(log) if e == ("commit", claim_conn) and i > claim_idx)
    metric_idx = next(i for i, e in enumerate(log) if e == ("metric",))
    assert claim_idx < commit_idx < metric_idx
    assert log.index(("load", env.conns[0].name)) < claim_idx          # rows_hash needs the data first
    assert out.exists()


def test_no_metric_text_before_claim_commit(wired, capsys, monkeypatch):
    env, calls, out = wired
    seen = {}
    orig = sc_confirm.compute_metrics

    def spy(table):
        seen["stdout_before_metrics"] = capsys.readouterr().out
        return orig(table)

    monkeypatch.setattr(sc_confirm, "compute_metrics", spy)
    go(env, out)
    assert "mae" not in seen["stdout_before_metrics"].lower()
    assert "brier" not in seen["stdout_before_metrics"].lower()


def test_claim_uses_separate_connection(wired):
    env, calls, out = wired
    go(env, out)
    assert len(env.conns) == 3
    data, claim, result = env.conns
    assert any("INSERT INTO public.bdl_oneshot" in s for s in claim.sqls())
    assert not any("bdl_oneshot" in s for s in data.sqls() if "INSERT" in s or "UPDATE" in s)
    assert any(s.startswith("UPDATE public.bdl_oneshot") and "result" in s for s in result.sqls())
    assert claim.commits >= 1 and result.commits == 1
    params = [p for s, p in claim.calls if "INSERT INTO public.bdl_oneshot" in s][0]
    assert params[0] == "margin_sc_confirmation" and params[1] == GOOD_HASH and 1 in params


def _orig(env_rows=None):
    """(rows_hash, source_sha256) exactly as the wired fixture computes them for SEG_ROWS."""
    return sc_confirm.rows_hash(SEG_ROWS), sc_confirm.source_sha256()


def test_attempt_counter_and_resume_rules(wired):
    env, calls, out = wired
    rh, src = _orig()
    env.claim_rowcount = 0
    env.existing = (GOOD_HASH, None, 1, None, rh, src)            # crashed before a result
    assert go(env, out) == 2 and calls["metric"] == 0             # no --resume flag -> refuse
    env2 = Env(claim_rowcount=0, existing=(GOOD_HASH, None, 1, None, rh, src))
    env2.log = env.log
    assert sc_confirm.run(env2.connect, confirm_hash=GOOD_HASH, out_path=out, resume=True, environ={}) == 0
    ups = [s for c in env2.conns for s in c.sqls() if "attempts = attempts + 1" in s]
    assert len(ups) == 1 and calls["metric"] == 1
    # a resume against a different criteria hash is refused
    env3 = Env(claim_rowcount=0, existing=("otherhash", None, 1, None, rh, src))
    out2 = out.with_name("x.json")
    assert sc_confirm.run(env3.connect, confirm_hash=GOOD_HASH, out_path=out2, resume=True, environ={}) == 2


@pytest.mark.parametrize("what", ["rows_hash", "source", "attempts", "source_json_string_ok"])
def test_resume_requires_identical_hashes_and_attempt_budget(wired, what, capsys):
    env, calls, out = wired
    rh, src = _orig()
    row = {"rows_hash": rh, "source": src, "attempts": 1}
    if what == "rows_hash":
        row["rows_hash"] = "0" * 64
    elif what == "source":
        row["source"] = dict(src, **{"features.py": "x" * 64})
    elif what == "attempts":
        row["attempts"] = 2                                         # a 2nd resume would be the 3rd attempt
    elif what == "source_json_string_ok":
        import json as _json
        row["source"] = _json.dumps(src)
    env2 = Env(claim_rowcount=0, existing=(GOOD_HASH, None, row["attempts"], None, row["rows_hash"], row["source"]))
    env2.log = env.log
    code = sc_confirm.run(env2.connect, confirm_hash=GOOD_HASH, out_path=out, resume=True, environ={})
    if what == "source_json_string_ok":
        assert code == 0 and calls["metric"] == 1
    else:
        assert code == 2 and calls["metric"] == 0 and not out.exists()
        assert not any("attempts = attempts + 1" in s for c in env2.conns for s in c.sqls())
        assert "refused" in capsys.readouterr().out


def test_resume_refuses_when_original_claim_has_no_hashes(wired):
    env, calls, out = wired
    env2 = Env(claim_rowcount=0, existing=(GOOD_HASH, None, 1, None, None, None))
    env2.log = env.log
    assert sc_confirm.run(env2.connect, confirm_hash=GOOD_HASH, out_path=out, resume=True, environ={}) == 2


def test_result_present_never_reruns(wired):
    env, calls, out = wired
    env.claim_rowcount = 0
    env.existing = (GOOD_HASH, {"decision": "margin_sc"}, 1, dt.datetime(2026, 12, 16, tzinfo=dt.timezone.utc), "r", {})
    assert go(env, out, resume=True) == 2
    assert calls["metric"] == 0 and not out.exists()


# ---------------- hashes ----------------
def test_source_sha256_covers_required_files():
    h = sc_confirm.source_sha256()
    assert set(h) == {"features.py", "config.py", "teams.py", "score_features.py", "bdl_gates.py",
                      "sc_confirm.py", "evaluate.py", "model.py"}
    assert h["features.py"] == hashlib.sha256((ROOT / "jobs" / "features.py").read_bytes()).hexdigest()


def test_rows_hash_changes_with_data():
    a = sc_confirm.rows_hash(SEG_ROWS)
    assert a == sc_confirm.rows_hash(list(reversed(SEG_ROWS)))
    changed = [dict(r) for r in SEG_ROWS]
    changed[0]["margin"] = 6
    assert sc_confirm.rows_hash(changed) != a
    changed = [dict(r) for r in SEG_ROWS]
    changed[0]["score_suspect"] = True
    assert sc_confirm.rows_hash(changed) != a


def test_criteria_hash_covers_gates_alpha_features(monkeypatch):
    base = sc_confirm.criteria_hash()
    monkeypatch.setitem(config.SC_GATES, "g2_cal_intercept_abs", 0.4)
    assert sc_confirm.criteria_hash() != base
    monkeypatch.setitem(config.SC_GATES, "g2_cal_intercept_abs", 0.3)
    monkeypatch.setattr(config, "SC_RIDGE_ALPHA", 30.0)
    assert sc_confirm.criteria_hash() != base


def test_print_criteria_hash_needs_no_db(capsys):
    assert sc_confirm.main(["--print-criteria-hash"], environ={}, connect=None) == 0
    assert capsys.readouterr().out.strip() == GOOD_HASH


def test_confirm_through_is_literal_2026_12_15():
    assert config.SC_CONFIRM_THROUGH == dt.date(2026, 12, 15)
    tree = ast.parse((ROOT / "jobs" / "config.py").read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.Assign)
                and getattr(n.targets[0], "id", "") == "SC_CONFIRM_THROUGH")
    assert [a.value for a in node.value.args] == [2026, 12, 15]                # literal, not computed
    src = (ROOT / "jobs" / "sc_confirm.py").read_text(encoding="utf-8")
    assert "--through" not in src and "--date" not in src and "--seasons" not in src


# ---------------- segment + metrics (real walk-forward on synthetic data) ----------------
@lru_cache(maxsize=1)
def _table():
    return build_score_table(bundles_from_rows(synthetic_rows()))


def test_segment_rows_only():
    t = _table()
    seg = sc_confirm.confirm_segment(t)
    assert seg["season"].min() >= "2025-26" and seg["date"].max() <= config.SC_CONFIRM_THROUGH
    assert len(seg) < len(t)
    assert "2026-12-20" not in {str(d) for d in seg["date"]}


def test_compute_metrics_same_games_and_no_rows_after_cutoff(monkeypatch):
    seen = []
    from jobs import evaluate
    real = evaluate.walk_forward

    def spy(df, kind, **kw):
        seen.append((kind, df["date"].max(), kw.get("ridge_alpha")))
        return real(df, kind, **kw)

    monkeypatch.setattr(sc_confirm, "walk_forward", spy)
    res = sc_confirm.compute_metrics(_table())
    assert all(d <= config.SC_CONFIRM_THROUGH for _, d, _ in seen)
    assert {k for k, _, _ in seen} == {"ridge", "elo", "const"}
    assert {a for k, _, a in seen if k != "const"} == {10.0}
    assert res["sc"]["n"] == res["elo"]["n"] == res["const"]["n"] > 0
    assert res["decision"] in {"margin_sc", "margin_elo", "none"}
    assert {"lo", "hi", "mean"} <= set(res["bootstrap"]["mae_sc_minus_const"])


# ---------------- decision table ----------------
SC_OK = {"n": 1500, "mae": 10.6, "bias": 0.0, "win_brier": 0.2171, "cal_slope": 1.08, "cal_intercept": -0.05}
ELO_OK = {"n": 1500, "mae": 10.7, "win_brier": 0.2178, "cal_slope": 1.0, "cal_intercept": 0.0, "bias": 0.0}
CONST = {"n": 1500, "mae": 11.7}


def test_decision_table():
    d = bdl_gates.confirmation_decision
    assert d(SC_OK, ELO_OK, CONST)["decision"] == "margin_sc"
    # sc fails G2' brier, elo passes G1a -> margin_elo
    assert d(dict(SC_OK, win_brier=0.23), ELO_OK, CONST)["decision"] == "margin_elo"
    # sc fails G1a, elo passes G1a -> margin_elo
    assert d(dict(SC_OK, mae=11.6), ELO_OK, CONST)["decision"] == "margin_elo"
    # both fail G1a -> none
    assert d(dict(SC_OK, mae=11.6), dict(ELO_OK, mae=11.6), CONST)["decision"] == "none"
    # sc fails G2', elo fails G1a -> none
    assert d(dict(SC_OK, cal_slope=1.5), dict(ELO_OK, mae=11.6), CONST)["decision"] == "none"
    # G3 (bias) and G1b do not enter the confirmation: sc still passes
    out = d(dict(SC_OK, bias=9.9), ELO_OK, CONST)
    assert out["decision"] == "margin_sc" and "G3" not in " ".join(out["sc_reasons"])
    # elo calibration is reported, not judged
    assert d(dict(SC_OK, win_brier=0.23), dict(ELO_OK, cal_slope=3.0, cal_intercept=2.0), CONST)["decision"] == "margin_elo"


def test_other_flows_never_import_sc_confirm():
    # train_sc / backtest / g1b / predict only READ bdl_oneshot.result
    for name in ("train_sc", "backtest_bdl", "g1b_check", "predict_bdl"):
        tree = ast.parse((ROOT / "jobs" / f"{name}.py").read_text())
        mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert "jobs.sc_confirm" not in mods, name


# ---------------- E: fail-closed preconditions and --check ----------------
def _no_claim(env):
    return not any("INSERT INTO public.bdl_oneshot" in s for c in env.conns for s in c.sqls())


@pytest.mark.parametrize("kw,needle", [
    (dict(max_final=dt.date(2026, 12, 14)), "max final game_date_et"),
    (dict(max_final=None), "max final game_date_et"),
    (dict(total=1500, final=1498), "not all final"),
    (dict(total=0, final=0), "no games"),
    (dict(nonfinal=2), "not all final"),
])
def test_preconditions_fail_closed_before_claim(wired, capsys, kw, needle):
    env, calls, out = wired
    for k, v in kw.items():
        setattr(env, k, v)
    if "total" in kw:
        env.final = kw["final"]
    assert go(env, out) == 3
    assert _no_claim(env) and calls == {"metric": 0, "load": 0} and not out.exists()
    text = capsys.readouterr().out
    assert needle in text and "mae" not in text.lower()


def test_window_count_query_uses_segment_and_final_only_counts():
    sql = " ".join(sc_confirm.WINDOW_COUNT_SQL.split())
    assert "season >= %s" in sql and "game_date_et <= %s" in sql and "season_type = ANY(%s)" in sql
    assert "FILTER (WHERE status = 'final')" in sql
    assert set(sc_confirm.SEGMENT_SEASON_TYPES) == {"regular", "playin", "playoffs"}


def test_check_mode_prints_counts_and_claims_nothing(wired, capsys):
    env, calls, out = wired
    assert sc_confirm.main(["--check"], environ={}, connect=env.connect) == 0
    text = capsys.readouterr().out
    assert "window_total=1500" in text and "window_final=1500" in text and "nonfinal=0" in text
    assert _no_claim(env) and calls == {"metric": 0, "load": 0} and not out.exists()
    assert not any(s.split()[0] in ("INSERT", "UPDATE", "DELETE") for c in env.conns for s in c.sqls())
    env2 = Env(total=1500, final=1490, nonfinal=10)
    assert sc_confirm.main(["--check"], environ={}, connect=env2.connect) == 3
    assert "NOT READY" in capsys.readouterr().out and _no_claim(env2)
