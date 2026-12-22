"""The public (bdl) flow touches only bdl_* tables: static SQL scan, executed-SQL recording through every
entry point, import allow-list, no shared registry, and fs1 files byte-identical to before stage C."""
from __future__ import annotations

import ast
import datetime as dt
import hashlib
import re
from functools import lru_cache
from pathlib import Path

import pytest

from jobs import (backtest_bdl, bdl_model, config, g1b_check, ingest_bdl, predict_bdl, sc_confirm, sc_power,
                  settle_bdl, train_sc)
from tests.sc_fakes import (H, LOAD_COLS, UPCOMING_COLS, RecConn, rows_handler, synthetic_rows, team_list,
                            upcoming_handler, upcoming_row)

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ["ingest_bdl", "score_features", "bdl_gates", "bdl_model", "train_sc", "sc_confirm", "predict_bdl",
          "settle_bdl", "backtest_bdl", "run_public"]
SQL_START = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH)\b", re.I)
TABLE_REF = re.compile(r"\b(?:FROM|JOIN|INTO|UPDATE)\s+(?:ONLY\s+)?(?:public\.)?([A-Za-z_][\w]*)", re.I)


def sql_strings(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and SQL_START.match(n.value)]


def tables(sql: str):
    return [t for t in TABLE_REF.findall(sql) if t.upper() not in ("SELECT", "SET")]


def test_public_sql_only_bdl_tables():
    seen = 0
    for name in PUBLIC:
        for sql in sql_strings(ROOT / "jobs" / f"{name}.py"):
            seen += 1
            for t in tables(sql):
                assert t.startswith("bdl_"), (name, t, sql[:90])
    assert seen >= 15
    # the schema file may only reference public.teams besides bdl_*
    ddl = (ROOT / "jobs" / "bdl_schema.py").read_text()
    assert set(re.findall(r"REFERENCES\s+([\w.]+)", ddl)) <= {"public.teams", "public.bdl_games"}


def test_research_side_modules_write_only_what_they_should():
    for sql in sql_strings(ROOT / "jobs" / "g1b_check.py"):
        if re.match(r"(?i)\s*(INSERT|UPDATE|DELETE)", sql):
            assert re.match(r"(?i)\s*INSERT INTO public\.bdl_gate_checks", sql), sql[:80]
    for sql in sql_strings(ROOT / "jobs" / "sc_power.py"):
        assert re.match(r"(?i)\s*SELECT", sql)


# ---------------- executed SQL through each entry point ----------------
@lru_cache(maxsize=1)
def _rows():
    return synthetic_rows()


def iso_conn(finished=True, name="c"):
    rows = _rows()
    T = team_list()
    up = [upcoming_row(95001, dt.date(2026, 12, 16), T[0], T[1],
                       tipoff=dt.datetime(2026, 12, 17, 0, 30, tzinfo=dt.timezone.utc))]
    seg = [(r["bdl_id"], r["game_date_et"], "final", r["margin"], False) for r in rows
           if r["season"] >= "2025-26" and r["game_date_et"] <= config.SC_CONFIRM_THROUGH]
    return RecConn([
        H("SELECT bdl_id, game_date_et, status, margin, score_suspect", seg,
          ["bdl_id", "game_date_et", "status", "margin", "score_suspect"]),
        H("SELECT count(*) FROM public.bdl_games", [(0,)]),
        H("SELECT max(game_date_et)", [(config.SC_CONFIRM_THROUGH,)]),
        H("count(*) FILTER (WHERE status = 'final') FROM public.bdl_games", [(len(seg), len(seg))]),
        H("FROM public.bdl_v_live_record", []),
        H("SELECT max(fetched_at)", [(dt.datetime(2026, 12, 16, tzinfo=dt.timezone.utc),)]),
        H("status <> 'final'", upcoming_handler(up), UPCOMING_COLS),
        H("FROM public.bdl_games", rows_handler(rows), LOAD_COLS),
        H("FROM public.bdl_oneshot", [(dt.datetime(2026, 12, 17, tzinfo=dt.timezone.utc), {"decision": "margin_sc"})]
          if finished else [(None, None)], ["finished_at", "result"]),
        H("SELECT count(*) FROM public.bdl_model_registry", [(0,)]),
        H("FROM public.bdl_model_registry", []),
        H("FROM public.bdl_gate_checks", []),
    ], name=name)


def assert_bdl_only(conn):
    assert conn.calls, "entry point executed no SQL"
    for sql in conn.sqls():
        for t in tables(sql):
            assert t.startswith("bdl_"), sql[:120]


