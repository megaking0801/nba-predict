"""bdl_model_registry access, the confirmation-state guard and the paper flag for the public flow.

SQL here touches only bdl_* tables (the ESPN-side registry is never used). The registry row is the single source of
truth for what is served; the site reads views bdl_v_active_model / bdl_v_model_mode (no pickled payload).
"""
from __future__ import annotations

import datetime as dt
import json
import os
from typing import Dict, List, Optional

import pandas as pd

from jobs.config import (ELO_MODEL_NAME, SC_CONFIG_HASH, SC_LAST_DEV_SEASON, SC_MODEL_NAME)
from jobs.model import deserialize, serialize

ONESHOT_NAME = "margin_sc_confirmation"
MODE_OF = {SC_MODEL_NAME: "sc", ELO_MODEL_NAME: "elo"}

STATE_SQL = "SELECT finished_at, result FROM public.bdl_oneshot WHERE name = %s"
ACTIVE_SQL = ("SELECT model_name, model_version, metrics, is_active FROM public.bdl_model_registry "
              "WHERE model_name = %s AND is_active")
SERVING_SQL = ("SELECT model_name, model_version, config_hash, payload_base64, metrics "
               "FROM public.bdl_model_registry WHERE is_active AND model_name IN (%s, %s) "
               "ORDER BY (model_name = %s) DESC LIMIT 1")
LIVE_BRIER_SQL = ("SELECT bdl_id, p_home_win, margin FROM public.bdl_v_live_record "
                  "WHERE model_name = %s AND model_version = %s AND game_status = 'final' AND NOT score_suspect "
                  "AND margin IS NOT NULL AND game_date_et > %s")
VERSION_SQL = ("SELECT count(*) FROM public.bdl_model_registry "
               "WHERE model_name = %s AND model_version LIKE %s")
INSERT_MODEL_SQL = (
    "INSERT INTO public.bdl_model_registry (model_name, model_version, config_hash, feature_set, feature_names, "
    "ridge_alpha, payload_base64, trained_rows, trained_through, eval_through_date, metrics, gates, is_active) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, FALSE)")
DEACTIVATE_SQL = "UPDATE public.bdl_model_registry SET is_active = FALSE WHERE is_active"
ACTIVATE_SQL = ("UPDATE public.bdl_model_registry SET is_active = TRUE, activated_at = now() "
                "WHERE model_name = %s AND model_version = %s")
MODE_SQL = "SELECT model_mode FROM public.bdl_v_model_mode"
GATE_CHECK_COLS = ("check_id", "run_at", "sc_config_hash", "fs1_model_version", "fs1_config_hash", "through_date",
                   "bdl_max_final_date", "espn_max_final_date", "n_paired", "mean", "lo", "hi", "threshold",
                   "pass", "source_hash")
GATE_SQL = f"SELECT {', '.join(GATE_CHECK_COLS)} FROM public.bdl_gate_checks ORDER BY run_at DESC LIMIT 1"


def bdl_is_paper(environ=None) -> bool:
    """Paper unless PAPER_MODE is exactly "0" (the user decided to keep paper: plan Q5)."""
    env = os.environ if environ is None else environ
    return str(env.get("PAPER_MODE", "1")).strip() != "0"


def connect(readonly: bool = False):
    from jobs.db_utils import db_connect
    conn = db_connect()
    if readonly:
        conn.set_session(readonly=True)
    return conn


def _json(v):
    if v is None or isinstance(v, (dict, list)):
        return v
    return json.loads(v)


def is_missing_table(exc: Exception) -> bool:
    return getattr(exc, "pgcode", None) == "42P01"


# ----- confirmation state -----
def confirmation_state(conn) -> dict:
    """{'finished': bool, 'decision': 'margin_sc'|'margin_elo'|'none'|None, 'result': dict|None}."""
    try:
        with conn.cursor() as cur:
            cur.execute(STATE_SQL, (ONESHOT_NAME,))
            row = cur.fetchone()
    except Exception as exc:
        if not is_missing_table(exc):
            raise
        conn.rollback()
        row = None
    if not row or row[0] is None:
        return {"finished": False, "decision": None, "result": None}
    result = _json(row[1]) or {}
    return {"finished": True, "decision": result.get("decision"), "result": result}


