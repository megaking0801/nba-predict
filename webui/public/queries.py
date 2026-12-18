"""The only module with SQL. Every statement is one complete string literal (no f-string, no
concatenation, no .format); values go through %s binds. Reads only public.bdl_* objects
(whitelist enforced by tests/test_public_isolation.py). Column names live here and nowhere else.
"""
from __future__ import annotations

import datetime as dt
from typing import List, Optional

from jobs.teams import require_abbr

from webui.public.model import BtRow, Coverage, Game, LiveGame, Pred, Registry, Run

MODEL_MODES = {"margin_sc": "sc", "margin_elo": "elo"}


def _f(x) -> Optional[float]:
    return None if x is None else float(x)


def _i(x) -> Optional[int]:
    return None if x is None else int(x)


def _game(r: dict) -> Game:
    return Game(
        bdl_id=int(r["bdl_id"]), season=str(r["season"]), season_type=str(r["season_type"]),
        game_date_et=r["game_date_et"], tipoff_utc=r.get("tipoff_utc"),
        home=require_abbr(r["home_abbr"]), away=require_abbr(r["away_abbr"]),
        status=str(r["status"]), status_raw=r.get("status_raw"),
        home_score=_i(r.get("home_score")), away_score=_i(r.get("away_score")),
        margin=_i(r.get("margin")), score_suspect=bool(r.get("score_suspect")),
        is_cup_final=bool(r.get("is_cup_final")))


def _live(r: dict) -> LiveGame:
    g = _game({**r, "status": r["game_status"]})
    p = Pred(model_name=str(r["model_name"]), model_version=str(r["model_version"]),
             predicted_at=r.get("predicted_at"), pred_margin=float(r["pred_margin"]),
             sigma=_f(r.get("sigma")), p_home_win=float(r["p_home_win"]),
             eligible=bool(r["eligible"]), is_paper=bool(r["is_paper"]))
    return LiveGame(g, p, r.get("home_won_now"), r.get("correct_now"), bool(r.get("counted", True)))


def registry_active(run: Run) -> Optional[Registry]:
    """The model the site presents = the model predict serves: jobs.bdl_model.SERVING_SQL picks the active
    margin_sc, else the active margin_elo (ORDER BY margin_sc first). The design keeps at most one active row
    (save_model deactivates all before it activates); this ordering only makes a stray second row harmless."""
    rows = run("""-- q:registry_active
SELECT a.model_name, a.model_version, a.feature_set, a.ridge_alpha, a.trained_at, a.activated_at,
       a.eval_through_date
  FROM public.bdl_v_active_model a
 WHERE a.model_name IN (%s, %s)
 ORDER BY (a.model_name = %s) DESC, a.activated_at DESC NULLS LAST
 LIMIT 1""", ("margin_sc", "margin_elo", "margin_sc"))
    if not rows:
        return None
    r = rows[0]
    return Registry(str(r["model_name"]), str(r["model_version"]), r.get("feature_set"),
                    _f(r.get("ridge_alpha")), r.get("trained_at"), r.get("activated_at"),
                    r.get("eval_through_date"))


def model_mode(reg: Optional[Registry]) -> str:
    """'sc' | 'elo' | 'none' from the active registry row; unknown model names are 'none'."""
    if reg is None:
        return "none"
    return MODEL_MODES.get(reg.model_name, "none")


def games_window(run: Run, et_from: dt.date, et_to: dt.date) -> List[Game]:
    rows = run("""-- q:games_window
SELECT g.bdl_id, g.season, g.season_type, g.game_date_et, g.tipoff_utc, g.home_abbr, g.away_abbr,
       g.status, g.status_raw, g.home_score, g.away_score, g.margin, g.score_suspect, g.is_cup_final
  FROM public.bdl_games g
 WHERE g.game_date_et BETWEEN %s AND %s
 ORDER BY g.game_date_et, g.tipoff_utc NULLS LAST, g.bdl_id""", (et_from, et_to))
    return [_game(r) for r in rows]


def season_schedule(run: Run, season: str) -> List[Game]:
    rows = run("""-- q:season_schedule
SELECT g.bdl_id, g.season, g.season_type, g.game_date_et, g.tipoff_utc, g.home_abbr, g.away_abbr,
       g.status, g.status_raw, g.home_score, g.away_score, g.margin, g.score_suspect, g.is_cup_final
  FROM public.bdl_games g
 WHERE g.season = %s
 ORDER BY g.game_date_et, g.tipoff_utc NULLS LAST, g.bdl_id""", (season,))
    return [_game(r) for r in rows]


