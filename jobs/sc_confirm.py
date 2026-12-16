"""One-shot confirmation of margin_sc on the untouched segment (2025-26 .. 2026-12-15).

    python -m jobs.sc_confirm --print-criteria-hash            # no DB
    python -m jobs.sc_confirm --check                          # read-only: prints the precondition counts, claims nothing
    python -m jobs.sc_confirm --confirm <criteria_hash>        # WRITES bdl_oneshot; IRREVERSIBLE; needs the user's consent
    python -m jobs.sc_confirm --confirm <hash> --resume-after-crash   # only when a previous attempt crashed before a result

Plan: docs/superpowers/plans/2026-12-16-stage-c-margin-sc.md section 2. Order (each step is a guard):
preconditions (max final game_date_et >= SC_CONFIRM_THROUGH; every bdl_games row of the window is final) -> load data -> rows_hash -> CLAIM on its own connection
(INSERT ... ON CONFLICT DO NOTHING, committed) -> only then metrics -> RESULT on another connection -> json file.
Nothing metric-like is printed or computed before the claim is committed. The through date is a literal in
jobs/config.py (SC_CONFIRM_THROUGH); there is no date argument. Failing the criteria changes nothing else:
no feature, alpha or gate edit, no rerun. The guards stop this program only, not a person recomputing by hand;
source_sha256 / rows_hash / attempts are kept for the audit.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Callable, List, Optional

import pandas as pd

from jobs import config
from jobs.bdl_gates import block_bootstrap_ci, confirmation_decision, criteria_hash as _hash, win_metrics
from jobs.config import CONFIG
from jobs.evaluate import walk_forward
from jobs.score_features import build_score_table, load_bdl_bundles
from jobs.model import margin_to_win_prob

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "docs" / "handoff" / "margin-sc-confirmation.json"
ONESHOT_NAME = "margin_sc_confirmation"
SOURCE_FILES = ("features.py", "config.py", "teams.py", "score_features.py", "bdl_gates.py", "sc_confirm.py",
                "evaluate.py", "model.py")
REPS, SEED, CI_LEVEL, BLOCK_DAYS = 2000, 0, 0.99, 14

# season types of the segment: the walk-forward uses every season_type bdl_games holds (no filter anywhere)
SEGMENT_SEASON_TYPES = ["regular", "playin", "playoffs"]
MAX_FINAL_SQL = "SELECT max(game_date_et) FROM public.bdl_games WHERE status = 'final'"
WINDOW_COUNT_SQL = ("SELECT count(*), count(*) FILTER (WHERE status = 'final') FROM public.bdl_games "
                    "WHERE season >= %s AND game_date_et <= %s AND season_type = ANY(%s)")
MAX_ATTEMPTS = 2                      # a resume is refused once it would make this the 3rd attempt
PRECONDITION_SQL = ("SELECT count(*) FROM public.bdl_games "
                    "WHERE season >= %s AND game_date_et <= %s AND status <> 'final'")
CONFIRM_ROWS_SQL = ("SELECT bdl_id, game_date_et, status, margin, score_suspect FROM public.bdl_games "
                    "WHERE season >= %s AND game_date_et <= %s ORDER BY bdl_id")
CLAIM_SQL = ("INSERT INTO public.bdl_oneshot (name, criteria_hash, source_sha256, rows_hash, attempts, attempt_log) "
             "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (name) DO NOTHING")
LOOKUP_SQL = ("SELECT criteria_hash, result, attempts, finished_at, rows_hash, source_sha256 "
              "FROM public.bdl_oneshot WHERE name = %s")
RESUME_SQL = ("UPDATE public.bdl_oneshot SET attempts = attempts + 1, attempt_log = attempt_log || %s::jsonb "
              "WHERE name = %s AND result IS NULL")
RESULT_SQL = "UPDATE public.bdl_oneshot SET result = %s, finished_at = now() WHERE name = %s"


def criteria_spec() -> dict:
    return {"features": list(config.SC_FEATURES), "feature_set": config.SC_FEATURE_SET,
            "alpha": config.SC_RIDGE_ALPHA, "confirm_from": config.SC_CONFIRM_FROM_SEASON,
            "confirm_through": config.SC_CONFIRM_THROUGH.isoformat(), "gates": config.SC_GATES,
            "elo_fallback_g1a": config.ELO_FALLBACK_G1A, "decision_table": list(config.SC_DECISION_TABLE),
            "config_hash": config.CONFIG_HASH}


def criteria_hash() -> str:
    return _hash(criteria_spec())


def source_sha256() -> dict:
    return {f: hashlib.sha256((ROOT / "jobs" / f).read_bytes()).hexdigest() for f in SOURCE_FILES}


def rows_hash(rows: List[dict]) -> str:
    items = sorted([int(r["bdl_id"]), str(r["game_date_et"]), r["status"],
                    None if r["margin"] is None else int(r["margin"]), bool(r["score_suspect"])] for r in rows)
    return hashlib.sha256(json.dumps(items).encode("utf-8")).hexdigest()


def confirm_segment(table: pd.DataFrame) -> pd.DataFrame:
    return table[(table["season"] >= config.SC_CONFIRM_FROM_SEASON)
                 & (table["date"] <= config.SC_CONFIRM_THROUGH)].reset_index(drop=True)


def precondition(conn) -> int:
    with conn.cursor() as cur:
        cur.execute(PRECONDITION_SQL, (config.SC_CONFIRM_FROM_SEASON, config.SC_CONFIRM_THROUGH))
        return int(cur.fetchone()[0])


def precondition_counts(conn) -> dict:
    """Read-only counts behind the fail-closed checks (also what --check prints)."""
    with conn.cursor() as cur:
        cur.execute(MAX_FINAL_SQL)
        row = cur.fetchone()
        max_final = row[0] if row else None
        cur.execute(WINDOW_COUNT_SQL, (config.SC_CONFIRM_FROM_SEASON, config.SC_CONFIRM_THROUGH, SEGMENT_SEASON_TYPES))
        row = cur.fetchone()
    total, final = (int(row[0]), int(row[1])) if row else (0, 0)
    return {"max_final_date": max_final, "window_total": total, "window_final": final,
            "need_through": config.SC_CONFIRM_THROUGH, "nonfinal": precondition(conn)}


def precondition_problems(c: dict) -> List[str]:
    out = []
    mf = c["max_final_date"]
    if mf is None or mf < config.SC_CONFIRM_THROUGH:
        out.append(f"max final game_date_et {mf} < SC_CONFIRM_THROUGH {config.SC_CONFIRM_THROUGH}")
    if c["window_total"] <= 0:
        out.append("no games in the confirmation window")
    if c["window_total"] != c["window_final"] or c["nonfinal"]:
        out.append(f"window games not all final: total {c['window_total']} vs final {c['window_final']} "
                   f"(non-final {c['nonfinal']})")
    return out


def check(connect: Callable, echo=print) -> int:
    """--check: print the precondition counts only. Writes nothing, claims nothing, computes no metric."""
    conn = connect()
    try:
        c = precondition_counts(conn)
    finally:
        conn.close()
    echo(f"[sc_confirm --check] max_final_date={c['max_final_date']} need>={c['need_through']} "
         f"window_total={c['window_total']} window_final={c['window_final']} nonfinal={c['nonfinal']}")
    problems = precondition_problems(c)
    for p in problems:
        echo(f"[sc_confirm --check] NOT READY: {p}")
    if not problems:
        echo("[sc_confirm --check] preconditions hold (nothing claimed)")
    return 3 if problems else 0


def load_confirm_inputs(conn):
    """(score table over all history through SC_CONFIRM_THROUGH, raw segment rows for rows_hash)."""
    table = build_score_table(load_bdl_bundles(conn, through_date=config.SC_CONFIRM_THROUGH))
    with conn.cursor() as cur:
        cur.execute(CONFIRM_ROWS_SQL, (config.SC_CONFIRM_FROM_SEASON, config.SC_CONFIRM_THROUGH))
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    return table, rows


def _ci(d: pd.DataFrame, n: int) -> dict:
    mean, lo, hi = block_bootstrap_ci(d, reps=REPS, seed=SEED, level=CI_LEVEL, block_days=BLOCK_DAYS)
    return {"n": n, "mean": mean, "lo": lo, "hi": hi, "reps": REPS, "seed": SEED, "level": CI_LEVEL,
            "block_days": BLOCK_DAYS}


def compute_metrics(table: pd.DataFrame) -> dict:
    t = table[table["date"] <= config.SC_CONFIRM_THROUGH].reset_index(drop=True)
    assert t["date"].max() <= config.SC_CONFIRM_THROUGH
    alpha = config.SC_RIDGE_ALPHA
    sc = walk_forward(t, "ridge", cfg=CONFIG, ridge_alpha=alpha, features=list(config.SC_FEATURES))
    elo = walk_forward(t, "elo", cfg=CONFIG, ridge_alpha=alpha)
    const = walk_forward(t, "const", cfg=CONFIG, ridge_alpha=alpha)
    seg_ids = set(confirm_segment(t)["game_id"])
    part = {k: v[v["game_id"].isin(seg_ids)].sort_values("game_id").reset_index(drop=True)
            for k, v in (("sc", sc), ("elo", elo), ("const", const))}
    ids = [list(p["game_id"]) for p in part.values()]
    assert ids[0] and ids[0] == ids[1] == ids[2], "the three models must be scored on the same games"
    m = {k: win_metrics(v) for k, v in part.items()}
    verdict = confirmation_decision(m["sc"], m["elo"], m["const"])
    y = (part["sc"]["margin"] > 0).astype(float)
    p_sc = pd.Series([margin_to_win_prob(a, b) for a, b in zip(part["sc"]["mu"], part["sc"]["sigma"])])
    p_elo = pd.Series([margin_to_win_prob(a, b) for a, b in zip(part["elo"]["mu"], part["elo"]["sigma"])])
    d_mae = pd.DataFrame({"date": part["sc"]["date"],
                          "d": (part["sc"]["margin"] - part["sc"]["mu"]).abs()
                          - (part["const"]["margin"] - part["const"]["mu"]).abs()})
    d_brier = pd.DataFrame({"date": part["sc"]["date"], "d": (p_sc - y) ** 2 - (p_elo - y) ** 2})
    n = int(len(part["sc"]))
    return {"decision": verdict["decision"], "decision_detail": verdict, "n": n,
            "sc": m["sc"], "elo": m["elo"], "const": m["const"],
            "bootstrap": {"mae_sc_minus_const": _ci(d_mae, n), "win_brier_sc_minus_elo": _ci(d_brier, n)},
            "segment": {"from_season": config.SC_CONFIRM_FROM_SEASON,
                        "through": config.SC_CONFIRM_THROUGH.isoformat()},
            "params": {"ridge_alpha": alpha, "features": list(config.SC_FEATURES)}}


def _claim(conn, spec_hash: str, src: dict, rh: str, resume: bool, echo) -> Optional[int]:
    """Returns None when this process owns the run, else the exit code. Commits before returning."""
    attempt = [{"at": dt.datetime.now(dt.timezone.utc).isoformat(), "source_sha256": src, "rows_hash": rh,
                "resume": resume}]
    with conn.cursor() as cur:
        cur.execute(CLAIM_SQL, (ONESHOT_NAME, spec_hash, json.dumps(src), rh, 1, json.dumps(attempt)))
        claimed = cur.rowcount == 1
    if claimed:
        conn.commit()
        return None
    with conn.cursor() as cur:
        cur.execute(LOOKUP_SQL, (ONESHOT_NAME,))
        row = cur.fetchone()
    conn.rollback()
    if row is None:
        echo("refused: claim conflict but no row found")
        return 2
    stored_hash, result, attempts, _finished, stored_rows, stored_src = row
    if result is not None:
        echo("refused: a result already exists; the confirmation is never rerun")
        return 2
    if not resume:
        echo(f"refused: an earlier attempt (attempts={attempts}) has no result; "
             "rerun only with --resume-after-crash after checking it really crashed")
        return 2
    if stored_hash != spec_hash:
        echo("refused: criteria_hash differs from the one claimed earlier")
        return 2
    if isinstance(stored_src, str):
        stored_src = json.loads(stored_src)
    if stored_rows != rh or stored_src != src:
        echo("refused: rows_hash / source_sha256 differ from the original claim (data or code changed); "
             "a resume must see exactly what the first attempt saw")
        return 2
    if int(attempts) >= MAX_ATTEMPTS:
        echo(f"refused: attempts={attempts}; at most {MAX_ATTEMPTS} attempts in total")
        return 2
    with conn.cursor() as cur:
        cur.execute(RESUME_SQL, (json.dumps(attempt), ONESHOT_NAME))
    conn.commit()
    return None


def run(connect: Callable, confirm_hash: Optional[str] = None, *, out_path=OUT_PATH, resume: bool = False,
        environ=None, echo=print) -> int:
    environ = os.environ if environ is None else environ
    if "PYTEST_CURRENT_TEST" in environ:
        echo("refused: sc_confirm must never run under pytest")
        return 2
    if Path(out_path).exists():
        echo(f"refused: {out_path} already exists")
        return 2
    spec_hash = criteria_hash()
    if not confirm_hash or confirm_hash != spec_hash:
        echo("refused: --confirm must equal the criteria hash printed by --print-criteria-hash")
        return 2
    data = connect()
    try:
        counts = precondition_counts(data)
        problems = precondition_problems(counts)
        if problems:
            echo("refused (no claim written, no metrics computed): " + "; ".join(problems))
            return 3
        table, seg_rows = load_confirm_inputs(data)
    finally:
        data.close()
    rh, src = rows_hash(seg_rows), source_sha256()
    claim = connect()
    try:
        code = _claim(claim, spec_hash, src, rh, resume, echo)
    finally:
        claim.close()
    if code is not None:
        return code
    try:
        result = compute_metrics(table)
    except Exception as exc:
        echo(f"failed after the claim ({type(exc).__name__}); the claim stays with result NULL")
        traceback.print_exc()
        return 1
    result.update({"criteria_hash": spec_hash, "source_sha256": src, "rows_hash": rh,
                   "run_at": dt.datetime.now(dt.timezone.utc).isoformat()})
    done = connect()
    try:
        with done.cursor() as cur:
            cur.execute(RESULT_SQL, (json.dumps(result, default=str), ONESHOT_NAME))
        done.commit()
    finally:
        done.close()
    Path(out_path).write_text(json.dumps(result, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    echo(f"confirmation done: decision={result['decision']} n={result.get('n')} -> {out_path}")
    return 0


def main(argv: Optional[List[str]] = None, environ=None, connect: Optional[Callable] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m jobs.sc_confirm")
    ap.add_argument("--print-criteria-hash", action="store_true")
    ap.add_argument("--check", action="store_true", help="print the precondition counts only; claims nothing")
    ap.add_argument("--confirm", metavar="CRITERIA_HASH")
    ap.add_argument("--resume-after-crash", action="store_true")
    args = ap.parse_args(argv)
    if args.print_criteria_hash:
        print(criteria_hash())
        return 0
    if connect is None:
        from jobs.bdl_model import connect as bdl_connect
        connect = (lambda: bdl_connect(readonly=True)) if args.check else bdl_connect
    if args.check:
        return check(connect)
    return run(connect, args.confirm, resume=args.resume_after_crash, environ=environ)


if __name__ == "__main__":
    sys.exit(main())
