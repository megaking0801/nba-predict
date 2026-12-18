"""Plain data containers shared by queries / pages / render. No DB, no HTML here."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

# run(sql, params) -> list of row dicts
Run = Callable[..., List[dict]]


@dataclass(frozen=True)
class Game:
    bdl_id: int
    season: str
    season_type: str
    game_date_et: dt.date
    tipoff_utc: Optional[dt.datetime]
    home: str
    away: str
    status: str                      # scheduled | live | final
    status_raw: Optional[str]
    home_score: Optional[int]
    away_score: Optional[int]
    margin: Optional[int]
    score_suspect: bool
    is_cup_final: bool


@dataclass(frozen=True)
class Pred:
    model_name: str
    model_version: str
    predicted_at: Optional[dt.datetime]
    pred_margin: float
    sigma: Optional[float]
    p_home_win: float
    eligible: bool
    is_paper: bool


@dataclass(frozen=True)
class LiveGame:
    game: Game
    pred: Pred
    home_won_now: Optional[bool]
    correct_now: Optional[bool]
    counted: bool = True             # predicted on the game's own ET day: the only ones a record may count


@dataclass(frozen=True)
class Registry:
    model_name: str
    model_version: str
    feature_set: Optional[str]
    ridge_alpha: Optional[float]
    trained_at: Optional[dt.datetime]
    activated_at: Optional[dt.datetime]
    eval_through_date: Optional[dt.date]


@dataclass(frozen=True)
class BtRow:
    bdl_id: int
    segment: str                     # dev_period | untouched
    model_name: str
    pred_margin: float
    p_home_win: float
    margin: int
    game_date_et: dt.date


@dataclass(frozen=True)
class Coverage:
    segment: str
    model_name: str
    n_final: int
    n_eligible: int
    n_predicted: int


@dataclass
class View:
    """Everything the pages need, already read from the DB (pages never touch a connection)."""
    now_utc: dt.datetime
    today_et: dt.date
    current_season: str
    mode: str                                        # sc | elo | none
    registry: Optional[Registry] = None
    window_games: List[Game] = field(default_factory=list)       # [today-29, today+1] ET
    window_live: List[LiveGame] = field(default_factory=list)    # active model, same window
    page_live: List[LiveGame] = field(default_factory=list)      # current season, any model
    all_final: List[Game] = field(default_factory=list)
    season_games: List[Game] = field(default_factory=list)       # current season, every status (schedule)
    bt_run_id: Optional[object] = None
    bt_rows: List[BtRow] = field(default_factory=list)
    bt_coverage: List[Coverage] = field(default_factory=list)
    first_live_at: Optional[dt.datetime] = None
    updated_at: Optional[dt.datetime] = None
