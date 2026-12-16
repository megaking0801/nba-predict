"""Schema for the public (balldontlie) flow.

Kept OUT of jobs/schema.py on purpose: ensure_schema() runs on every daily_nba job, so
anything in its DDL would be created in the shared production DB on the next scheduled
run. These tables are created only when the public flow itself runs (jobs.ingest_bdl).
Re-runnable: only CREATE ... IF NOT EXISTS. Columns may only be appended later via
ALTER TABLE ... ADD COLUMN IF NOT EXISTS.
Design: docs/superpowers/specs/2026-12-16-public-site-balldontlie-design.md §3.1.
"""
from __future__ import annotations

BDL_DDL = """
CREATE TABLE IF NOT EXISTS public.bdl_games (
  bdl_id          INTEGER PRIMARY KEY,
  season          TEXT NOT NULL,
  season_type     TEXT NOT NULL CHECK (season_type IN ('regular','playin','playoffs')),
  game_date_et    DATE NOT NULL,
  tipoff_utc      TIMESTAMPTZ,
  home_abbr       TEXT NOT NULL REFERENCES public.teams(team_abbr),
  away_abbr       TEXT NOT NULL REFERENCES public.teams(team_abbr),
  status          TEXT NOT NULL CHECK (status IN ('scheduled','live','final')),
  status_raw      TEXT,
  postseason_flag BOOLEAN,
  home_score      INTEGER,
  away_score      INTEGER,
  margin          INTEGER,
  score_suspect   BOOLEAN NOT NULL DEFAULT FALSE,
  is_cup_final    BOOLEAN NOT NULL DEFAULT FALSE,
  fetched_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS bdl_games_season_date ON public.bdl_games (season, game_date_et);
"""


def ensure_bdl_schema(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(BDL_DDL)
    conn.commit()
