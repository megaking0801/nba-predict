"""Schema for the public (balldontlie) flow.

Kept OUT of jobs/schema.py on purpose: ensure_schema() runs on every daily_nba job, so
anything in its DDL would be created in the shared production DB on the next scheduled
run. These tables are created only when the public flow itself runs (jobs.ingest_bdl).

ensure_bdl_schema() runs on every ingest_bdl.daily call (every day), so everything here is
cheap, additive and idempotent: CREATE ... IF NOT EXISTS only, no DROP, no TRUNCATE (except the
literal BEFORE TRUNCATE guard trigger), and triggers/functions are created only when the
pg_trigger / pg_proc check says they are missing (never re-created). Views use
CREATE OR REPLACE VIEW (the repo convention in jobs/schema.py); new view columns go last.
Columns may only be appended later via ALTER TABLE ... ADD COLUMN IF NOT EXISTS.
Changing the guard function body later needs a manual migration (it is not replaced daily).

Stage C tables (plan docs/superpowers/plans/2026-12-16-stage-c-margin-sc.md):
bdl_model_registry (its own registry; never model_registry_v2), bdl_predictions (append-only,
guarded by triggers), bdl_backtest + bdl_backtest_coverage (rebuilt by jobs.backtest_bdl),
bdl_oneshot (the one-time confirmation claim), bdl_gate_checks (G1b, written weekly by the
research-side jobs.g1b_check), views bdl_v_live_record / bdl_v_live_coverage /
bdl_v_active_model / bdl_v_model_mode. The trigger SQL has NOT been run on a real Postgres yet.
Design: docs/superpowers/specs/2026-12-16-public-site-balldontlie-design.md §3.1, §2.5, §4.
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

_REGISTRY = """
CREATE TABLE IF NOT EXISTS public.bdl_model_registry (
  model_name        TEXT NOT NULL,
  model_version     TEXT NOT NULL,
  config_hash       TEXT NOT NULL,
  feature_set       TEXT NOT NULL,
  feature_names     JSONB,
  ridge_alpha       DOUBLE PRECISION,
  payload_base64    TEXT NOT NULL,
  trained_rows      INTEGER,
  trained_through   DATE,
  trained_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  activated_at      TIMESTAMPTZ,
  is_active         BOOLEAN NOT NULL DEFAULT FALSE,
  eval_through_date DATE,
  metrics           JSONB,
  gates             JSONB,
  PRIMARY KEY (model_name, model_version)
);
"""

_REGISTRY_ACTIVE_IDX = """
CREATE UNIQUE INDEX IF NOT EXISTS uq_bdl_model_active
  ON public.bdl_model_registry (model_name) WHERE is_active;
"""

_PREDICTIONS = """
CREATE TABLE IF NOT EXISTS public.bdl_predictions (
  prediction_id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  bdl_id           INTEGER NOT NULL REFERENCES public.bdl_games(bdl_id),
  model_name       TEXT NOT NULL,
  model_version    TEXT NOT NULL,
  config_hash      TEXT NOT NULL,
  predicted_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  pred_day_et      DATE NOT NULL,
  pred_margin      DOUBLE PRECISION NOT NULL,
  sigma            DOUBLE PRECISION NOT NULL,
  p_home_win       DOUBLE PRECISION NOT NULL,
  eligible         BOOLEAN NOT NULL,
  games_played_min INTEGER,
  features         JSONB NOT NULL,
  features_hash    TEXT NOT NULL,
  is_paper         BOOLEAN NOT NULL,
  settled_at       TIMESTAMPTZ,
  win_result       SMALLINT,
  UNIQUE (bdl_id, model_version, pred_day_et, features_hash)
);
"""

_PREDICTIONS_IDX = """
CREATE INDEX IF NOT EXISTS bdl_predictions_game_time ON public.bdl_predictions (bdl_id, predicted_at);
"""

# Guard: DELETE and TRUNCATE always raise; UPDATE may only set settled_at / win_result, and only while
# settled_at is still NULL. Function and triggers are created only when missing.
_GUARD = """
DO $do$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                  WHERE n.nspname = 'public' AND p.proname = 'bdl_predictions_guard') THEN
    CREATE FUNCTION public.bdl_predictions_guard() RETURNS trigger LANGUAGE plpgsql AS $fn$
    BEGIN
      IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'bdl_predictions is append-only: DELETE is not allowed';
      END IF;
      IF TG_OP = 'TRUNCATE' THEN
        RAISE EXCEPTION 'bdl_predictions is append-only: emptying the table is not allowed';
      END IF;
      IF TG_OP = 'UPDATE' THEN
        IF OLD.settled_at IS NOT NULL THEN
          RAISE EXCEPTION 'bdl_predictions is append-only: settled rows cannot change';
        END IF;
        IF (to_jsonb(NEW) - 'settled_at' - 'win_result') IS DISTINCT FROM (to_jsonb(OLD) - 'settled_at' - 'win_result') THEN
          RAISE EXCEPTION 'bdl_predictions is append-only: only settled_at and win_result may be set';
        END IF;
        RETURN NEW;
      END IF;
      RETURN NULL;
    END;
    $fn$;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'bdl_predictions_no_delete'
                  AND tgrelid = 'public.bdl_predictions'::regclass) THEN
    CREATE TRIGGER bdl_predictions_no_delete BEFORE DELETE ON public.bdl_predictions
      FOR EACH ROW EXECUTE FUNCTION public.bdl_predictions_guard();
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'bdl_predictions_no_update'
                  AND tgrelid = 'public.bdl_predictions'::regclass) THEN
    CREATE TRIGGER bdl_predictions_no_update BEFORE UPDATE ON public.bdl_predictions
      FOR EACH ROW EXECUTE FUNCTION public.bdl_predictions_guard();
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'bdl_predictions_no_truncate'
                  AND tgrelid = 'public.bdl_predictions'::regclass) THEN
    CREATE TRIGGER bdl_predictions_no_truncate BEFORE TRUNCATE ON public.bdl_predictions
      FOR EACH STATEMENT EXECUTE FUNCTION public.bdl_predictions_guard();
  END IF;
