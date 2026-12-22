"""public_clock.yml: starts public_daily and site_public on time, with no secrets and no other rights."""
from __future__ import annotations

import re

from tests import workflow_text as W

CLOCK = W.text("public_clock.yml")


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def test_least_privilege_and_no_secrets():
    assert re.search(r"^permissions:\n  actions: write", CLOCK, re.M)
    assert CLOCK.count(": write") == 1 and "contents:" not in W.code(CLOCK)
    assert not W.secret_lines(CLOCK) and "vars." not in W.code(CLOCK)
    assert "uses:" not in W.code(CLOCK)                      # no checkout, no third-party action
    assert "GH_TOKEN: ${{ github.token }}" in CLOCK


def test_triggers():
    on = W.triggers(CLOCK)
    assert re.findall(r'- cron: "([^"]+)"', on) == ["17 * * * *"]
    assert "pull_request" not in on and "push:" not in on


def test_does_not_block_the_pipeline_group():
    assert re.search(r"(?m)^concurrency:\n  group: public-clock\b", CLOCK)
    assert "group: public-pipeline" not in W.code(CLOCK)


def test_only_starts_the_two_public_workflows():
    assert set(re.findall(r"\b(\w+\.yml)\b", W.code(CLOCK))) == {"public_daily.yml", "site_public.yml"}
    assert "--ref main" in CLOCK and "-f target=main -f deploy=true" in CLOCK


def test_targets_fit_in_one_job_and_avoid_the_midnight_et_failures():
    opens = _minutes(re.search(r'OPENS: "([\d:]+)"', CLOCK).group(1))
    targets = [_minutes(t) for t in re.search(r'TARGETS: "([^"]+)"', CLOCK).group(1).split()]
    limit = int(re.search(r"timeout-minutes: (\d+)", CLOCK).group(1))
    assert targets == sorted(targets) and opens < targets[0]
    assert targets[-1] - opens + 15 <= limit < 360           # GitHub stops a job after 6 hours
    # 05:00 UTC is midnight ET in winter: unfinished games then make run_public exit 4
    assert not [t for t in targets if 5 * 60 <= t < 6 * 60 + 30]
