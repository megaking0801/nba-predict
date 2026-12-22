"""jobs.train must exit with its own code when a gate keeps a model inactive, so CI can tell it from a crash."""
from __future__ import annotations

import re

import pandas as pd
import pytest

from jobs import train
from jobs.config import CONFIG
from jobs.features import FEATURE_NAMES
from tests import workflow_text as W


@pytest.fixture
def run_train(monkeypatch):
    def go(gates_ok: bool, totals_ok: bool, all_teams: bool = True):
        n = CONFIG.MIN_TRAIN_ROWS
        df = pd.DataFrame({**{f: [0.0] * n for f in FEATURE_NAMES}, "eligible": True, "margin": 1.0,
                           "date": pd.Timestamp("2026-01-01")})
        rep = {"kind": "ridge", "report_margin": {"mae": 1.0}, "report_cover": None, "report_betting": None,
               "preds": pd.DataFrame({"margin": [1.0], "mu": [0.0]})}
        saved = {}
        fakes = {
            "db_connect": lambda: type("C", (), {"close": lambda self: None})(), "ensure_schema": lambda c: None,
            "load_bundles": lambda c: [1], "build_feature_table": lambda b: df, "load_closing_lines": lambda c: [],
            "evaluate_kind": lambda *a, **k: dict(rep), "tune_hyperparams": lambda *a: {}, "score_key": lambda r: 0,
            "check_gates": lambda *a: (gates_ok, [] if gates_ok else ["G1"]), "team_coverage": lambda d: all_teams,
            "load_active": lambda *a: (None, None), "fit_candidate": lambda *a, **k: None,
            "estimate_sigma": lambda r: 1.0, "next_version": lambda *a: "v", "build_payload": lambda *a: {},
            "save_model": lambda *a, **k: saved.update(k), "train_totals": lambda *a: totals_ok}
        for name, fn in fakes.items():
            monkeypatch.setattr(train, name, fn)
        try:
            train.main()
            return 0, saved
        except SystemExit as e:
            return e.code, saved
    return go


def test_exit_codes(run_train):
    assert run_train(True, True) == (0, {"activate": True})
    assert run_train(False, True) == (train.EXIT_NOT_PROMOTED, {"activate": False})
    assert run_train(True, False) == (train.EXIT_NOT_PROMOTED, {"activate": True})
    assert run_train(False, False, all_teams=False)[0] == 1                 # broken data stays red
    assert train.EXIT_NOT_PROMOTED not in (0, 1, 2)      # 1 = uncaught exception, 2 = interpreter usage error


def test_workflow_maps_only_that_code_to_a_warning_and_skips_calibrate():
    step = W.steps(W.jobs(W.text("daily_nba.yml"))["nba"])["v2 train + calibrate"]
    assert f'if [ "$rc" -eq {train.EXIT_NOT_PROMOTED} ]; then' in step and "::warning" in step
    assert 'if [ "$rc" -ne 0 ]; then exit "$rc"; fi' in step
    assert re.search(r"exit 0\n\s+fi\n.*exit \"\$rc\".*\n\s+python -u -m jobs\.calibrate", step)