def cut_dev(table: pd.DataFrame) -> pd.DataFrame:
    """season <= SC_LAST_DEV_SEASON, asserted."""
    out = table[table["season"] <= SC_LAST_DEV_SEASON].reset_index(drop=True)
    assert out.empty or out["season"].max() <= SC_LAST_DEV_SEASON
    return out


def cut_for_state(conn, table: pd.DataFrame):
    """Until the one-shot confirmation has finished, every flow works only on season <= 2024-25.
    Returns (table, confirmed). The assertion is the last line of defence before walk_forward."""
    confirmed = confirmation_state(conn)["finished"]
    return (table if confirmed else cut_dev(table)), confirmed


# ----- registry -----
def build_payload(model, feature_names: List[str], sigma: float, model_kind: str,
                  train_through_date: dt.date, oof_metrics: dict, config_hash: str = SC_CONFIG_HASH) -> dict:
    return {"model": model, "model_kind": model_kind, "feature_names": list(feature_names),
            "sigma": float(sigma), "config_hash": config_hash,
            "train_through_date": train_through_date.isoformat(), "oof_metrics": oof_metrics}


def next_version(conn, model_name: str, today_utc: Optional[dt.date] = None) -> str:
    d = today_utc or dt.datetime.now(dt.timezone.utc).date()
    tag = d.strftime("%Y.%m.%d")
    with conn.cursor() as cur:
        cur.execute(VERSION_SQL, (model_name, f"{tag}-r%"))
        n = cur.fetchone()[0]
    return f"{tag}-r{n + 1}"


def save_model(conn, model_name: str, version: str, payload: dict, *, feature_set: str, feature_names: List[str],
               ridge_alpha: float, trained_rows: int, trained_through: dt.date,
               eval_through_date: Optional[dt.date], metrics: dict, gates: dict, activate: bool) -> None:
    """One transaction: insert (inactive); when `activate`, deactivate the current active row(s) and activate
    the new one. The unique index allows one active row per model_name."""
    try:
        with conn.cursor() as cur:
            cur.execute(INSERT_MODEL_SQL, (
                model_name, version, payload["config_hash"], feature_set, json.dumps(feature_names), ridge_alpha,
                serialize(payload), trained_rows, trained_through, eval_through_date,
                json.dumps(metrics, default=str), json.dumps(gates, default=str)))
            if activate:
                cur.execute(DEACTIVATE_SQL)
                cur.execute(ACTIVATE_SQL, (model_name, version))
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def load_active_row(conn, model_name: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(ACTIVE_SQL, (model_name,))
        row = cur.fetchone()
    if not row:
        return None
    return {"model_name": row[0], "model_version": row[1], "metrics": _json(row[2]) or {}, "is_active": row[3]}


def load_live_scored(conn, model_name: str, model_version: str, after_date) -> List[dict]:
    """The active version's counted live predictions on finished games after `after_date` (promotion guard)."""
    with conn.cursor() as cur:
        cur.execute(LIVE_BRIER_SQL, (model_name, model_version, after_date))
        return [{"bdl_id": r[0], "p_home_win": float(r[1]), "margin": r[2]} for r in cur.fetchall()]


def load_serving_model(conn) -> Optional[dict]:
    """The model predict_bdl serves: active margin_sc, else active margin_elo, else None (nothing is written)."""
    with conn.cursor() as cur:
        cur.execute(SERVING_SQL, (SC_MODEL_NAME, ELO_MODEL_NAME, SC_MODEL_NAME))
        row = cur.fetchone()
    if not row:
        return None
    return {"model_name": row[0], "model_version": row[1], "config_hash": row[2],
            "payload": deserialize(row[3]), "metrics": _json(row[4]) or {}}


def model_mode(conn) -> str:
    """'sc' | 'elo' | 'none' from the active registry row (same rule as view bdl_v_model_mode)."""
    with conn.cursor() as cur:
        cur.execute(MODE_SQL)
        row = cur.fetchone()
    return row[0] if row and row[0] else "none"


def latest_gate_check(conn) -> Optional[Dict]:
    """Newest bdl_gate_checks row (written by the research-side jobs.g1b_check) or None."""
    try:
        with conn.cursor() as cur:
            cur.execute(GATE_SQL)
            row = cur.fetchone()
            cols = [d[0] for d in cur.description] if row else []
    except Exception as exc:
        if not is_missing_table(exc):
            raise
        conn.rollback()
        return None
    return dict(zip(cols, row)) if row else None
