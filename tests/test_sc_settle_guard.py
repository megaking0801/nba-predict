"""Append-only guard for bdl_predictions, settlement SQL, additive/idempotent DDL, live-record view.
All static or fake-connection tests: nothing here talks to Postgres (see test_bdl_schema_db.py)."""
from __future__ import annotations

import ast
import re
from pathlib import Path

from jobs import bdl_schema, settle_bdl
from tests.sc_fakes import H, RecConn

ROOT = Path(__file__).resolve().parents[1]
SQL_START = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH|TRUNCATE)\b", re.I)


def sql_constants(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and SQL_START.match(n.value)]


def all_py(*dirs):
    for d in dirs:
        yield from sorted((ROOT / d).rglob("*.py"))


def norm(s):
    return " ".join(s.split())


# ---------------- settle ----------------
def test_settle_sql_sets_only_two_columns():
    sql = norm(settle_bdl.SETTLE_SQL)
    assert sql.startswith("UPDATE public.bdl_predictions")
    set_clause = sql.split(" SET ")[1].split(" FROM ")[0]
    assert re.findall(r"(?:^|,)\s*(\w+)\s*=", set_clause) == ["settled_at", "win_result"]
    for needle in ("p.settled_at IS NULL", "NOT g.score_suspect", "g.status = 'final'", "g.margin IS NOT NULL"):
        assert needle in sql
    assert "g.margin > 0" in sql                      # win_result = home won, same meaning as predictions.win_result


def test_settle_runs_one_update_and_commits():
    conn = RecConn([H("UPDATE public.bdl_predictions", [], None, rowcount=4)])
    assert settle_bdl.settle(conn) == 4
    assert [s for s in conn.sqls() if s.startswith("UPDATE")] == [norm(settle_bdl.SETTLE_SQL)]
    assert conn.commits == 1


def test_no_delete_or_other_update_on_bdl_predictions():
    for path in all_py("jobs", "webui"):
        for sql in sql_constants(path):
            n = norm(sql)
            if "bdl_predictions" in n and re.match(r"(?i)(UPDATE|DELETE|TRUNCATE)", n):
                assert path.name == "settle_bdl.py" and n.upper().startswith("UPDATE"), (path, n[:80])
            if re.match(r"(?i)DELETE\s+FROM", n) and "bdl_" in n:
                assert path.name == "backtest_bdl.py" and re.match(r"(?i)DELETE FROM public\.bdl_backtest", n), (path, n[:80])
            if "bdl_" in n and path.parts[-3:-1] == ("webui", "public"):
                assert not re.match(r"(?i)(INSERT|UPDATE|DELETE|TRUNCATE)", n), (path, n[:80])


# ---------------- schema ----------------
def all_ddl() -> str:
    return "\n".join([bdl_schema.BDL_DDL, *bdl_schema.BDL_SC_STATEMENTS])


def test_schema_ddl_additive_idempotent():
    ddl = all_ddl()
    assert not re.search(r"\bDROP\b", ddl, re.I)
    for line in ddl.splitlines():
        if re.search(r"\bTRUNCATE\b", line, re.I):                    # only the guard's own BEFORE TRUNCATE trigger
            assert re.search(r"BEFORE TRUNCATE|TG_OP = 'TRUNCATE'|TRUNCATE\)", line), line
    for m in re.finditer(r"CREATE\s+(UNIQUE\s+)?(TABLE|INDEX)\s+(?!IF NOT EXISTS)", ddl, re.I):
        raise AssertionError(ddl[m.start():m.start() + 60])
    for stmt in bdl_schema.BDL_SC_STATEMENTS:
        s = stmt.strip()
        assert s.startswith(("CREATE TABLE IF NOT EXISTS", "CREATE UNIQUE INDEX IF NOT EXISTS",
                             "CREATE INDEX IF NOT EXISTS", "DO $", "CREATE OR REPLACE VIEW")), s[:60]
    assert not re.search(r"ALTER TABLE[^;]*\bDROP\b", ddl, re.I)


