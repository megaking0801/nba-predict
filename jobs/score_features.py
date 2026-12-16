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


# ----- serving: features for games that have not been played yet (stage C) -----
# One merged, time-ordered sequence of finals and not-yet-final games, replayed through the SAME builder:
# each game is emitted (if it is a prediction target) BEFORE it is updated, so a placeholder never sees its
# own result, and `dates.append` always happens in time order (FeatureBuilder._rest_days uses dates[-1]).
# A placeholder updates dates / games played but not Elo (its result is genuinely unknown).
# Postponed / cancelled / suspended games (detected from status_raw: ingest_bdl maps every non-Final, non-ISO status
# to 'live') are neither placeholders, targets nor blockers: the training table only ever sees a game when it is
# played, so the serving replay must not count it either. A game that should have started more than
# PLACEHOLDER_GRACE ago and is still not final is stale state: it blocks its teams, but only for
# STALE_BLOCK_DAYS ET days; an older one is ignored (and reported through `ignored`).
STALE_LOOKBACK_DAYS = 200
STALE_BLOCK_DAYS = 7
PLACEHOLDER_GRACE = dt.timedelta(hours=4)
OFF_MARKERS = ("postpon", "cancel", "suspend")
UPCOMING_SQL = """
SELECT bdl_id, season, season_type, game_date_et, tipoff_utc, status, home_abbr, away_abbr, is_cup_final,
       status_raw
  FROM public.bdl_games
 WHERE status <> 'final' AND game_date_et >= %s AND game_date_et <= %s
 ORDER BY game_date_et, bdl_id
"""


def load_final_rows(conn) -> List[dict]:
    """All final bdl_games rows in LOAD_SQL shape, ordered by (game_date_et, bdl_id)."""
    with conn.cursor() as cur:
        cur.execute(LOAD_SQL.format(clause=""), [])
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]


def load_upcoming_rows(conn, today_et: dt.date) -> List[dict]:
    """Non-final games from `today - STALE_LOOKBACK_DAYS` to `today + 1` (ET). Past-dated ones are stale state."""
    params = [today_et - dt.timedelta(days=STALE_LOOKBACK_DAYS), today_et + dt.timedelta(days=1)]
    with conn.cursor() as cur:
        cur.execute(UPCOMING_SQL, params)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]


def _placeholder_bundle(r: dict) -> dict:
    return {"game_id": f"bdl:{r['bdl_id']}", "season": r["season"], "season_type": r["season_type"],
            "date": r["game_date_et"], "home_abbr": r["home_abbr"], "away_abbr": r["away_abbr"],
            "margin": None, "home_score": None, "away_score": None, "neutral_site": False,
            "is_cup_final": bool(r.get("is_cup_final")), "team_stats": {}, "player_stats": []}


def is_target(r: dict, now_utc: dt.datetime) -> bool:
    """Scheduled and not yet started (tipoff unknown counts as not started)."""
    return r["status"] == "scheduled" and (r.get("tipoff_utc") is None or r["tipoff_utc"] > now_utc)


def is_off(r: dict) -> bool:
    """Postponed / cancelled / suspended according to bdl's raw status text (case-insensitive)."""
    raw = (r.get("status_raw") or "").lower()
    return any(m in raw for m in OFF_MARKERS)


def _long_started(r: dict, now_utc: dt.datetime) -> bool:
    tip = r.get("tipoff_utc")
    return tip is not None and tip <= now_utc - PLACEHOLDER_GRACE


def replay_and_emit_upcoming(final_rows: List[dict], upcoming_rows: List[dict], now_utc: dt.datetime,
                             today_et: dt.date, cfg=CONFIG, ignored: Optional[List[dict]] = None):
    """-> (predictions inputs, skipped). Non-final games that are NOT postponed/cancelled/suspended and are past
    their date (or started more than PLACEHOLDER_GRACE ago) are NOT fed in; both teams of such a game within the
    last STALE_BLOCK_DAYS days are blocked for the rest of that season (their state is incomplete) and their
    targets are skipped. Older ones are appended to `ignored` (when given) and block nothing. Placeholders are
    only scheduled/live games dated today or later that have not been due for more than PLACEHOLDER_GRACE."""
    live_rows = [r for r in upcoming_rows if r["status"] != "final" and not is_off(r)]
    stale = [r for r in live_rows if r["game_date_et"] < today_et or _long_started(r, now_utc)]
    blocked = {}
    for r in stale:
        if (today_et - r["game_date_et"]).days > STALE_BLOCK_DAYS:
            if ignored is not None:
                ignored.append({"bdl_id": r["bdl_id"], "game_date_et": r["game_date_et"],
                                "reason": f"stale game older than {STALE_BLOCK_DAYS} days ignored"})
            continue
        for team in (r["home_abbr"], r["away_abbr"]):
            blocked.setdefault((r["season"], team), r["bdl_id"])
    stale_ids = {r["bdl_id"] for r in stale}
    items = [((r["game_date_et"], r["bdl_id"]), False, r) for r in final_rows]
    items += [((r["game_date_et"], r["bdl_id"]), True, r) for r in live_rows
              if r["game_date_et"] >= today_et and r["bdl_id"] not in stale_ids
              and r["status"] in ("scheduled", "live")]
    items.sort(key=lambda i: i[0])
    builder = ScoreFeatureBuilder(cfg)
    preds, skipped = [], []
    for _, is_placeholder, r in items:
        builder.begin_season(r["season"])
        if is_placeholder and is_target(r, now_utc):
            hit = [(t, blocked[(r["season"], t)]) for t in (r["home_abbr"], r["away_abbr"])
                   if (r["season"], t) in blocked]
            if hit:
                team, sid = hit[0]
                skipped.append({"bdl_id": r["bdl_id"], "blocked_teams": sorted({t for t, _ in hit}),
                                "reason": f"stale state: bdl {sid} ({team}) is past its date and not final"})
            else:
                feats = builder.emit(r["home_abbr"], r["away_abbr"], r["game_date_et"])
                gp_min = int(feats["games_played_min"])
                preds.append({"bdl_id": r["bdl_id"], "season": r["season"], "game_date_et": r["game_date_et"],
                              "tipoff_utc": r.get("tipoff_utc"), "home_abbr": r["home_abbr"],
                              "away_abbr": r["away_abbr"],
                              "features": {k: float(feats[k]) for k in SC1_FEATURES},
                              "games_played_min": gp_min,
                              "eligible": gp_min >= cfg.MIN_GP_OTHER_SEASONS})
        builder.update(_placeholder_bundle(r) if is_placeholder else bundles_from_rows([r])[0])
    return preds, skipped
