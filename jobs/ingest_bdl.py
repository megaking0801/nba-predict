"""Public flow ingest: balldontlie games -> public.bdl_games.

    python -m jobs.ingest_bdl daily [--full]      # writes DB
    python -m jobs.ingest_bdl backfill [--path P]  # writes DB; reads the data repo file
    python -m jobs.ingest_bdl verify [--path P]    # no DB: parse the data file and print counts

Parsing rules (design §1.2, §3.1):
- bdl `season` is the START year; the label is '2026-27'.
- ET date comes from `datetime` (actual tipoff); `date` keeps the ORIGINAL date for
  postponed games, so it is used only when `datetime` is null.
- status: 'Final' -> final; an ISO timestamp -> scheduled; anything else -> live.
  bdl sends 0-0 for games not played, so scores are kept only for finals.
- A final tie is impossible in the NBA: score_suspect (bdl stored the regulation score).
- season_type comes from BDL_SEASON_PHASES, never from bdl's postseason flag.
Design: docs/superpowers/specs/2026-12-16-public-site-balldontlie-design.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable, List, Optional
from zoneinfo import ZoneInfo

from jobs.config import (BDL_CUP_FINALS, BDL_CURRENT_SEASON, BDL_KNOWN_NULL_DATETIME,
                         BDL_SEASON_PHASES)
from jobs.teams import require_abbr

ET = ZoneInfo("America/New_York")
ISO_TS = re.compile(r"^\d{4}-\d\d-\d\dT")
DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "balldontlie_games.jsonl.gz"
WINDOW_BACK, WINDOW_AHEAD = 3, 2
CUP_FINAL_WARN_AFTER = (12, 20)          # (month, day) of the season's start year
_CUP_IDS = frozenset(BDL_CUP_FINALS.values())


def season_label(start_year: int) -> str:
    return f"{start_year}-{(start_year + 1) % 100:02d}"


def season_type_for(season: str, d: dt.date, phases: dict = BDL_SEASON_PHASES) -> str:
    if season not in phases:
        raise ValueError(f"season {season} is not in BDL_SEASON_PHASES (jobs/config.py); add it")
    regular_end, playoffs_start = phases[season]
    if d <= regular_end:
        return "regular"
    if playoffs_start is None:
        raise ValueError(f"{season}: game on {d} is after the regular season but the playoff "
                         f"start is unknown; update BDL_SEASON_PHASES (jobs/config.py)")
    return "playin" if d < playoffs_start else "playoffs"


def _teams(g: dict) -> tuple:
    if "home" in g:
        return g["home"], g["away"]
    return g["home_team"]["abbreviation"], g["visitor_team"]["abbreviation"]


def parse_game(g: dict) -> dict:
    """One bdl game (API shape or the data repo's slim shape) -> a bdl_games row.
    The extra key 'null_datetime' is not a column; daily/backfill use it."""
    home, away = (require_abbr(a) for a in _teams(g))
    season = season_label(int(g["season"]))
    if g.get("datetime"):
        tip = dt.datetime.fromisoformat(g["datetime"].replace("Z", "+00:00")).astimezone(dt.timezone.utc)
        date_et = tip.astimezone(ET).date()
    else:
        tip, date_et = None, dt.date.fromisoformat(g["date"][:10])
    raw = g.get("status") or ""
    status = "final" if raw == "Final" else ("scheduled" if ISO_TS.match(raw) else "live")
    hs = as_ = margin = None
    if status == "final":
        hs, as_ = int(g["home_team_score"]), int(g["visitor_team_score"])
        margin = hs - as_
    return {
        "bdl_id": int(g["id"]), "season": season,
        "season_type": season_type_for(season, date_et),
        "game_date_et": date_et, "tipoff_utc": tip,
        "home_abbr": home, "away_abbr": away,
        "status": status, "status_raw": raw,
        "postseason_flag": bool(g.get("postseason")),
        "home_score": hs, "away_score": as_, "margin": margin,
        "score_suspect": status == "final" and margin == 0,
        "is_cup_final": int(g["id"]) in _CUP_IDS,
        "null_datetime": tip is None,
    }


COLUMNS = ("bdl_id", "season", "season_type", "game_date_et", "tipoff_utc", "home_abbr",
           "away_abbr", "status", "status_raw", "postseason_flag", "home_score", "away_score",
           "margin", "score_suspect", "is_cup_final")
UPSERT_SQL = (
    f"INSERT INTO public.bdl_games ({', '.join(COLUMNS)}, fetched_at) "
    f"VALUES ({', '.join(['%s'] * len(COLUMNS))}, now()) "
    "ON CONFLICT (bdl_id) DO UPDATE SET "
    + ", ".join(f"{c} = EXCLUDED.{c}" for c in COLUMNS if c != "bdl_id")
    + ", fetched_at = now()"
)
STALE_SQL = ("SELECT count(*) FROM public.bdl_games "
             "WHERE season = %s AND status <> 'final' AND game_date_et < %s")


def upsert_games(conn, rows: List[dict]) -> int:
    """Write one batch in a single transaction (one commit)."""
    if not rows:
        return 0
    try:
        with conn.cursor() as cur:
            for r in rows:
                cur.execute(UPSERT_SQL, tuple(r[c] for c in COLUMNS))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return len(rows)


def _dedupe(rows: Iterable[dict]) -> List[dict]:
    return list({r["bdl_id"]: r for r in rows}.values())


def _unknown_null_datetime(rows: List[dict]) -> List[int]:
    return sorted(r["bdl_id"] for r in rows
                  if r["status"] == "final" and r["null_datetime"] and r["bdl_id"] not in BDL_KNOWN_NULL_DATETIME)


def _ensure(conn) -> None:
    from jobs.bdl_schema import ensure_bdl_schema
    ensure_bdl_schema(conn)


def daily(client=None, conn=None, now_utc: Optional[dt.datetime] = None, full: bool = False,
          ensure=_ensure) -> dict:
    """Window (ET today -3..+2) every run; the whole current season once when asked
    (--full), on ET Mondays, or when past games are still not final (postponed games keep
    their original `date`, so the window alone never sees them move)."""
    from jobs.bdl_http import default_client
    from jobs.db_utils import db_connect
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc)
    today = now_utc.astimezone(ET).date()
    own_conn = conn is None
    conn = conn or db_connect()
    client = client or default_client()
    try:
        ensure(conn)
        dates = [(today + dt.timedelta(days=i)).isoformat() for i in range(-WINDOW_BACK, WINDOW_AHEAD + 1)]
        rows = [parse_game(g) for g in client.iter_games({"dates[]": dates})]
        season = season_label(BDL_CURRENT_SEASON)
        with conn.cursor() as cur:
            cur.execute(STALE_SQL, (season, today))
            stale = int(cur.fetchone()[0])
        reasons = [n for n, on in (("full", full), ("monday", today.weekday() == 0),
                                   (f"stale={stale}", stale > 0)) if on]
        if reasons:
            rows += [parse_game(g) for g in client.iter_games({"seasons[]": BDL_CURRENT_SEASON})]
        rows = _dedupe(rows)
        n = upsert_games(conn, rows)
        print(f"[bdl] daily {today}: wrote {n} games"
              + (f" (season refetch: {', '.join(reasons)})" if reasons else ""), flush=True)
        _warn_missing_cup_final(today, season)
        bad = _unknown_null_datetime(rows)
        if bad:
            raise RuntimeError(f"final games without a tipoff time (not in BDL_KNOWN_NULL_DATETIME): {bad}")
        return {"written": n, "refetch": reasons}
    finally:
        if own_conn:
            conn.close()


def _warn_missing_cup_final(today: dt.date, season: str) -> None:
    start = int(season[:4])
    if start >= 2023 and season not in BDL_CUP_FINALS and today >= dt.date(start, *CUP_FINAL_WARN_AFTER):
        print(f"[WARN] {season}: NBA Cup final id not in BDL_CUP_FINALS (jobs/config.py)", flush=True)


def read_file(path: Path = DATA_FILE) -> List[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def summarize(rows: List[dict]) -> dict:
    final = [r for r in rows if r["status"] == "final"]
    return {
        "rows": len(rows), "final": len(final),
        "status": dict(Counter(r["status"] for r in rows)),
        "score_suspect": sum(r["score_suspect"] for r in final),
        "cup_finals": sorted(r["bdl_id"] for r in rows if r["is_cup_final"]),
        "null_datetime_final": sorted(r["bdl_id"] for r in final if r["null_datetime"]),
        "by_season_type": {f"{s}/{t}": n for (s, t), n in
                           sorted(Counter((r["season"], r["season_type"]) for r in final).items())},
    }


def backfill(path: Path = DATA_FILE, conn=None) -> dict:
    from jobs.db_utils import db_connect
    rows = _dedupe(parse_game(g) for g in read_file(path))
    own_conn = conn is None
    conn = conn or db_connect()
    try:
        _ensure(conn)
        n = upsert_games(conn, rows)
    finally:
        if own_conn:
            conn.close()
    out = summarize(rows)
    out["written"] = n
    out["unknown_null_datetime"] = _unknown_null_datetime(rows)
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m jobs.ingest_bdl")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("daily")
    d.add_argument("--full", action="store_true", help="also refetch the whole current season")
    for name in ("backfill", "verify"):
        p = sub.add_parser(name)
        p.add_argument("--path", type=Path, default=DATA_FILE)
    args = ap.parse_args(argv)
    if args.cmd == "daily":
        daily(full=args.full)
    elif args.cmd == "backfill":
        print(json.dumps(backfill(args.path), indent=1, default=str))
    else:
        print(json.dumps(summarize([parse_game(g) for g in read_file(args.path)]), indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
