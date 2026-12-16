"""Fakes for the stage C tests: connections that only RECORD SQL (never a DB, never a network).

RecConn answers a query from the first handler whose substring occurs in the normalized SQL,
and logs every execute/commit into a shared event list so tests can assert call order.
"""
from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Union

from jobs.teams import CANONICAL_ABBRS

LOAD_COLS = ["bdl_id", "season", "season_type", "game_date_et", "home_abbr", "away_abbr", "margin",
             "home_score", "away_score", "score_suspect", "is_cup_final"]
UPCOMING_COLS = ["bdl_id", "season", "season_type", "game_date_et", "tipoff_utc", "status",
                 "home_abbr", "away_abbr", "is_cup_final", "status_raw"]


@dataclass
class H:
    substr: str
    rows: Union[Sequence, Callable] = ()
    cols: Optional[Sequence[str]] = None
    rowcount: Optional[int] = None


class RecCursor:
    def __init__(self, conn: "RecConn"):
        self.conn, self.description, self.rowcount, self._rows = conn, None, -1, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        norm = " ".join(str(sql).split())
        self.conn.calls.append((norm, params))
        self.conn.log.append(("sql", self.conn.name, norm))
        for h in self.conn.handlers:
            if h.substr in norm:
                rows = h.rows(params) if callable(h.rows) else h.rows
                self._rows = list(rows)
                self.description = [(c,) for c in h.cols] if h.cols else None
                self.rowcount = h.rowcount if h.rowcount is not None else len(self._rows)
                return
        self._rows, self.description, self.rowcount = [], None, 1

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class RecConn:
    def __init__(self, handlers: Sequence[H] = (), name: str = "conn", log: Optional[list] = None):
        self.handlers, self.name, self.log = list(handlers), name, log if log is not None else []
        self.calls: List[tuple] = []
        self.commits = self.rollbacks = 0
        self.closed = False

    def cursor(self):
        return RecCursor(self)

    def commit(self):
        self.commits += 1
        self.log.append(("commit", self.name))

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True

    def set_session(self, **kw):
        pass

    def sqls(self) -> List[str]:
        return [s for s, _ in self.calls]


def team_list() -> List[str]:
    return sorted(CANONICAL_ABBRS)


def synthetic_rows(seed: int = 7, seasons=None, games_per_day: int = 8) -> List[dict]:
    """Final bdl_games rows (LOAD_SQL shape) with a real team-strength signal, ordered by (date, id)."""
    rng = random.Random(seed)
    teams = team_list()
    strength = {t: rng.gauss(0, 4) for t in teams}
    seasons = seasons or [("2023-24", dt.date(2023, 10, 24), 100), ("2024-25", dt.date(2024, 10, 22), 100),
                          ("2025-26", dt.date(2025, 10, 21), 100), ("2026-27", dt.date(2026, 10, 22), 60)]
    rows, gid = [], 1000
    for season, start, days in seasons:
        for k in range(days):
            day = start + dt.timedelta(days=k)
            order = teams[:]
            rng.shuffle(order)
            for g in range(games_per_day):
                home, away = order[2 * g], order[2 * g + 1]
                m = int(round(3 + strength[home] - strength[away] + rng.gauss(0, 11)))
                m = m if m != 0 else 1
                hs = 100 + max(m, 0)
                rows.append({"bdl_id": gid, "season": season, "season_type": "regular",
                             "game_date_et": day, "home_abbr": home, "away_abbr": away, "margin": m,
                             "home_score": hs, "away_score": hs - m, "score_suspect": False,
                             "is_cup_final": False})
                gid += 1
    return rows


def rows_handler(rows: List[dict], through: Optional[dt.date] = None) -> Callable:
    def f(params):
        sel = [r for r in rows if through is None or r["game_date_et"] <= through]
        if params:
            lim = [p for p in params if isinstance(p, dt.date)]
            if lim:
                sel = [r for r in sel if r["game_date_et"] <= lim[0]]
        return [tuple(r[c] for c in LOAD_COLS) for r in sel]
    return f


def upcoming_row(bdl_id, date, home, away, status="scheduled", tipoff=None, season="2026-27",
                 season_type="regular", cup=False, status_raw=None) -> dict:
    return {"bdl_id": bdl_id, "season": season, "season_type": season_type, "game_date_et": date,
            "tipoff_utc": tipoff, "status": status, "home_abbr": home, "away_abbr": away,
            "is_cup_final": cup, "status_raw": status_raw}


def upcoming_handler(rows: List[dict]) -> Callable:
    return lambda params: [tuple(r[c] for c in UPCOMING_COLS) for r in rows]
