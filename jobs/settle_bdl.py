"""Public flow: first-time settlement of bdl_predictions (audit columns only).

    python -m jobs.settle_bdl        # WRITES (UPDATE settled_at, win_result); needs the user's consent

Only the two audit columns are ever set, and only while settled_at IS NULL (the table's trigger enforces
the same). The public record is NOT read from these columns: bdl_v_live_record re-derives the result from
bdl_games.margin at read time, so a later score correction changes the live record but never the audit row.
win_result = 1 when the home team won (same meaning as predictions.win_result).
"""
from __future__ import annotations

import sys

from jobs.bdl_model import connect

SETTLE_SQL = """
UPDATE public.bdl_predictions p
   SET settled_at = now(),
       win_result = CASE WHEN g.margin > 0 THEN 1 ELSE 0 END
  FROM public.bdl_games g
 WHERE g.bdl_id = p.bdl_id
   AND p.settled_at IS NULL
   AND g.status = 'final'
   AND NOT g.score_suspect
   AND g.margin IS NOT NULL
"""


def settle(conn) -> int:
    try:
        with conn.cursor() as cur:
            cur.execute(SETTLE_SQL)
            n = cur.rowcount
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    print(f"[bdl] settled {n} predictions", flush=True)
    return n


def main() -> int:
    conn = connect()
    try:
        settle(conn)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
