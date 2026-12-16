"""Stage B evaluation helpers: the keep rule and the confirmation-segment cut."""
import pandas as pd
import pytest

from jobs.score_ablation import cut_dev, decide_sc

PASS = {"mean": -0.05, "lo": -0.08, "hi": -0.01, "share_negative": 0.8,
        "win_brier_delta": -0.001, "n_base": 100, "n_cand": 100}


def test_keep_when_every_condition_holds():
    assert decide_sc(PASS) == {"keep": True, "failed": []}


@pytest.mark.parametrize("change,reason", [
    ({"mean": -0.01}, "gain"), ({"hi": 0.001}, "interval"), ({"share_negative": 0.5}, "seasons"),
    ({"win_brier_delta": 0.0001}, "win_brier"), ({"win_brier_delta": None}, "win_brier"),
    ({"n_cand": 99}, "coverage")])
def test_each_condition_can_fail(change, reason):
    out = decide_sc({**PASS, **change})
    assert not out["keep"] and reason in out["failed"]


def test_cut_dev_drops_confirmation_segment():
    t = pd.DataFrame({"season": ["2023-24", "2024-25", "2025-26", "2026-27"], "x": range(4)})
    assert list(cut_dev(t)["season"]) == ["2023-24", "2024-25"]
