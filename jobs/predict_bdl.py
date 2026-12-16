"""Public flow: predict today's and tomorrow's (ET) games with the active bdl model.

    python -m jobs.predict_bdl        # WRITES bdl_predictions (needs the user's consent; run_public calls it)

Features come from score_features.replay_and_emit_upcoming (finals + not-yet-final games in one time-ordered
sequence, emit before update). Rows are append-only; UNIQUE (bdl_id, model_version, pred_day_et, features_hash)
+ ON CONFLICT DO NOTHING means a same-day rerun with unchanged inputs adds nothing, while changed inputs
(postponed game re-ingested, score corrected) add a new row. Nothing is written when no model is active
(including confirmation decision "none").
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from typing import Optional
from zoneinfo import ZoneInfo

from jobs.bdl_model import bdl_is_paper, connect, load_serving_model
from jobs.model import margin_to_win_prob
from jobs.score_features import load_final_rows, load_upcoming_rows, replay_and_emit_upcoming

ET = ZoneInfo("America/New_York")
INSERT_SQL = (
    "INSERT INTO public.bdl_predictions (bdl_id, model_name, model_version, config_hash, pred_day_et, "
    "pred_margin, sigma, p_home_win, eligible, games_played_min, features, features_hash, is_paper) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
    "ON CONFLICT (bdl_id, model_version, pred_day_et, features_hash) DO NOTHING")


def features_hash(features: dict, pred_margin: float) -> str:
    blob = json.dumps({"features": features, "pred_margin": round(float(pred_margin), 6)}, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def predict(conn, now_utc: Optional[dt.datetime] = None, echo=print) -> dict:
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc)
    today = now_utc.astimezone(ET).date()
    served = load_serving_model(conn)
    if served is None:
        echo("[bdl] no active model (or decision none): nothing written")
        return {"written": 0, "skipped": [], "model": None, "n_skipped": 0, "n_targets": 0, "skipped_teams": []}
    payload = served["payload"]
    ignored: list = []
    rows, skipped = replay_and_emit_upcoming(load_final_rows(conn), load_upcoming_rows(conn, today),
                                             now_utc, today, ignored=ignored)
    for s in skipped:
        echo(f"[bdl] skipped {s['bdl_id']}: {s['reason']}")
    for s in ignored:
        echo(f"[bdl] ignored stale {s['bdl_id']} ({s['game_date_et']}): {s['reason']}")
    paper = bdl_is_paper()
    sigma = float(payload["sigma"])
    n = 0
    try:
        with conn.cursor() as cur:
            for r in rows:
                x = [[r["features"][name] for name in payload["feature_names"]]]
                mu = float(payload["model"].predict(x)[0])
                cur.execute(INSERT_SQL, (
                    r["bdl_id"], served["model_name"], served["model_version"], served["config_hash"], today,
                    mu, sigma, margin_to_win_prob(mu, sigma), r["eligible"], r["games_played_min"],
                    json.dumps(r["features"], sort_keys=True), features_hash(r["features"], mu), paper))
                n += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    echo(f"[bdl] predict {today}: {n} targets ({served['model_name']} {served['model_version']}), "
         f"{len(skipped)} skipped")
    skipped_teams = sorted({t for s in skipped for t in s.get("blocked_teams", [])})
    return {"written": n, "skipped": skipped, "model": served["model_name"], "n_skipped": len(skipped),
            "n_targets": n + len(skipped), "skipped_teams": skipped_teams, "ignored": ignored}


def main() -> int:
    conn = connect()
    try:
        predict(conn)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