def all_final(run: Run) -> List[Game]:
    rows = run("""-- q:all_final
SELECT g.bdl_id, g.season, g.season_type, g.game_date_et, g.tipoff_utc, g.home_abbr, g.away_abbr,
       g.status, g.status_raw, g.home_score, g.away_score, g.margin, g.score_suspect, g.is_cup_final
  FROM public.bdl_games g
 WHERE g.status = 'final'
 ORDER BY g.game_date_et, g.bdl_id""", ())
    return [_game(r) for r in rows]


def live_window(run: Run, model_name: str, et_from: dt.date, et_to: dt.date) -> List[LiveGame]:
    rows = run("""-- q:live_window
SELECT v.bdl_id, v.model_name, v.model_version, v.predicted_at, v.tipoff_utc, v.game_date_et,
       v.home_abbr, v.away_abbr, v.pred_margin, v.sigma, v.p_home_win, v.eligible, v.is_paper,
       v.game_status, v.home_score, v.away_score, v.margin, v.home_won_now, v.correct_now,
       g.season, g.season_type, g.status_raw, g.score_suspect, g.is_cup_final, v.counted
  FROM public.bdl_v_pre_game_pred v
  JOIN public.bdl_games g ON g.bdl_id = v.bdl_id
 WHERE v.model_name = %s AND v.game_date_et BETWEEN %s AND %s
 ORDER BY v.game_date_et, v.bdl_id""", (model_name, et_from, et_to))
    return [_live(r) for r in rows]


def live_season(run: Run, season: str) -> List[LiveGame]:
    """Every game of the season that has a pre-game prediction (any model; `counted` marks the same-ET-day ones)."""
    rows = run("""-- q:live_season
SELECT v.bdl_id, v.model_name, v.model_version, v.predicted_at, v.tipoff_utc, v.game_date_et,
       v.home_abbr, v.away_abbr, v.pred_margin, v.sigma, v.p_home_win, v.eligible, v.is_paper,
       v.game_status, v.home_score, v.away_score, v.margin, v.home_won_now, v.correct_now,
       g.season, g.season_type, g.status_raw, g.score_suspect, g.is_cup_final, v.counted
  FROM public.bdl_v_pre_game_pred v
  JOIN public.bdl_games g ON g.bdl_id = v.bdl_id
 WHERE g.season = %s
 ORDER BY v.game_date_et, v.bdl_id""", (season,))
    return [_live(r) for r in rows]


def backtest_run(run: Run, model_name: str):
    """run_id of the newest backtest build that contains this model (None if there is none)."""
    rows = run("""-- q:backtest_run
SELECT b.run_id, max(b.built_at) AS built_at
  FROM public.bdl_backtest b
 WHERE b.model_name = %s
 GROUP BY b.run_id
 ORDER BY max(b.built_at) DESC
 LIMIT 1""", (model_name,))
    return rows[0]["run_id"] if rows else None


def backtest_rows(run: Run, run_id) -> List[BtRow]:
    """All models of that run (the Elo baseline shares the run_id). Suspect scores and cup finals are dropped."""
    rows = run("""-- q:backtest_rows
SELECT b.bdl_id, b.segment, b.model_name, b.pred_margin, b.p_home_win, b.margin,
       g.game_date_et, g.score_suspect, g.is_cup_final
  FROM public.bdl_backtest b
  JOIN public.bdl_games g ON g.bdl_id = b.bdl_id
 WHERE b.run_id = %s
 ORDER BY g.game_date_et, b.bdl_id""", (run_id,))
    return [BtRow(int(r["bdl_id"]), str(r["segment"]), str(r["model_name"]), float(r["pred_margin"]),
                  float(r["p_home_win"]), int(r["margin"]), r["game_date_et"])
            for r in rows
            if not r.get("score_suspect") and not r.get("is_cup_final") and r.get("margin") is not None]


def backtest_coverage(run: Run, run_id) -> List[Coverage]:
    rows = run("""-- q:backtest_coverage
SELECT c.segment, c.model_name, c.n_final, c.n_eligible, c.n_predicted
  FROM public.bdl_backtest_coverage c
 WHERE c.run_id = %s""", (run_id,))
    return [Coverage(str(r["segment"]), str(r["model_name"]), int(r["n_final"]), int(r["n_eligible"]),
                     int(r["n_predicted"])) for r in rows]


def first_live_at(run: Run, model_name: str) -> Optional[dt.datetime]:
    rows = run("""-- q:first_live
SELECT min(v.predicted_at) AS first_at
  FROM public.bdl_v_live_record v
 WHERE v.model_name = %s""", (model_name,))
    return rows[0]["first_at"] if rows else None


def data_updated_at(run: Run) -> Optional[dt.datetime]:
    rows = run("""-- q:data_updated
SELECT max(g.fetched_at) AS updated_at
  FROM public.bdl_games g""", ())
    return rows[0]["updated_at"] if rows else None
