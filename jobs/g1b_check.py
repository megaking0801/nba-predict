"""G1b, research side: paired dMAE of sc1 (bdl) against fs1 (ESPN), written weekly to bdl_gate_checks.

    python -m jobs.g1b_check --dry-run   # compute and print only
    python -m jobs.g1b_check             # WRITES one row (INSERT only) to bdl_gate_checks; needs the user's consent

NOT a public module: it reads the ESPN tables (games_v2 and friends, through jobs.features). Its only write is
INSERT INTO bdl_gate_checks. The public side (train_sc) never reads ESPN: it only reads the newest row and
fails closed (bdl_gates.g1b_row_verdict). Both tables are cut to season <= 2024-25 until the one-shot confirmation
has finished (bdl_model.cut_for_state). If the ESPN flow has stopped (its newest final game is more than
SC_FRESH_DAYS behind bdl) this job raises and writes nothing, so the newest row goes stale and promotion stops.
Same pairing and bootstrap as stage B (jobs.score_ablation.pair_reference; 99% block bootstrap, seed 0, 14 days).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path
from typing import List, Optional

import pandas as pd

from jobs import config
from jobs.bdl_model import connect, cut_dev, cut_for_state
from jobs.config import CONFIG
from jobs.evaluate import walk_forward
from jobs.score_features import SC1_FEATURES, build_score_table, load_bdl_bundles

ROOT = Path(__file__).resolve().parent.parent
SOURCE_FILES = ("features.py", "score_features.py", "config.py", "evaluate.py", "g1b_check.py")
SEASON_TYPES = ("regular", "playoffs", "playin")
FIRST_SEASON = "2015-16"
BDL_MAX_SQL = "SELECT max(game_date_et) FROM public.bdl_games WHERE status = 'final'"
ESPN_MAX_SQL = "SELECT max(game_date_et) FROM public.games_v2 WHERE status = 'final' AND margin IS NOT NULL"
FS1_SQL = "SELECT model_version, metrics FROM public.model_registry_v2 WHERE model_name = 'margin_model' AND is_active"
INSERT_SQL = ("INSERT INTO public.bdl_gate_checks (sc_config_hash, fs1_model_version, fs1_config_hash, through_date, "
              "bdl_max_final_date, espn_max_final_date, n_paired, mean, lo, hi, threshold, pass, source_hash, detail) "
              "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)")


def load_fs1_table(conn) -> pd.DataFrame:
    from jobs.features import build_feature_table, load_bundles
    return build_feature_table(load_bundles(conn))


def _segment(preds: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    ok = table[table["season_type"].isin(SEASON_TYPES) & (table["season"] >= FIRST_SEASON)]["game_id"]
    return preds[preds["game_id"].isin(set(ok))].reset_index(drop=True)


def _scalar(conn, sql):
    with conn.cursor() as cur:
        cur.execute(sql)
        row = cur.fetchone()
    return row[0] if row else None


def source_hash(keys: List[tuple]) -> str:
    h = hashlib.sha256()
    for f in SOURCE_FILES:
        h.update(hashlib.sha256((ROOT / "jobs" / f).read_bytes()).digest())
    h.update(json.dumps(sorted(map(str, keys))).encode("utf-8"))
    return h.hexdigest()


def compute(conn, now: Optional[dt.datetime] = None) -> dict:
    from jobs.score_ablation import pair_reference
    now = now or dt.datetime.now(dt.timezone.utc)
    sc_table, confirmed = cut_for_state(conn, build_score_table(load_bdl_bundles(conn)))
    fs_table = load_fs1_table(conn)
    if not confirmed:
        fs_table = cut_dev(fs_table)
    alpha = config.SC_RIDGE_ALPHA
    from jobs.features import FEATURE_NAMES
    sc_pred = walk_forward(sc_table, "ridge", cfg=CONFIG, ridge_alpha=alpha, features=list(SC1_FEATURES))
    fs_pred = walk_forward(fs_table, "ridge", cfg=CONFIG, ridge_alpha=CONFIG.RIDGE_ALPHA, features=FEATURE_NAMES)
    if sc_pred.empty or fs_pred.empty:
        raise ValueError("no walk-forward predictions to pair")
    sc_seg, fs_seg = _segment(sc_pred, sc_table), _segment(fs_pred, fs_table)
    ref = pair_reference(sc_seg, sc_table, fs_seg, fs_table)
    key = ["date", "home_abbr", "away_abbr"]
    a = sc_seg.merge(sc_table[["game_id", "home_abbr", "away_abbr"]], on="game_id")
    b = fs_seg.merge(fs_table[["game_id", "home_abbr", "away_abbr"]], on="game_id")
    paired = a.merge(b, on=key)
    through = paired["date"].max()
    bdl_max, espn_max = _scalar(conn, BDL_MAX_SQL), _scalar(conn, ESPN_MAX_SQL)
    window = dt.timedelta(days=config.SC_FRESH_DAYS)
    if espn_max is None or bdl_max is None or espn_max < bdl_max - window:
        raise RuntimeError(f"ESPN data is stale (espn max {espn_max}, bdl max {bdl_max}): not writing a G1b row")
    d = ref["delta_mae_sc1_minus_fs1"]
    thr = config.SC_GATES["g1b_dmae_hi_max"]
    with conn.cursor() as cur:
        cur.execute(FS1_SQL)
        fs1 = cur.fetchone()
    fs1_metrics = (fs1[1] if isinstance(fs1[1], dict) else json.loads(fs1[1] or "{}")) if fs1 else {}
    return {"sc_config_hash": config.SC_CONFIG_HASH, "fs1_model_version": fs1[0] if fs1 else None,
            "fs1_config_hash": fs1_metrics.get("config_hash"), "through_date": through,
            "bdl_max_final_date": bdl_max, "espn_max_final_date": espn_max, "n_paired": int(len(paired)),
            "mean": d["mean"], "lo": d["lo"], "hi": d["hi"], "threshold": thr, "pass": bool(d["hi"] <= thr),
            "source_hash": source_hash([tuple(r) for r in paired[key].itertuples(index=False, name=None)]),
            "detail": {k: ref[k] for k in ("n_sc_in_segment", "n_fs_in_segment", "n_paired", "margin_disagreements",
                                           "unmatched_sc", "unmatched_fs", "delta_mae_sc1_minus_fs1")}}


def write(conn, row: dict) -> None:
    try:
        with conn.cursor() as cur:
            cur.execute(INSERT_SQL, (row["sc_config_hash"], row["fs1_model_version"], row["fs1_config_hash"],
                                     row["through_date"], row["bdl_max_final_date"], row["espn_max_final_date"],
                                     row["n_paired"], row["mean"], row["lo"], row["hi"], row["threshold"],
                                     row["pass"], row["source_hash"], json.dumps(row["detail"], default=str)))
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m jobs.g1b_check")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    conn = connect(readonly=args.dry_run)
    try:
        row = compute(conn)
        print(json.dumps({k: v for k, v in row.items() if k != "detail"}, indent=1, default=str))
        if not args.dry_run:
            write(conn, row)
            print("[g1b] row written")
    finally:
        conn.close()
    return 0 if row["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
