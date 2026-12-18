"""Fake data + fake Run for the public (balldontlie) site. No DB, no network.

FakeDb.run(sql, params) dispatches on the `-- q:<name>` marker inside each SQL literal of
webui/public/queries.py and applies the same filters in Python, returning dict rows with the
column names the SQL selects.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Dict, List, Optional

from jobs.teams import CANONICAL_ABBRS

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 16, 15, 0, tzinfo=UTC)          # ET 12-16 10:00, Taipei 12-16 23:00
SEASON = "2026-27"
PREV = "2025-26"
EVIL = '<script>alert(1)</script>"\'&'
TEAMS = sorted(CANONICAL_ABBRS)

G_FINAL_PRED = 9001      # yesterday, final, correct prediction
G_FINAL_WRONG = 9002
G_TODAY = 9003           # tipoff 2026-12-17T00:30Z: ET 12-16 19:30, Taipei 12-17 08:30
G_TOMORROW_INELIGIBLE = 9004
G_LIVE = 9005
G_NULL_TIPOFF = 9006     # scheduled today, tipoff unknown, no prediction row
G_SUSPECT = 9007         # final, suspect score, has prediction
G_CUP = 9008             # cup final, has prediction
G_NOPRED_FINAL = 9009    # this season final without prediction -> no page
G_PREV_SEASON = 9010     # previous season final -> no page
G_EVIL = 9011            # evil strings


def game_row(bdl_id, home, away, date, tipoff, status="scheduled", hs=None, as_=None,
             season=SEASON, season_type="regular", suspect=False, cup=False, status_raw=None,
             fetched=None):
    margin = None if hs is None or as_ is None else hs - as_
    return {"bdl_id": bdl_id, "season": season, "season_type": season_type, "game_date_et": date,
            "tipoff_utc": tipoff, "home_abbr": home, "away_abbr": away, "status": status,
            "status_raw": status_raw, "home_score": hs, "away_score": as_, "margin": margin,
            "score_suspect": suspect, "is_cup_final": cup,
            "fetched_at": fetched or dt.datetime(2026, 12, 16, 14, 30, tzinfo=UTC)}


def pred_cols(p_home=0.62, pred_margin=3.5, eligible=True, model="margin_sc", version="sc1-2026-12-15",
              is_paper=True, predicted_at=None):
    return {"model_name": model, "model_version": version,
            "predicted_at": predicted_at or dt.datetime(2026, 12, 15, 20, 0, tzinfo=UTC),
            "pred_margin": pred_margin, "sigma": 12.0, "p_home_win": p_home, "eligible": eligible,
            "is_paper": is_paper}


def live_row(g: dict, p: dict, correct=None, home_won=None) -> dict:
    return {"bdl_id": g["bdl_id"], **p, "tipoff_utc": g["tipoff_utc"], "game_date_et": g["game_date_et"],
            "home_abbr": g["home_abbr"], "away_abbr": g["away_abbr"], "game_status": g["status"],
            "home_score": g["home_score"], "away_score": g["away_score"], "margin": g["margin"],
            "home_won_now": home_won, "correct_now": correct, "season": g["season"],
            "season_type": g["season_type"], "status_raw": g["status_raw"],
            "score_suspect": g["score_suspect"], "is_cup_final": g["is_cup_final"]}


def _round_robin_finals(start_id=100, n=90) -> List[dict]:
    """Final games for all 30 teams in the current season (2026-10-22 onward)."""
    out = []
    date = dt.date(2026, 10, 22)
    for i in range(n):
        home, away = TEAMS[i % 30], TEAMS[(i * 7 + 3) % 30]
        if home == away:
            away = TEAMS[(i * 7 + 4) % 30]
        if i % 3 == 2:
            date += dt.timedelta(days=1)
        tip = dt.datetime.combine(date, dt.time(23, 0), tzinfo=UTC)
        hs, as_ = 100 + (i * 5) % 23, 98 + (i * 3) % 21
        if hs == as_:
            as_ += 1
        out.append(game_row(start_id + i, home, away, date, tip, "final", hs, as_))
    return out


def _prev_season_finals() -> List[dict]:
    out = []
    date = dt.date(2025, 10, 22)
    for i in range(40):
        home, away = TEAMS[i % 30], TEAMS[(i * 11 + 5) % 30]
        if home == away:
            away = TEAMS[(i * 11 + 6) % 30]
        if i % 3 == 2:
            date += dt.timedelta(days=1)
        out.append(game_row(5000 + i, home, away, date,
                            dt.datetime.combine(date, dt.time(23, 0), tzinfo=UTC), "final",
                            105 + i % 9, 101 + i % 7, season=PREV))
    return out


class FakeDb:
    def __init__(self):
        self.games: List[dict] = []
        self.live: List[dict] = []
        self.registry: List[dict] = []
        self.bt: List[dict] = []
        self.coverage: List[dict] = []
        self.calls: List[str] = []

    # -- dispatch ---------------------------------------------------------
    def run(self, sql: str, params: tuple = ()) -> List[dict]:
        m = re.search(r"--\s*q:(\w+)", sql)
        assert m, f"query without -- q: marker: {sql[:80]!r}"
        name = m.group(1)
        self.calls.append(name)
        return getattr(self, "_q_" + name)(*params)

    def _q_registry_active(self, *params):
        # same rule as the SQL: only the two public model names, margin_sc first, then newest activation
        rows = [r for r in self.registry if r.get("is_active") and r.get("model_name") in ("margin_sc", "margin_elo")]
        rows.sort(key=lambda r: (r["model_name"] != "margin_sc", -(r["activated_at"].timestamp() if r.get("activated_at") else 0)))
        keys = ("model_name", "model_version", "feature_set", "ridge_alpha", "trained_at",
                "activated_at", "eval_through_date")
        return [{k: r.get(k) for k in keys} for r in rows[:1]]

    def _q_games_window(self, d1, d2):
        return [dict(g) for g in sorted(self.games, key=lambda g: (g["game_date_et"], g["bdl_id"]))
                if d1 <= g["game_date_et"] <= d2]

    def _q_season_schedule(self, season):
        rows = [g for g in self.games if g["season"] == season]
        rows.sort(key=lambda g: (g["game_date_et"], g["tipoff_utc"] is None,
                                 g["tipoff_utc"] or dt.datetime.min.replace(tzinfo=UTC), g["bdl_id"]))
        return [dict(g) for g in rows]

    def _q_all_final(self):
        return [dict(g) for g in sorted(self.games, key=lambda g: (g["game_date_et"], g["bdl_id"]))
                if g["status"] == "final"]

    def _q_live_window(self, model, d1, d2):
        return [dict(r) for r in self.live if r["model_name"] == model and d1 <= r["game_date_et"] <= d2]

    def _q_live_season(self, season):
        return [dict(r) for r in self.live if r["season"] == season]

    def _q_backtest_run(self, model):
        rows = [r for r in self.bt if r["model_name"] == model]
        if not rows:
            return []
        best = max(rows, key=lambda r: r["built_at"])
        return [{"run_id": best["run_id"], "built_at": best["built_at"]}]

    def _q_backtest_rows(self, run_id):
        return [dict(r) for r in self.bt if r["run_id"] == run_id]

    def _q_backtest_coverage(self, run_id):
        return [dict(r) for r in self.coverage if r["run_id"] == run_id]

    def _q_first_live(self, model):
        ts = [r["predicted_at"] for r in self.live if r["model_name"] == model]
        return [{"first_at": min(ts) if ts else None}]

    def _q_data_updated(self):
        ts = [g["fetched_at"] for g in self.games if g.get("fetched_at")]
        return [{"updated_at": max(ts) if ts else None}]


def _registry(mode: str, **over) -> List[dict]:
    if mode == "none":
        return []
    name = "margin_sc" if mode == "sc" else "margin_elo"
    row = {"model_name": name, "model_version": "v-2026-12-15", "feature_set": "sc1",
           "ridge_alpha": 10.0, "trained_at": dt.datetime(2026, 12, 15, 12, 0, tzinfo=UTC),
           "activated_at": dt.datetime(2026, 12, 15, 13, 0, tzinfo=UTC),
           "eval_through_date": dt.date(2026, 12, 15), "is_active": True}
    row.update(over)
    return [row]


def _backtest(db: FakeDb, model: str):
    built = dt.datetime(2026, 12, 15, 11, 0, tzinfo=UTC)
    ids = 20000
    for seg, d0, n in (("dev_period", dt.date(2020, 1, 1), 24), ("untouched", dt.date(2026, 1, 1), 10)):
        n_el = 0
        for i in range(n):
            ids += 1
            margin = (i % 7) * 3 - 8 if (i % 7) * 3 - 8 != 0 else 5
            d = d0 + dt.timedelta(days=i)
            if seg == "untouched":
                d = dt.date(2026, 11, 1) + dt.timedelta(days=i)      # max = 2026-11-10
            db.games.append(game_row(ids, "BOS", "LAL", d, None, "final",
                                     110 + max(margin, 0), 110 - min(margin, 0),
                                     season=SEASON if seg == "untouched" else "2019-20"))
            specs = {"margin_elo": (1.0 + i % 3, 0.52 + 0.03 * (i % 3))}
            specs[model] = (2.0 + i % 5, 0.55 + 0.02 * (i % 5)) if model != "margin_elo" else specs[model]
            for mname, (pm, p) in specs.items():
                db.bt.append({"run_id": "run-1", "bdl_id": ids, "segment": seg, "model_name": mname,
                              "pred_margin": pm, "sigma": 12.0, "p_home_win": p, "margin": margin,
                              "built_at": built, "game_date_et": d, "score_suspect": False,
                              "is_cup_final": False})
            n_el += 1
        for mname in {model, "margin_elo"}:
            db.coverage.append({"run_id": "run-1", "segment": seg, "model_name": mname,
                                "n_final": n + 3, "n_eligible": n + 1, "n_predicted": n})
    # excluded rows (must not be counted)
    ids += 1
    db.games.append(game_row(ids, "BOS", "LAL", dt.date(2026, 11, 2), None, "final", 100, 90,
                             season=SEASON, suspect=True))
    db.bt.append({"run_id": "run-1", "bdl_id": ids, "segment": "untouched", "model_name": model,
                  "pred_margin": 9.0, "sigma": 12.0, "p_home_win": 0.9, "margin": 10,
                  "built_at": built, "game_date_et": dt.date(2026, 11, 2), "score_suspect": True,
                  "is_cup_final": False})


def scenario(mode: str = "sc", with_backtest: bool = True, with_live: bool = True,
             evil=False, with_elo_rows: bool = True) -> FakeDb:
    db = FakeDb()
    db.registry = _registry(mode)
    model = "margin_elo" if mode == "elo" else "margin_sc"
    ver = "v-2026-12-15"
    if evil:
        # registry: valid model_name (it decides the mode) but evil version / feature_set;
        # live rows carry evil model_version, and (unless evil == "light") an evil model_name too
        db.registry = _registry(mode, model_version=EVIL, feature_set=EVIL)
        ver = EVIL
        if evil != "light":
            model = EVIL
    db.games += _round_robin_finals()
    db.games += _prev_season_finals()
    y, t, tm = dt.date(2026, 12, 15), dt.date(2026, 12, 16), dt.date(2026, 12, 17)
    g = {
        G_FINAL_PRED: game_row(G_FINAL_PRED, "BOS", "LAL", y, dt.datetime(2026, 12, 16, 1, 0, tzinfo=UTC),
                               "final", 112, 104),
        G_FINAL_WRONG: game_row(G_FINAL_WRONG, "DEN", "MIA", y, dt.datetime(2026, 12, 16, 2, 0, tzinfo=UTC),
                                "final", 99, 105),
        G_TODAY: game_row(G_TODAY, "NYK", "CHI", t, dt.datetime(2026, 12, 17, 0, 30, tzinfo=UTC)),
        G_TOMORROW_INELIGIBLE: game_row(G_TOMORROW_INELIGIBLE, "OKC", "PHX", tm,
                                        dt.datetime(2026, 12, 18, 1, 0, tzinfo=UTC)),
        G_LIVE: game_row(G_LIVE, "GSW", "SAC", t, dt.datetime(2026, 12, 16, 14, 0, tzinfo=UTC),
                         "live", 50, 47, status_raw="Q3"),
        G_NULL_TIPOFF: game_row(G_NULL_TIPOFF, "TOR", "ATL", t, None),
        G_SUSPECT: game_row(G_SUSPECT, "MIL", "IND", y, dt.datetime(2026, 12, 16, 0, 0, tzinfo=UTC),
                            "final", 177, 33, suspect=True),
        G_CUP: game_row(G_CUP, "SAS", "POR", dt.date(2026, 12, 13), dt.datetime(2026, 12, 14, 1, 0, tzinfo=UTC),
                        "final", 101, 99, season_type="regular", cup=True),
        G_NOPRED_FINAL: game_row(G_NOPRED_FINAL, "HOU", "DAL", dt.date(2026, 12, 10),
                                 dt.datetime(2026, 12, 11, 1, 0, tzinfo=UTC), "final", 95, 90),
        G_PREV_SEASON: game_row(G_PREV_SEASON, "BKN", "CHA", dt.date(2026, 4, 1),
                                dt.datetime(2026, 4, 2, 1, 0, tzinfo=UTC), "final", 90, 80, season=PREV),
    }
    if evil:
        g[G_EVIL] = game_row(G_EVIL, "ORL", "DET", t, dt.datetime(2026, 12, 17, 2, 0, tzinfo=UTC),
                             status_raw=EVIL)
    db.games += list(g.values())
    if with_live:
        P = lambda **k: pred_cols(model=model, version=ver, **k)  # noqa: E731
        rows = [
            live_row(g[G_FINAL_PRED], P(p_home=0.70), correct=True, home_won=True),
            live_row(g[G_FINAL_WRONG], P(p_home=0.60, pred_margin=2.0), correct=False, home_won=False),
            live_row(g[G_TODAY], P(p_home=0.62, pred_margin=3.5)),
            live_row(g[G_TOMORROW_INELIGIBLE], P(eligible=False, p_home=0.5, pred_margin=0.0)),
            live_row(g[G_LIVE], P(p_home=0.30, pred_margin=-6.0)),
            live_row(g[G_SUSPECT], P(p_home=0.6), correct=None),
            live_row(g[G_CUP], P(p_home=0.55), correct=True, home_won=True),
        ]
        if evil:
            rows.append(live_row(g[G_EVIL], P(p_home=0.51, pred_margin=0.4)))
        db.live += rows
    if with_backtest and mode != "none":
        _backtest(db, "margin_elo" if mode == "elo" else "margin_sc")
        if not with_elo_rows:
            db.bt = [r for r in db.bt if r["model_name"] != "margin_elo"]
    return db


def many_scored(db: FakeDb, n: int, model: str = "margin_sc", correct_every: int = 3) -> None:
    """Add n final, scored, correct/wrong live rows inside the 30-day window."""
    for i in range(n):
        gid = 30000 + i
        d = dt.date(2026, 11, 20) + dt.timedelta(days=i % 20)
        g = game_row(gid, TEAMS[i % 30], TEAMS[(i + 1) % 30], d,
                     dt.datetime.combine(d, dt.time(23, 0), tzinfo=UTC), "final", 110, 100)
        db.games.append(g)
        db.live.append(live_row(g, pred_cols(model=model), correct=(i % correct_every != 0), home_won=True))
