"""Trigger behaviour against a real Postgres. SKIPPED unless BDL_SCHEMA_DB_TEST=1 and DATABASE_URL are set.

Running it connects to the shared production DB, so it needs the user's consent each time (plan §6 item 2).
Everything happens inside ONE transaction that is rolled back at the end (no row is committed, nothing is
deleted); errors are absorbed with savepoints. The tables must already exist (ensure_bdl_schema was run).
"""
from __future__ import annotations

import os

import pytest

requires_db = pytest.mark.skipif(
    not (os.environ.get("BDL_SCHEMA_DB_TEST") == "1" and os.environ.get("DATABASE_URL")),
    reason="needs BDL_SCHEMA_DB_TEST=1 and DATABASE_URL (touches the production DB; ask the user first)")


def expect_error(cur, sql, params=None):
    cur.execute("SAVEPOINT s")
    try:
        cur.execute(sql, params)
    except Exception:
        cur.execute("ROLLBACK TO SAVEPOINT s")
        return True
    cur.execute("RELEASE SAVEPOINT s")
    return False


@requires_db
def test_predictions_are_append_only_inside_a_rolled_back_transaction():
    from jobs.db_utils import db_connect
    conn = db_connect()
    try:
        conn.autocommit = False
        with conn.cursor() as cur:
            cur.execute("""INSERT INTO public.bdl_games
                (bdl_id, season, season_type, game_date_et, home_abbr, away_abbr, status)
                VALUES (-999001, '2099-00', 'regular', '2099-01-01', 'BOS', 'LAL', 'scheduled')""")
            cur.execute("""INSERT INTO public.bdl_predictions
                (bdl_id, model_name, model_version, config_hash, pred_day_et, pred_margin, sigma, p_home_win,
                 eligible, features, features_hash, is_paper)
                VALUES (-999001, 'test', 'v0', 'h', '2099-01-01', 1.0, 12.0, 0.55, TRUE, '{}', 'fh', TRUE)
                RETURNING prediction_id""")
            pid = cur.fetchone()[0]
            assert expect_error(cur, "UPDATE public.bdl_predictions SET pred_margin = 2 WHERE prediction_id = %s", (pid,))
            cur.execute("UPDATE public.bdl_predictions SET settled_at = now(), win_result = 1 WHERE prediction_id = %s", (pid,))
            assert expect_error(cur, "UPDATE public.bdl_predictions SET win_result = 0 WHERE prediction_id = %s", (pid,))
            assert expect_error(cur, "DELETE FROM public.bdl_predictions WHERE prediction_id = %s", (pid,))
            assert expect_error(cur, "TRUNCATE public.bdl_predictions")
    finally:
        conn.rollback()
        conn.close()