END
$do$;
"""

_BACKTEST = """
CREATE TABLE IF NOT EXISTS public.bdl_backtest (
  run_id     TEXT NOT NULL,
  bdl_id     INTEGER NOT NULL,
  segment    TEXT NOT NULL CHECK (segment IN ('dev_period','untouched')),
  model_name TEXT NOT NULL,
  pred_margin DOUBLE PRECISION NOT NULL,
  sigma      DOUBLE PRECISION NOT NULL,
  p_home_win DOUBLE PRECISION NOT NULL,
  margin     INTEGER NOT NULL,
  built_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (run_id, bdl_id, model_name)
);
"""

_BACKTEST_COVERAGE = """
CREATE TABLE IF NOT EXISTS public.bdl_backtest_coverage (
  run_id      TEXT NOT NULL,
  segment     TEXT NOT NULL,
  model_name  TEXT NOT NULL,
  n_final     INTEGER NOT NULL,
  n_eligible  INTEGER NOT NULL,
  n_predicted INTEGER NOT NULL,
  PRIMARY KEY (run_id, segment, model_name)
);
"""

_ONESHOT = """
CREATE TABLE IF NOT EXISTS public.bdl_oneshot (
  name           TEXT PRIMARY KEY,
  criteria_hash  TEXT NOT NULL,
  source_sha256  JSONB,
  rows_hash      TEXT,
  attempts       INTEGER NOT NULL DEFAULT 1,
  attempt_log    JSONB NOT NULL DEFAULT '[]'::jsonb,
  claimed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at    TIMESTAMPTZ,
  result         JSONB
);
"""

_GATE_CHECKS = """
CREATE TABLE IF NOT EXISTS public.bdl_gate_checks (
  check_id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  run_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
  sc_config_hash      TEXT NOT NULL,
  fs1_model_version   TEXT,
  fs1_config_hash     TEXT,
  through_date        DATE NOT NULL,
  bdl_max_final_date  DATE NOT NULL,
  espn_max_final_date DATE NOT NULL,
  n_paired            INTEGER NOT NULL,
  mean                DOUBLE PRECISION NOT NULL,
  lo                  DOUBLE PRECISION NOT NULL,
  hi                  DOUBLE PRECISION NOT NULL,
  threshold           DOUBLE PRECISION NOT NULL,
  pass                BOOLEAN NOT NULL,
  source_hash         TEXT NOT NULL,
  detail              JSONB
);
"""

_VIEW_LIVE_RECORD = """
CREATE OR REPLACE VIEW public.bdl_v_live_record AS
SELECT DISTINCT ON (p.bdl_id)
       p.bdl_id, p.prediction_id, p.model_name, p.model_version, p.predicted_at, p.pred_day_et,
       g.tipoff_utc, g.game_date_et, g.home_abbr, g.away_abbr,
       p.pred_margin, p.sigma, p.p_home_win, p.eligible, p.is_paper,
       g.status AS game_status, g.home_score, g.away_score, g.margin,
       CASE WHEN g.status = 'final' AND NOT g.score_suspect AND g.margin IS NOT NULL
            THEN g.margin > 0 END AS home_won_now,
       CASE WHEN g.status = 'final' AND NOT g.score_suspect AND g.margin IS NOT NULL
            THEN (p.p_home_win > 0.5) = (g.margin > 0) END AS correct_now,
       CASE WHEN g.status = 'final' AND NOT g.score_suspect AND g.margin IS NOT NULL
            THEN g.margin - p.pred_margin END AS margin_error_now,
       g.is_cup_final, g.score_suspect
  FROM public.bdl_predictions p
  JOIN public.bdl_games g ON g.bdl_id = p.bdl_id
 WHERE g.tipoff_utc IS NOT NULL
   AND p.predicted_at < g.tipoff_utc
   AND p.pred_day_et = g.game_date_et
 ORDER BY p.bdl_id, p.predicted_at DESC;
