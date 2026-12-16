"""Read-only data checks for bdl_games."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from jobs.quality import bdl_checks
from tests.quality_fakes import assert_select_only, fake_run, frame

MODULE = Path(bdl_checks.__file__)


def test_module_is_select_only():
    assert_select_only(MODULE)


def test_findings_from_counts():
    now = dt.datetime(2026, 12, 16, 12, tzinfo=dt.timezone.utc)
    run, db = fake_run({
        "qc:BDL1": frame([(2, 400)], ["n_bad", "n_total"]),
        "qc:BDL2": frame([(4, 14551)], ["n_bad", "n_total"]),
        "qc:BDL3": frame([(0, 14000)], ["n_bad", "n_total"]),
        "qc:BDL4": frame([(now - dt.timedelta(hours=30),)], ["last_fetch"]),
    })
    out = {f.check_id: f for f in bdl_checks.run_checks(run, now=now)}
    assert out["BDL1"].n_bad == 2 and out["BDL1"].severity == "warn"
    assert out["BDL2"].n_bad == 4 and out["BDL2"].severity == "info"
    assert out["BDL3"].n_bad == 0
    assert out["BDL4"].n_bad == 1 and out["BDL4"].detail["hours"] == 30.0
    assert all("UPDATE " not in sql.upper() for sql, _ in db.calls)


def test_fresh_fetch_is_ok():
    now = dt.datetime(2026, 12, 16, 12, tzinfo=dt.timezone.utc)
    run, _ = fake_run({
        "qc:BDL1": frame([(0, 0)], ["n_bad", "n_total"]),
        "qc:BDL2": frame([(0, 0)], ["n_bad", "n_total"]),
        "qc:BDL3": frame([(0, 0)], ["n_bad", "n_total"]),
        "qc:BDL4": frame([(now - dt.timedelta(hours=2),)], ["last_fetch"]),
    })
    out = {f.check_id: f for f in bdl_checks.run_checks(run, now=now)}
    assert out["BDL4"].n_bad == 0
