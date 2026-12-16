"""Score-only features for the public flow (balldontlie data, no box scores).

sc1 = the six fs1 features that only need schedules and final scores, computed by the
SAME FeatureBuilder code (no second implementation). sc2 = sc1 + the pre-registered
point-differential pair {pd10_diff, pd30_diff}; it only exists if the one-shot keep rule
passes (plan: docs/superpowers/plans/2026-12-16-stage-b-sc1-features.md).

Differences from FeatureBuilder, both on purpose:
- begin_season() runs BEFORE emit: bdl has no preseason, so without it the opening game
  of a season would see last season's games-played, dates and un-regressed Elo.
- score_suspect games (margin None) update dates/games played but not Elo or pd, and
  produce no training row.
Emit first, update second, as everywhere else.
"""
from __future__ import annotations

import datetime as dt
from collections import deque
from typing import Dict, List, Optional

import pandas as pd

from jobs.config import CONFIG
from jobs.features import FeatureBuilder, TeamState, shrunk
from jobs.teams import require_abbr

BDL_FEATURE_SET = "sc1"
SC1_FEATURES = ["elo_diff", "rest_diff", "home_b2b", "away_b2b", "three_in_four_diff",
                "games_played_min"]
PD_FEATURES = ["pd10_diff", "pd30_diff"]
SC2_FEATURES = SC1_FEATURES + PD_FEATURES


class ScoreTeamState(TeamState):
    def __init__(self, cfg=CONFIG):
        super().__init__(cfg)
        self.pd: deque = deque(maxlen=cfg.WINDOW_LONG)
        self.prev_final_pd30: Optional[float] = None

    def season_reset(self, k_long: float, prior_w: float) -> None:
        if self.gp > 0:
            old_prior = (self.prev_final_pd30 or 0.0) * prior_w
            self.prev_final_pd30 = shrunk(list(self.pd), k_long, old_prior)
        self.pd.clear()
        super().season_reset(k_long, prior_w)


class ScoreFeatureBuilder(FeatureBuilder):
    def team(self, abbr: str) -> TeamState:
        abbr = require_abbr(abbr)
        if abbr not in self.teams:
            self.teams[abbr] = ScoreTeamState(self.cfg)
        return self.teams[abbr]

    def begin_season(self, season: str) -> None:
        """Season change before the first emit of the season (FeatureBuilder does it in update)."""
        if self.first_season is None:
            self.first_season = season
        if season != self.current_season:
            if self.current_season is not None:
                self.elo.new_season()
                for ts in self.teams.values():
                    ts.season_reset(self.cfg.SHRINK_K_LONG, self.cfg.PREV_SEASON_PRIOR_W)
            self.current_season = season

    def emit(self, home_abbr: str, away_abbr: str, date: dt.date,
             ctx: Optional[dict] = None) -> Dict[str, float]:
        cfg = self.cfg
        feats = super().emit(home_abbr, away_abbr, date, ctx)
        h, a = self.team(home_abbr), self.team(away_abbr)

        def pd10(ts: ScoreTeamState) -> float:
            return shrunk(list(ts.pd)[-cfg.WINDOW_SHORT:], cfg.SHRINK_K_SHORT, 0.0)

        def pd30(ts: ScoreTeamState) -> float:
            return shrunk(list(ts.pd), cfg.SHRINK_K_LONG,
                          (ts.prev_final_pd30 or 0.0) * cfg.PREV_SEASON_PRIOR_W)

        feats["pd10_diff"] = pd10(h) - pd10(a)
        feats["pd30_diff"] = pd30(h) - pd30(a)
        return feats

    def update(self, bundle: dict) -> None:
        self.begin_season(bundle["season"])
        super().update(bundle)
        margin = bundle.get("margin")
        if margin is not None:
            self.team(bundle["home_abbr"]).pd.append(float(margin))
            self.team(bundle["away_abbr"]).pd.append(-float(margin))


LOAD_SQL = """
SELECT bdl_id, season, season_type, game_date_et, home_abbr, away_abbr, margin,
       home_score, away_score, score_suspect, is_cup_final
  FROM public.bdl_games
 WHERE status = 'final' {clause}
 ORDER BY game_date_et, bdl_id
"""


def bundles_from_rows(rows: List[dict]) -> List[dict]:
    """bdl_games rows (already ordered by game_date_et, bdl_id) -> score-only bundles."""
    out = []
    for r in rows:
        suspect = bool(r["score_suspect"])
        out.append({
            "game_id": f"bdl:{r['bdl_id']}", "season": r["season"], "season_type": r["season_type"],
            "date": r["game_date_et"], "home_abbr": r["home_abbr"], "away_abbr": r["away_abbr"],
            "margin": None if suspect else r["margin"],
            "home_score": None if suspect else r["home_score"],
            "away_score": None if suspect else r["away_score"],
            "neutral_site": False, "is_cup_final": bool(r["is_cup_final"]),
            "team_stats": {}, "player_stats": [],
        })
    return out


def load_bdl_bundles(conn, through_date: Optional[dt.date] = None) -> List[dict]:
    clause, params = "", []
    if through_date is not None:
        clause, params = "AND game_date_et <= %s", [through_date]
    with conn.cursor() as cur:
        cur.execute(LOAD_SQL.format(clause=clause), params)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, row)) for row in cur.fetchall()]
    return bundles_from_rows(rows)


def build_score_table(bundles: List[dict], cfg=CONFIG) -> pd.DataFrame:
    """One row per final game with a usable score: meta + label + sc2 features + eligibility."""
    builder = ScoreFeatureBuilder(cfg)
    first_season = bundles[0]["season"] if bundles else None
    rows = []
    for b in bundles:
        builder.begin_season(b["season"])
        if b.get("margin") is not None:
            feats = builder.emit(b["home_abbr"], b["away_abbr"], b["date"])
            warmup = cfg.WARMUP_GP_FIRST_SEASON if b["season"] == first_season else cfg.MIN_GP_OTHER_SEASONS
            rows.append({
                "game_id": b["game_id"], "season": b["season"], "season_type": b["season_type"],
                "date": b["date"], "home_abbr": b["home_abbr"], "away_abbr": b["away_abbr"],
                "is_cup_final": b.get("is_cup_final", False),
                "margin": float(b["margin"]),
                "eligible": (feats["games_played_min"] >= warmup
                             and (not cfg.TRAIN_FROM_SEASON or b["season"] >= cfg.TRAIN_FROM_SEASON)),
                **{k: feats[k] for k in SC2_FEATURES},
            })
        builder.update(b)
    return pd.DataFrame(rows)