def test_public_entrypoints_execute_only_bdl_sql(tmp_path):
    conns = []

    def mk(**kw):
        c = iso_conn(**kw)
        conns.append(c)
        return c

    quiet = lambda *a, **k: None
    now = dt.datetime(2026, 12, 20, 12, 0, tzinfo=dt.timezone.utc)
    predict_bdl.predict(mk(), now_utc=now)
    settle_bdl.settle(mk())
    train_sc.run(mk(finished=False), dry_run=True, now=now, echo=quiet)
    train_sc.run(mk(), model="margin_sc", now=now, echo=quiet)
    backtest_bdl.run(mk(), echo=quiet)
    bdl_model.model_mode(mk())
    bdl_model.latest_gate_check(mk())
    bdl_model.next_version(mk(), "margin_sc")
    bdl_model.load_serving_model(mk())
    assert sc_confirm.run(lambda: mk(), confirm_hash=sc_confirm.criteria_hash(), environ={},
                          out_path=tmp_path / "out.json") == 0
    out = tmp_path / "out.json"
    assert out.exists() and '"decision"' in out.read_text()
    from jobs import run_public
    run_public.latest_fetch(mk())
    ingest_bdl.daily(client=type("C", (), {"iter_games": lambda self, p: iter(())})(), conn=mk(),
                     now_utc=now, ensure=lambda c: None)
    for c in conns:
        assert_bdl_only(c)


# ---------------- imports ----------------
ALLOWED_FROM = {
    "jobs.evaluate": {"walk_forward", "margin_metrics", "team_coverage"},
    "jobs.model": {"estimate_sigma", "fit_candidate", "fit_ridge", "margin_to_win_prob", "serialize",
                   "deserialize"},
    "jobs.features": {"FeatureBuilder", "TeamState", "shrunk"},
}
FORBIDDEN_MODULES = {"jobs.train", "jobs.schema", "jobs.score_ablation", "jobs.feature_ablation", "webui.render",
                     "jobs.picks", "jobs.predict_daily", "jobs.settle", "jobs.run_daily", "jobs.g1b_check",
                     "jobs.sc_power"}


def test_public_imports_allowlist():
    for name in PUBLIC:
        tree = ast.parse((ROOT / "jobs" / f"{name}.py").read_text())
        for n in ast.walk(tree):
            mods = []
            if isinstance(n, ast.ImportFrom) and n.module:
                mods = [n.module]
                if n.module in ALLOWED_FROM:
                    assert {a.name for a in n.names} <= ALLOWED_FROM[n.module], (name, n.module, [a.name for a in n.names])
                if n.module == "jobs":
                    mods += [f"jobs.{a.name}" for a in n.names]
            elif isinstance(n, ast.Import):
                mods = [a.name for a in n.names]
            for m in mods:
                assert m not in FORBIDDEN_MODULES, (name, m)
                assert not m.startswith("webui"), (name, m)
            if isinstance(n, ast.Call):
                fn = n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", "")
                assert fn not in ("load_bundles", "load_closing_lines", "build_feature_table",
                                  "connect_readonly"), (name, fn)


def test_registry_not_shared():
    for name in PUBLIC:
        src = (ROOT / "jobs" / f"{name}.py").read_text()
        assert "model_registry_v2" not in src and "games_v2" not in src, name
        for sql in sql_strings(ROOT / "jobs" / f"{name}.py"):
            assert not re.search(r"(?<![\w])(public\.)?predictions\b", sql), (name, sql[:80])


FS1_SHA256 = {
    "features.py": "f462271e4b9747e092b3d14e80799c956252599a15cc80fc5ade51dca1e968f1",
    "train.py": "0d221efe0f8255c019e7fb8323f70c55d033775922b2233f1c16f90d503260f6",
    "predict_daily.py": "7009eaac938f50b9c9c07e796b8e8ff6def36c64a7710ea39873874c9db5466a",
    "evaluate.py": "5223d8d0fbc730c0bb5cda16ae450022319206875bc82fc7529ebffa9cc83cf7",
    "model.py": "c72554f43bdcb6514eba0ccfbb68fa7f3288e52189c62accd9b89d97ed1f0af7",
    "schema.py": "2722afaf2a02276861867d55b1b105133ad7c66cd05f58b943201ae50d6d42bf",
}


@pytest.mark.parametrize("fname", sorted(FS1_SHA256))
def test_fs1_untouched(fname):
    """sha256 recorded before stage C was implemented (2026-12-16). A deliberate fs1 change must update this."""
    assert hashlib.sha256((ROOT / "jobs" / fname).read_bytes()).hexdigest() == FS1_SHA256[fname]