def test_trigger_and_function_created_only_if_missing():
    blocks = [s for s in bdl_schema.BDL_SC_STATEMENTS if s.strip().startswith("DO $")]
    assert blocks
    n_trig = n_func = 0
    for b in blocks:
        for m in re.finditer(r"CREATE TRIGGER (\w+)", b):
            n_trig += 1
            before = b[:m.start()]
            assert f"tgname = '{m.group(1)}'" in before and "pg_trigger" in before and "IF NOT EXISTS" in before
        if "CREATE FUNCTION" in b:
            n_func += 1
            assert "pg_proc" in b and b.index("pg_proc") < b.index("CREATE FUNCTION")
        assert "CREATE OR REPLACE FUNCTION" not in b
    assert n_trig == 3 and n_func == 1                                  # DELETE, UPDATE, TRUNCATE; one function
    text = " ".join(blocks)
    for needle in ("BEFORE DELETE", "BEFORE UPDATE", "BEFORE TRUNCATE", "FOR EACH ROW", "FOR EACH STATEMENT",
                   "(to_jsonb(NEW) - 'settled_at' - 'win_result') IS DISTINCT FROM",
                   "OLD.settled_at IS NOT NULL", "RAISE EXCEPTION"):
        assert needle in text, needle


def test_docstring_says_it_runs_every_day():
    doc = bdl_schema.__doc__
    assert "ingest_bdl.daily" in doc and "DROP" in doc and "trigger" in doc.lower()
    assert "every" in doc.lower()


def test_ensure_schema_runs_every_statement_with_one_commit():
    conn = RecConn()
    bdl_schema.ensure_bdl_schema(conn)
    assert len(conn.calls) == 1 + len(bdl_schema.BDL_SC_STATEMENTS) and conn.commits == 1


def test_fk_only_to_teams_and_bdl_tables():
    refs = re.findall(r"REFERENCES\s+([\w.]+)", all_ddl())
    assert refs and all(r in ("public.teams", "public.bdl_games") for r in refs), refs
    for t in re.findall(r"(?:FROM|JOIN)\s+(?:public\.)?(\w+)", all_ddl()):
        assert t.startswith(("bdl_", "pg_")) or t in ("teams",), t


def test_registry_columns_and_unique_active_index():
    ddl = " ".join(all_ddl().split())
    body = re.search(r"CREATE TABLE IF NOT EXISTS public\.bdl_model_registry \((.*?)\); CREATE", ddl).group(1)
    for col in ("model_name", "model_version", "config_hash", "feature_set", "ridge_alpha", "trained_at",
                "activated_at", "is_active", "eval_through_date", "metrics JSONB", "gates JSONB",
                "payload_base64", "trained_through", "PRIMARY KEY (model_name, model_version)"):
        assert col in body, col
    assert "config_hash TEXT NOT NULL" in body
    assert "CREATE UNIQUE INDEX IF NOT EXISTS uq_bdl_model_active ON public.bdl_model_registry (model_name) WHERE is_active" in ddl


def test_model_mode_view_has_no_payload_and_three_modes():
    v = " ".join(next(s for s in bdl_schema.BDL_SC_STATEMENTS if "bdl_v_model_mode" in s).split())
    assert "payload_base64" not in v
    for needle in ("'sc'", "'elo'", "'none'", "margin_sc", "margin_elo", "AS model_mode"):
        assert needle in v
    a = " ".join(next(s for s in bdl_schema.BDL_SC_STATEMENTS if "bdl_v_active_model" in s).split())
    assert "payload_base64" not in a and "WHERE is_active" in a and "eval_through_date" in a and "gates" in a


def test_predictions_table_shape():
    ddl = " ".join(all_ddl().split())
    body = re.search(r"CREATE TABLE IF NOT EXISTS public\.bdl_predictions \((.*?)\); CREATE", ddl).group(1)
    for col in ("prediction_id", "bdl_id INTEGER NOT NULL REFERENCES public.bdl_games(bdl_id)", "model_name",
                "model_version", "config_hash", "predicted_at TIMESTAMPTZ NOT NULL DEFAULT now()",
                "pred_day_et DATE NOT NULL", "pred_margin", "sigma", "p_home_win", "eligible",
                "games_played_min", "features JSONB", "features_hash", "is_paper BOOLEAN NOT NULL",
                "settled_at", "win_result", "UNIQUE (bdl_id, model_version, pred_day_et, features_hash)"):
        assert col in body, col


