"""Read-only checks for public.bdl_games (public flow). SELECT only.

    python -m jobs.quality.bdl_checks

BDL1 past games that are still not final (postponed or a missed refetch)
BDL2 final games with a tie score (bdl stored the regulation score)
BDL3 games bdl flags as postseason that fall in our regular-season window
BDL4 hours since the last successful fetch
"""
from __future__ import annotations

import datetime as dt
import sys
from typing import Callable, List, Optional
from zoneinfo import ZoneInfo

import pandas as pd

from jobs.quality.core import Finding

Run = Callable[[str, tuple], pd.DataFrame]
ET = ZoneInfo("America/New_York")
STALE_WARN_HOURS = 26

_BDL1 = """/* qc:BDL1 */
SELECT count(*) FILTER (WHERE status <> 'final') AS n_bad, count(*) AS n_total
  FROM public.bdl_games WHERE game_date_et < %s
"""
_BDL2 = """/* qc:BDL2 */
SELECT count(*) FILTER (WHERE score_suspect) AS n_bad, count(*) AS n_total
  FROM public.bdl_games WHERE status = 'final'
"""
_BDL3 = """/* qc:BDL3 */
SELECT count(*) FILTER (WHERE postseason_flag) AS n_bad, count(*) AS n_total
  FROM public.bdl_games WHERE season_type = 'regular' AND status = 'final'
"""
_BDL4 = """/* qc:BDL4 */
SELECT max(fetched_at) AS last_fetch FROM public.bdl_games
"""


def _counts(df: pd.DataFrame) -> tuple:
    row = df.iloc[0] if len(df) else {"n_bad": 0, "n_total": 0}
    return int(row["n_bad"] or 0), int(row["n_total"] or 0)


def run_checks(run: Run, now: Optional[dt.datetime] = None) -> List[Finding]:
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(ET).date()
    out = []
    for cid, sql, sev, params in (("BDL1", _BDL1, "warn", (today,)), ("BDL2", _BDL2, "info", ()),
                                  ("BDL3", _BDL3, "warn", ())):
        n_bad, n_total = _counts(run(sql, params))
        out.append(Finding(cid, sev, "all", n_bad, n_total))
    last = run(_BDL4, ())
    ts = last.iloc[0]["last_fetch"] if len(last) else None
    if ts is None or pd.isna(ts):
        out.append(Finding("BDL4", "warn", "all", 1, 1, {"hours": None}))
    else:
        hours = round((now - pd.Timestamp(ts).to_pydatetime()).total_seconds() / 3600, 1)
        out.append(Finding("BDL4", "warn", "all", int(hours > STALE_WARN_HOURS), 1, {"hours": hours}))
    return out


def main() -> int:
    from webui.build_site import connect_readonly, make_run
    conn = connect_readonly()
    try:
        findings = run_checks(make_run(conn))
    finally:
        conn.close()
    for f in findings:
        print(f"{f.check_id} {f.severity:5} bad={f.n_bad} total={f.n_total} {f.detail or ''}")
    return 1 if any(f.n_bad and f.severity == "warn" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