"""

# Display view for the site (decision A): the same shape as bdl_v_live_record plus `counted` (appended last), and
# without the same-ET-day restriction: tomorrow's predictions are shown, but only counted = TRUE rows are ever
# part of a record. bdl_v_live_record above is the strict one (the live track record).
_VIEW_PRE_GAME_PRED = """
CREATE OR REPLACE VIEW public.bdl_v_pre_game_pred AS
SELECT DISTINCT ON (p.bdl_id)
       p.bdl_id, p.prediction_id, p.model_name, p.model_version, p.predicted_at, p.pred_day_et,
       g.tipoff_utc, g.game_date_et, g.home_abbr, g.away_abbr,
       p.pred_margin, p.sigma, p.p_home_win, p.eligible, p.is_paper,
       g.status AS game_status, g.home_score, g.away_score, g.margin,
       CASE WHEN g.status = 'final' AND NOT g.score_suspect AND g.margin IS NOT NULL
            THEN g.margin > 0 END AS home_won_now,
       CASE WHEN g.status = 'final' AND NOT g.score_suspect AND g.margin IS NOT NULL
            THEN (p.p_home_win > 0.5) = (g.margin > 0) END AS correct_now,
       CASE WHEN g.status = 'final' AND NOT g.score_suspect AND g.margin IS NOT NULL
            THEN g.margin - p.pred_margin END AS margin_error_now,
       g.is_cup_final, g.score_suspect,
       (p.pred_day_et = g.game_date_et) AS counted
  FROM public.bdl_predictions p
  JOIN public.bdl_games g ON g.bdl_id = p.bdl_id
 WHERE g.tipoff_utc IS NOT NULL
   AND p.predicted_at < g.tipoff_utc
   AND p.pred_day_et BETWEEN g.game_date_et - 1 AND g.game_date_et
 ORDER BY p.bdl_id, p.predicted_at DESC;
"""

_VIEW_LIVE_COVERAGE = """
CREATE OR REPLACE VIEW public.bdl_v_live_coverage AS
SELECT g.season, g.game_date_et,
       count(*) FILTER (WHERE g.status = 'final') AS n_final,
       count(*) FILTER (WHERE g.status = 'final' AND r.bdl_id IS NOT NULL) AS n_with_counted_prediction,
       count(*) FILTER (WHERE g.status = 'final' AND g.tipoff_utc IS NULL) AS n_tipoff_null,
       count(*) FILTER (WHERE r.bdl_id IS NOT NULL AND NOT r.eligible) AS n_ineligible
  FROM public.bdl_games g
  LEFT JOIN public.bdl_v_live_record r ON r.bdl_id = g.bdl_id
 WHERE g.game_date_et >= (SELECT min(pred_day_et) FROM public.bdl_predictions)
 GROUP BY g.season, g.game_date_et;
"""

# The site reads these two instead of the registry table (no pickled payload leaves the DB).
_VIEW_ACTIVE_MODEL = """
CREATE OR REPLACE VIEW public.bdl_v_active_model AS
SELECT model_name, model_version, config_hash, feature_set, ridge_alpha, trained_rows, trained_through,
       trained_at, activated_at, is_active, eval_through_date, metrics, gates,
       CASE model_name WHEN 'margin_sc' THEN 'sc' WHEN 'margin_elo' THEN 'elo' ELSE 'none' END AS model_mode
  FROM public.bdl_model_registry
 WHERE is_active;
"""

_VIEW_MODEL_MODE = """
CREATE OR REPLACE VIEW public.bdl_v_model_mode AS
SELECT COALESCE(
         (SELECT CASE model_name WHEN 'margin_sc' THEN 'sc' WHEN 'margin_elo' THEN 'elo' END
            FROM public.bdl_model_registry
           WHERE is_active AND model_name IN ('margin_sc', 'margin_elo')
           ORDER BY (model_name = 'margin_sc') DESC LIMIT 1),
         'none') AS model_mode;
"""

# Executed one by one after BDL_DDL, by ensure_bdl_schema (every statement ends with ';').
BDL_SC_STATEMENTS = [_REGISTRY, _REGISTRY_ACTIVE_IDX, _PREDICTIONS, _PREDICTIONS_IDX, _GUARD, _BACKTEST,
                     _BACKTEST_COVERAGE, _ONESHOT, _GATE_CHECKS, _VIEW_LIVE_RECORD, _VIEW_PRE_GAME_PRED, _VIEW_LIVE_COVERAGE,
                     _VIEW_ACTIVE_MODEL, _VIEW_MODEL_MODE]


def ensure_bdl_schema(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(BDL_DDL)
        for stmt in BDL_SC_STATEMENTS:
            cur.execute(stmt)
    conn.commit()
