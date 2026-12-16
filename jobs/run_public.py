"""Public flow entry: ingest (balldontlie -> bdl_games) -> settle -> predict. WRITES; needs the user's consent.

    python -m jobs.run_public

Each step has its own try; a failure makes the exit code non-zero (1; 4 when predict skipped too many targets) but never skips an independent step.
predict runs only when ingest succeeded AND max(fetched_at) is less than 6 hours old (otherwise the
features would be built from stale state). No training, confirmation, backtest or G1b step lives here.
"""
from __future__ import annotations

import datetime as dt
import sys
import traceback
from typing import Callable, Optional

from jobs.bdl_model import connect

FRESH_HOURS = 6
EXIT_DEGRADED = 4                  # predict ran but too many targets were skipped (stale state)
DEGRADED_TEAMS = 2                 # skipped targets touching this many distinct blocked teams ...
DEGRADED_SHARE = 0.20              # ... or more than this share of all targets
LATEST_FETCH_SQL = "SELECT max(fetched_at) FROM public.bdl_games"


def latest_fetch(conn) -> Optional[dt.datetime]:
    with conn.cursor() as cur:
        cur.execute(LATEST_FETCH_SQL)
        row = cur.fetchone()
    return row[0] if row else None


def degraded_reason(result) -> Optional[str]:
    """Why a predict result (predict_bdl.predict's dict) counts as degraded, else None."""
    if not isinstance(result, dict) or not result.get("n_skipped"):
        return None
    n_skipped, n_targets = int(result["n_skipped"]), int(result.get("n_targets") or 0)
    teams = result.get("skipped_teams") or []
    if len(teams) >= DEGRADED_TEAMS:
        return f"{n_skipped} of {n_targets} targets skipped, blocked teams: {', '.join(teams)}"
    if n_targets and n_skipped / n_targets > DEGRADED_SHARE:
        return f"{n_skipped} of {n_targets} targets skipped (> {DEGRADED_SHARE:.0%})"
    return None


def run(ingest: Callable, settle: Callable, predict: Callable, latest_fetch: Callable,
        now: Optional[dt.datetime] = None) -> int:
    now = now or dt.datetime.now(dt.timezone.utc)
    failed = False
    degraded = False
    ingest_ok = True
    try:
        ingest()
    except Exception:
        failed, ingest_ok = True, False
        print("[run_public] ingest FAILED:", flush=True)
        traceback.print_exc()
    try:
        settle()
    except Exception:
        failed = True
        print("[run_public] settle FAILED:", flush=True)
        traceback.print_exc()
    try:
        fetched = latest_fetch() if ingest_ok else None
        if not ingest_ok:
            print("[run_public] predict skipped: ingest failed", flush=True)
            failed = True
        elif fetched is None or fetched < now - dt.timedelta(hours=FRESH_HOURS):
            print(f"[run_public] predict skipped: bdl_games last fetched {fetched} (older than {FRESH_HOURS}h)",
                  flush=True)
            failed = True
        else:
            why = degraded_reason(predict())
            if why:
                degraded = True
                print(f"[run_public] predict DEGRADED (exit {EXIT_DEGRADED}): {why}", flush=True)
    except Exception:
        failed = True
        print("[run_public] predict FAILED:", flush=True)
        traceback.print_exc()
    return 1 if failed else (EXIT_DEGRADED if degraded else 0)


def main() -> int:
    from jobs import ingest_bdl, predict_bdl, settle_bdl

    def with_conn(fn):
        def inner():
            conn = connect()
            try:
                return fn(conn)
            finally:
                conn.close()
        return inner

    return run(ingest=lambda: ingest_bdl.daily(), settle=with_conn(settle_bdl.settle),
               predict=with_conn(predict_bdl.predict), latest_fetch=with_conn(latest_fetch))


if __name__ == "__main__":
    sys.exit(main())
