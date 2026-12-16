"""G2' power report for the one-shot confirmation. Research side, READ-ONLY, development seasons only.

    scripts/run.sh jobs.sc_power --out docs/handoff/margin-sc-g2-power.json

Takes the walk-forward predictions of sc1 / Elo-only / const on 2015-16..2024-25 (the table is cut to
season <= 2024-25 before walk_forward), slides a window of ~1,500 consecutive games (stride 100) and reports
the share of windows where the confirmation criteria would have FAILED: win Brier worse than Elo-only,
calibration slope outside (0.7, 1.3), |intercept| > 0.3, and G1a. Windows overlap, so they are not independent
draws (the report says so). It never changes a gate.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

import pandas as pd

from jobs import config
from jobs.bdl_gates import check_gates_sc, win_metrics
from jobs.bdl_model import cut_dev
from jobs.config import CONFIG
from jobs.evaluate import walk_forward
from jobs.score_features import build_score_table, load_bdl_bundles

WINDOW, STRIDE = 1500, 100


def window_stats(sc: pd.DataFrame, elo: pd.DataFrame, const: pd.DataFrame, window: int = WINDOW,
                 stride: int = STRIDE, gates=None) -> dict:
    gates = gates or config.SC_GATES
    order = sc.sort_values(["date", "game_id"]).reset_index(drop=True)
    ids = list(order["game_id"])
    cnt = {"brier_worse_than_elo": 0, "slope_out": 0, "intercept_out": 0, "g1a_fail": 0, "any_g1a_or_g2_fail": 0}
    n_win = 0
    for start in range(0, max(len(ids) - window, -1) + 1, stride):
        sel = set(ids[start:start + window])
        if len(sel) < window:
            break
        m_sc, m_elo, m_const = (win_metrics(x[x["game_id"].isin(sel)]) for x in (sc, elo, const))
        _, reasons = check_gates_sc(m_sc, m_const, m_elo, True, gates, parts=("g1a", "g2"))
        n_win += 1
        for key, tag in (("brier_worse_than_elo", "G2-brier"), ("slope_out", "G2-slope"),
                         ("intercept_out", "G2-intercept"), ("g1a_fail", "G1a")):
            cnt[key] += any(r.startswith(tag) for r in reasons)
        cnt["any_g1a_or_g2_fail"] += bool(reasons)
    share = {k: (v / n_win if n_win else None) for k, v in cnt.items()}
    return {"n_windows": n_win, "window_games": window, "stride": stride, "share_of_windows": share,
            "note": "windows overlap heavily (stride < window): shares are not independent draws"}


def run(conn) -> dict:
    table = cut_dev(build_score_table(load_bdl_bundles(conn)))
    alpha = config.SC_RIDGE_ALPHA
    sc = walk_forward(table, "ridge", cfg=CONFIG, ridge_alpha=alpha, features=list(config.SC_FEATURES))
    elo = walk_forward(table, "elo", cfg=CONFIG, ridge_alpha=alpha)
    const = walk_forward(table, "const", cfg=CONFIG, ridge_alpha=alpha)
    return {"segment": "2015-16..2024-25 walk-forward (development seasons)", "ridge_alpha": alpha,
            "criteria": {"gates": config.SC_GATES}, **window_stats(sc, elo, const)}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m jobs.sc_power")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    from jobs.bdl_model import connect
    conn = connect(readonly=True)
    try:
        result = run(conn)
    finally:
        conn.close()
    text = json.dumps(result, indent=1, default=str)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