# ---------------- live view ----------------
def live_view() -> str:
    return " ".join(next(s for s in bdl_schema.BDL_SC_STATEMENTS if "VIEW public.bdl_v_live_record" in s).split())


def test_live_view_filters():
    v = live_view()
    for needle in ("DISTINCT ON (p.bdl_id)", "ORDER BY p.bdl_id, p.predicted_at DESC", "p.predicted_at < g.tipoff_utc",
                   "g.tipoff_utc IS NOT NULL", "p.pred_day_et = g.game_date_et"):
        assert needle in v, needle
    assert "BETWEEN" not in v                      # decision A: only same-ET-day predictions are counted
    out = re.search(r"SELECT DISTINCT ON \(p\.bdl_id\) (.*?) FROM", v).group(1)
    names = [re.split(r"\s+AS\s+", c.strip())[-1].split(".")[-1] for c in re.split(r",\s*(?![^()]*\))", out)]
    for col in ("bdl_id", "model_name", "model_version", "predicted_at", "pred_day_et", "tipoff_utc",
                "game_date_et", "is_paper", "eligible", "pred_margin", "p_home_win", "is_cup_final",
                "score_suspect", "home_won_now", "correct_now", "margin"):
        assert col in names, col
    # result is derived from bdl_games at read time, never from the audit columns
    assert "win_result" not in v and "settled_at" not in v
    assert "g.margin > 0" in v and "NOT g.score_suspect" in v and "g.status = 'final'" in v


def test_live_coverage_counts_null_tipoff_instead_of_dropping_them():
    v = " ".join(next(s for s in bdl_schema.BDL_SC_STATEMENTS if "VIEW public.bdl_v_live_coverage" in s).split())
    for needle in ("n_final", "n_with_counted_prediction", "n_tipoff_null", "n_ineligible", "bdl_v_live_record"):
        assert needle in v


def test_correction_changes_live_result_not_win_result():
    """A score correction after settlement: win_result (first settlement) is frozen by the trigger and the
    settle UPDATE cannot touch it again (settled_at IS NULL); the live view re-derives from bdl_games.margin."""
    sql = norm(settle_bdl.SETTLE_SQL)
    assert "p.settled_at IS NULL" in sql
    v = live_view()
    assert "g.margin > 0" in v and "p.win_result" not in v
    triggers = " ".join(s for s in bdl_schema.BDL_SC_STATEMENTS if "bdl_predictions_guard" in s)
    assert "OLD.settled_at IS NOT NULL" in triggers                      # second change of win_result raises


def test_pre_game_view_is_the_display_variant_of_the_live_view():
    """Decision A: tomorrow's predictions are shown (bdl_v_pre_game_pred, `counted` last) but never counted."""
    live = " ".join(next(s for s in bdl_schema.BDL_SC_STATEMENTS if "VIEW public.bdl_v_live_record" in s).split())
    pre = " ".join(next(s for s in bdl_schema.BDL_SC_STATEMENTS if "VIEW public.bdl_v_pre_game_pred" in s).split())
    assert "p.pred_day_et = g.game_date_et" in live
    assert "p.pred_day_et BETWEEN g.game_date_et - 1 AND g.game_date_et" in pre
    assert "(p.pred_day_et = g.game_date_et) AS counted FROM" in pre
    head = lambda v: v.split(" FROM ")[0].split("AS", 1)[1]
    assert head(pre).replace(", (p.pred_day_et = g.game_date_et) AS counted", "").replace("bdl_v_pre_game_pred", "") \
        .strip().endswith("g.is_cup_final, g.score_suspect")
    assert "CREATE OR REPLACE VIEW" in pre                                   # idempotent
    # the coverage view (and first_live_at) read the strict view only
    cov = " ".join(next(s for s in bdl_schema.BDL_SC_STATEMENTS if "VIEW public.bdl_v_live_coverage" in s).split())
    assert "bdl_v_live_record" in cov and "bdl_v_pre_game_pred" not in cov
