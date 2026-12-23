"""Single source of truth for every tunable parameter in the rebuilt system.

Every model version and pick row records CONFIG_HASH so results are always
traceable to the exact parameter set that produced them.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Config:
    # --- features ---
    WINDOW_SHORT: int = 10            # form / four-factors window
    WINDOW_LONG: int = 30             # season-scale quality
    WINDOW_TALENT_GAMES: int = 5      # realized-talent lookback
    SHRINK_K_SHORT: int = 5           # prior weight vs 10-game window
    SHRINK_K_LONG: int = 10
    SHRINK_K_DEF: int = 5             # defence side of the four-factor split (5 = same as offence)
    PREV_SEASON_PRIOR_W: float = 0.6  # regression-to-mean on prev-season net rating
    PLAYER_EWMA_LAMBDA: float = 0.15  # ~13-game effective memory
    PLAYER_MIN_MINUTES: float = 8.0   # below this, per-minute rates are noise
    PLAYER_SHRINK_GAMES: int = 3      # v_used shrink denominator
    PLAYER_PRIOR_VALUE: float = 0.35  # conservative GameScore/min prior for unknowns
    ROTATION_TOP_N: int = 8           # full-strength talent definition
    REST_CLIP_DAYS: int = 3           # 4+ days rest treated the same
    ELO_K: float = 20.0
    ELO_HCA: float = 65.0             # Elo points of home advantage
    ELO_CARRYOVER: float = 0.75       # preseason regression; rest to mean 1505
    ELO_MEAN: float = 1505.0
    ENABLE_ALTITUDE_FLAG: bool = False   # unused: altitude_edge is always emitted and chosen by feature list
    VENUE_FORGET_DAYS: int = 60          # a gap this long since a team's last game: its last arena no longer counts
    ELO_NEUTRAL_HCA0: bool = False       # True: neutral-site/bubble games update Elo without home advantage

    # --- training-row eligibility ---
    WARMUP_GP_FIRST_SEASON: int = 15  # no priors exist in season 1 of backfill
    MIN_GP_OTHER_SEASONS: int = 5
    MIN_TRAIN_ROWS: int = 800         # below this, training refuses to ship
    # Data scope (P4.0). Defaults keep the pre-P4 behaviour; flip only after a walk-forward
    # comparison (python -m jobs.feature_ablation --experiment data_scope).
    EXCLUDE_PRESEASON: bool = False   # True: preseason games neither update state nor become rows
    TRAIN_FROM_SEASON: str = ""       # e.g. "2018-19": earlier seasons still build state but are not eligible

    # --- model ---
    RIDGE_ALPHA: float = 10.0         # default; walk-forward picks from RIDGE_ALPHA_GRID
    RIDGE_ALPHA_GRID: tuple = (1.0, 3.0, 10.0, 30.0, 100.0)
    HGB_LEARNING_RATE: float = 0.05
    HGB_MAX_DEPTH: int = 3
    HGB_MAX_LEAF_NODES: int = 15
    HGB_MIN_SAMPLES_LEAF: int = 40
    HGB_L2: float = 1.0
    HGB_MAX_ITER: int = 300           # walk-forward picks from HGB_ITER_GRID; no early stopping
    HGB_ITER_GRID: tuple = (150, 300, 450)
    MODEL_CANDIDATES: tuple = ("ridge", "hgb", "blend")
    SAMPLE_WEIGHT_SCHEME: str = "uniform"   # alt: "season_decay" {1.0, 0.85, 0.7}
    SEASON_DECAY_WEIGHTS: tuple = (1.0, 0.85, 0.7)
    RANDOM_STATE: int = 42

    # --- probability head (Stage 2) ---
    RESIDUAL_DIST: str = "normal"     # alt: "t8"
    SIGMA_ESTIMATOR: str = "std"      # alt: "mad"
    HETERO_SIGMA: bool = False        # v1.1 flag; needs walk-forward Brier win >= 0.0005

    # --- forward calibration (Stage 3) ---
    CAL_MIN_N_PLATT: int = 150
    CAL_MIN_N_ISOTONIC: int = 600
    USE_LEGACY_CALIBRATION: bool = False    # enable only after legacy-line sanity audit
    LEGACY_CALIBRATION_WEIGHT: float = 0.5
    CAL_SLOPE_ALARM: tuple = (0.5, 1.5)
    CAL_INTERCEPT_ALARM: float = 0.3

    # --- walk-forward validation ---
    WF_MIN_TRAIN_ROWS: int = 800
    WF_STEP_DAYS: int = 14
    GATE_MAE_ABS: float = 10.5
    GATE_TOTAL_MAE_ABS: float = 16.0   # totals model: NBA total stdev ~18–20, looser than margin
    GATE_MAE_VS_BASELINE: float = 0.25
    GATE_BRIER_MAX: float = 0.2500
    GATE_CAL_SLOPE: tuple = (0.7, 1.3)
    GATE_BIAS_ABS: float = 0.5
    PROMOTION_BRIER_TOL: float = 0.002

    # --- picks ---
    MIN_EDGE: float = 0.04
    MIN_EDGE_ALARM_MODE: float = 0.06
    MAX_PICKS_PER_DAY: int = 4
    LINE_MAX_AGE_HOURS: float = 12.0
    DISAGREEMENT_GUARD_PTS: float = 12.0
    INJURY_VETO_TALENT_RANK: int = 3
    KELLY_FRACTION: float = 0.0       # flat stake
    PAPER_MODE_WEEKS: int = 4

    # --- retraining ---
    RETRAIN_EVERY_DAYS: int = 7
    RETRAIN_MIN_NEW_GAMES: int = 50

    # --- bookmakers (preference order for line selection) ---
    BOOK_PREFERENCE: tuple = (
        "pinnacle", "draftkings", "fanduel", "betmgm", "caesars", "pointsbetus",
    )

    # --- feature set version tag (bump when the feature list changes) ---
    FEATURE_SET: str = "fs1"
    FEATURE_SET_TOTAL: str = "ts1"   # totals model feature set


CONFIG = Config()


def config_hash(cfg: Config = CONFIG) -> str:
    payload = json.dumps(asdict(cfg), sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


CONFIG_HASH = config_hash()


# --- public flow (balldontlie) constants -------------------------------------------------
# Module-level on purpose: they are NOT part of Config, so CONFIG_HASH does not change.
# Design: docs/superpowers/specs/2026-12-16-public-site-balldontlie-design.md §3.
import datetime as _dt  # noqa: E402

BDL_CURRENT_SEASON = 2026   # balldontlie season = START year (2026 -> '2026-27')

# season -> (last regular-season ET date, first playoff ET date). Dates in between are play-in.
# Public schedule facts; checked against balldontlie's postseason flags and per-season game
# counts in tests/test_ingest_bdl.py. playoffs_start None = not announced yet: games after
# regular_end then raise, so the table gets updated before the play-in starts.
BDL_SEASON_PHASES = {
    "2015-16": (_dt.date(2016, 4, 13), _dt.date(2016, 4, 16)),
    "2016-17": (_dt.date(2017, 4, 12), _dt.date(2017, 4, 15)),
    "2017-18": (_dt.date(2018, 4, 11), _dt.date(2018, 4, 14)),
    "2018-19": (_dt.date(2019, 4, 10), _dt.date(2019, 4, 13)),
    "2019-20": (_dt.date(2020, 8, 14), _dt.date(2020, 8, 17)),   # bubble: one play-in game 08-15
    "2020-21": (_dt.date(2021, 5, 16), _dt.date(2021, 5, 22)),
    "2021-22": (_dt.date(2022, 4, 10), _dt.date(2022, 4, 16)),
    "2022-23": (_dt.date(2023, 4, 9), _dt.date(2023, 4, 15)),
    "2023-24": (_dt.date(2024, 4, 14), _dt.date(2024, 4, 20)),
    "2024-25": (_dt.date(2025, 4, 13), _dt.date(2025, 4, 19)),
    "2025-26": (_dt.date(2026, 4, 12), _dt.date(2026, 4, 18)),
    "2026-27": (_dt.date(2027, 4, 11), _dt.date(2027, 4, 17)),   # nba.com/news/key-dates, read 2026-12-23
}

# NBA Cup final (balldontlie game id): tagged regular season, not counted in the standings.
BDL_CUP_FINALS = {
    "2023-24": 8258317,    # 2023-12-09 LAL-IND
    "2024-25": 17195500,   # 2024-12-17 OKC-MIL
    "2025-26": 20377171,   # 2025-12-16 NYK-SAS
    "2026-27": 25248214,   # 2026-12-11 BOS-SAS (94-84)
}

# Final games without a tipoff time in balldontlie; their ET date comes from `date`.
BDL_KNOWN_NULL_DATETIME = frozenset({
    117714, 117717,                                    # 2020-08-25
    857680, 857681, 857682, 857683, 857684, 857685,    # 2022-12-02
    857686, 857687, 857688, 857689, 857690,
})


# --- public flow: margin_sc / margin_elo (stage C) ---------------------------------------
# Module-level on purpose (NOT in Config): CONFIG_HASH must stay 00c53d1984b2.
# Plan: docs/superpowers/plans/2026-12-16-stage-c-margin-sc.md. These gate values were approved by the user
# AFTER seeing the stage B numbers (design section 9 item 5); they are not "written before looking".
SC_MODEL_NAME = "margin_sc"
ELO_MODEL_NAME = "margin_elo"
SC_FEATURE_SET = "sc1"
SC_FEATURES = ("elo_diff", "rest_diff", "home_b2b", "away_b2b", "three_in_four_diff", "games_played_min")
SC_RIDGE_ALPHA = 10.0              # fixed; never tuned (train.tune_hyperparams is not used)
SC_LAST_DEV_SEASON = "2024-25"     # 2025-26 onward is the one-shot confirmation segment
SC_CONFIRM_FROM_SEASON = "2025-26"
SC_CONFIRM_THROUGH = _dt.date(2026, 12, 15)   # literal on purpose: the confirmation takes no date argument
SC_FRESH_DAYS = 8                  # bdl_gate_checks freshness (row age, and both max-date gaps)
ELO_FALLBACK_G1A = 0.25            # margin_elo: MAE <= const MAE - 0.25 (calibration is reported, not gated)
SC_GATES = {
    "g1a_mae_vs_const": 0.25,                 # G1a: MAE <= const MAE - 0.25
    "g1b_dmae_hi_max": 0.10,                  # G1b: 99% upper bound of paired dMAE (sc1 - fs1) <= +0.10
    "g2_brier_vs_elo_max_delta": 0.0,         # G2': win Brier <= Elo-only win Brier
    "g2_cal_slope": Config.GATE_CAL_SLOPE,    # G2': calibration slope inside (0.7, 1.3)
    "g2_cal_intercept_abs": 0.3,              # G2': |intercept| <= 0.3
    "g3_bias_abs": Config.GATE_BIAS_ABS,      # G3: |bias| <= 0.5
    "g3_teams": 30,                           # G3: all 30 teams in the eligible rows
    "promotion_brier_tol": Config.PROMOTION_BRIER_TOL,
}
# Confirmation decision table (written before the one-shot run; criteria_hash covers it).
SC_DECISION_TABLE = (
    "sc1 passes G1a and G2' -> margin_sc",
    "sc1 fails any of them and Elo-only passes G1a on the same games -> margin_elo",
    "otherwise -> none (no predictions are published)",
)


def sc_config_hash() -> str:
    """sha256[:12] of the stage C constants plus CONFIG_HASH (sc1 shares Elo and window params with fs1)."""
    payload = json.dumps({
        "features": list(SC_FEATURES), "feature_set": SC_FEATURE_SET, "alpha": SC_RIDGE_ALPHA,
        "gates": SC_GATES, "elo_fallback_g1a": ELO_FALLBACK_G1A, "last_dev_season": SC_LAST_DEV_SEASON,
        "confirm_from": SC_CONFIRM_FROM_SEASON, "config_hash": CONFIG_HASH,
    }, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


SC_CONFIG_HASH = sc_config_hash()


if __name__ == "__main__":
    print(f"config_hash={CONFIG_HASH}")
    for k, v in asdict(CONFIG).items():
        print(f"  {k} = {v!r}")
