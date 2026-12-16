"""Rebuild the public backtest tables from walk-forward predictions (never from the final model).

    python -m jobs.backtest_bdl --dry-run    # read-only connection, prints coverage
    python -m jobs.backtest_bdl              # WRITES: DELETE + INSERT bdl_backtest / bdl_backtest_coverage in ONE
                                             # transaction; needs the user's consent

Both models are written under the same run_id so the site can show the Elo-only baseline next to margin_sc:
margin_sc (sc1 features, ridge alpha fixed) and margin_elo (elo_diff only). Segments: dev_period = seasons up to
2024-25 (features and alpha were chosen there); untouched = 2025-26 through SC_CONFIRM_THROUGH. Until the
one-shot confirmation has finished this job works on dev data only and refuses to write. Only eligible games are
predicted by walk-forward, so bdl_backtest_coverage records n_final (final games with a usable score; score_suspect games are excluded and only
logged as n_suspect) / n_eligible / n_predicted per segment and
model; the site must show it. This is the only program allowed to DELETE, and only from these two tables.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from typing import List, Optional

import pandas as pd

from jobs import config
from jobs.bdl_model import connect, cut_for_state
from jobs.config import CONFIG, ELO_MODEL_NAME, SC_MODEL_NAME
from jobs.evaluate import walk_forward
from jobs.score_features import build_score_table, load_bdl_bundles

DELETE_COVERAGE_SQL = "DELETE FROM public.bdl_backtest_coverage"
DELETE_BACKTEST_SQL = "DELETE FROM public.bdl_backtest"
INSERT_BACKTEST_SQL = ("INSERT INTO public.bdl_backtest (run_id, bdl_id, segment, model_name, pred_margin, sigma, "
                       "p_home_win, margin) VALUES ")
INSERT_COVERAGE_SQL = ("INSERT INTO public.bdl_backtest_coverage (run_id, segment, model_name, n_final, n_eligible, "
                       "n_predicted) VALUES (%s, %s, %s, %s, %s, %s)")
BATCH = 500


def segment_of(season: str, date: dt.date) -> Optional[str]:
    if season <= config.SC_LAST_DEV_SEASON:
        return "dev_period"
    if season >= config.SC_CONFIRM_FROM_SEASON and date <= config.SC_CONFIRM_THROUGH:
        return "untouched"
    return None


def _segments(df: pd.DataFrame) -> pd.Series:
    return pd.Series([segment_of(s, d) for s, d in zip(df["season"], df["date"])], index=df.index, dtype=object)


def build(table: pd.DataFrame, bundles: List[dict]) -> dict:
    """-> {'rows': [...], 'coverage': [...]} from walk-forward predictions of both public models."""
    from jobs.model import margin_to_win_prob
    alpha = config.SC_RIDGE_ALPHA
    preds = {SC_MODEL_NAME: walk_forward(table, "ridge", cfg=CONFIG, ridge_alpha=alpha,
                                         features=list(config.SC_FEATURES)),
             ELO_MODEL_NAME: walk_forward(table, "elo", cfg=CONFIG, ridge_alpha=alpha)}
    if any(p.empty for p in preds.values()):
        return {"rows": [], "coverage": []}
    final_by_seg: dict = {}
    suspect_by_seg: dict = {}
    for b in bundles:
        seg = segment_of(b["season"], b["date"])
        if not seg:
            continue
        # n_final counts only games with a usable score: score_suspect bundles carry margin None and can never
        # be predicted or scored, so they are reported separately (n_suspect) instead of inflating the denominator
        if b.get("margin") is None:
            suspect_by_seg[seg] = suspect_by_seg.get(seg, 0) + 1
        else:
            final_by_seg[seg] = final_by_seg.get(seg, 0) + 1
    el = table[table["eligible"]]
    elig_by_seg = _segments(el).value_counts().to_dict()
    rows, coverage = [], []
    for name, p in preds.items():
        seg = _segments(p)
        p = p.assign(segment=seg)
        p = p[p["segment"].notna()]
        for r in p.itertuples():
            rows.append((int(str(r.game_id).split(":")[1]), r.segment, name, float(r.mu), float(r.sigma),
                         margin_to_win_prob(r.mu, r.sigma), int(r.margin)))
        for sg in ("dev_period", "untouched"):
            coverage.append((sg, name, int(final_by_seg.get(sg, 0)), int(elig_by_seg.get(sg, 0)),
                             int((p["segment"] == sg).sum())))
    return {"rows": rows, "coverage": coverage, "n_suspect": suspect_by_seg}


def run(conn, *, dry_run: bool = False, now: Optional[dt.datetime] = None, echo=print) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    bundles = load_bdl_bundles(conn)
    table, confirmed = cut_for_state(conn, build_score_table(bundles))
    if not confirmed:
        bundles = [b for b in bundles if b["season"] <= config.SC_LAST_DEV_SEASON]
    built = build(table, bundles)
    if not built["rows"]:
        return {"status": "refused", "reasons": ["no walk-forward predictions"]}
    for c in built["coverage"]:
        echo(f"[backtest] coverage {c}")
    echo(f"[backtest] score_suspect games excluded from n_final: {built.get('n_suspect', {})}")
    if dry_run or not confirmed:
        why = "dry run" if dry_run else "confirmation not finished (dev data only, nothing written)"
        echo(f"[backtest] not writing: {why}")
        return {"status": "dry_run" if dry_run else "refused", "coverage": built["coverage"],
                "reasons": [] if dry_run else [why]}
    run_id = "bt-" + now.strftime("%Y%m%dT%H%M%SZ")
    try:
        with conn.cursor() as cur:
            cur.execute(DELETE_COVERAGE_SQL)
            cur.execute(DELETE_BACKTEST_SQL)
            rows = built["rows"]
            for i in range(0, len(rows), BATCH):
                chunk = rows[i:i + BATCH]
                sql = INSERT_BACKTEST_SQL + ", ".join(["(%s, %s, %s, %s, %s, %s, %s, %s)"] * len(chunk))
                cur.execute(sql, [v for r in chunk for v in (run_id, *r)])
            for c in built["coverage"]:
                cur.execute(INSERT_COVERAGE_SQL, (run_id, *c))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    echo(f"[backtest] wrote run {run_id}: {len(built['rows'])} rows")
    return {"status": "written", "run_id": run_id, "n_rows": len(built["rows"]), "coverage": built["coverage"]}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m jobs.backtest_bdl")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    conn = connect(readonly=args.dry_run)
    try:
        out = run(conn, dry_run=args.dry_run)
    finally:
        conn.close()
    return 0 if out["status"] in ("dry_run", "written") else 1


if __name__ == "__main__":
    sys.exit(main())
