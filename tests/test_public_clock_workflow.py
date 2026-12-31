"""public_clock.yml: starts public_daily and site_public on time, with no secrets and no other rights."""
from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import subprocess
import textwrap

import pytest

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


def _env(name: str) -> str:
    return re.search(rf'{name}: "([^"]+)"', CLOCK).group(1)


def test_targets_fit_in_one_job_and_avoid_the_midnight_et_failures():
    opens, closes = _minutes(_env("OPENS")) - 24 * 60, _minutes(_env("CLOSES"))
    targets = [_minutes(t) for t in _env("TARGETS").split()]
    limit, reach = int(re.search(r"timeout-minutes: (\d+)", CLOCK).group(1)), int(_env("REACH_MINUTES"))
    assert targets == sorted(targets) and targets[-1] < closes
    assert reach + 15 <= limit < 360                          # GitHub stops a job after 6 hours
    assert targets[0] - opens <= reach                        # every run in the window reaches the first target
    # 05:00 UTC is midnight ET in winter: unfinished games then make run_public exit 4
    assert not [t for t in targets if 5 * 60 <= t < 6 * 60 + 30]


STUBS = {   # a fake clock: sleep moves it, date reads it, gh records what was started and when
    "sleep": 'echo $(( $(cat "$T/now") + $1 )) > "$T/now"',
    "date": 'for a in "$@"; do [ "$a" = -d ] && exec "$REAL_DATE" "$@"; done\nexec "$REAL_DATE" -d "@$(cat "$T/now")" "$@"',
    "gh": """if [ "$1 $2" = "workflow run" ]; then echo "$3 $(cat "$T/now")" >> "$T/log"; exit 0; fi
case "$*" in
  *created_at*) s=$(grep public_daily.yml "$T/log" | tail -1 | cut -d' ' -f2); exec "$REAL_DATE" -u -d "@${s:-0}" +%FT%TZ ;;
  *status*) echo completed success ;;
  *) wc -l < "$T/log" ;;
esac""",
}


@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="needs bash and GNU date")
@pytest.mark.parametrize("starts, served", [
    (["2026-12-26 03:06"], ["03:40", "04:50", "06:35"]),
    (["2026-12-27 00:54", "2026-12-27 07:20"], ["03:40", "04:50", "06:35"]),       # missed by the old window
    (["2026-12-30 23:42", "2026-12-31 06:40"], ["03:40", "04:50", "06:40"]),       # missed by the old window
    (["2026-12-29 03:44"], ["03:44", "04:50", "06:35"]),
    (["2026-12-27 07:20"], ["07:20"]),
    (["2026-12-27 09:54"], []), (["2026-12-27 20:43"], []),
])
def test_replayed_start_times(tmp_path, starts, served):
    block = CLOCK[CLOCK.index("        run: |\n") + len("        run: |\n"):]
    (tmp_path / "clock.sh").write_text(textwrap.dedent(block), encoding="utf-8")
    for name, body in STUBS.items():
        (tmp_path / name).write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
        (tmp_path / name).chmod(0o755)
    (tmp_path / "log").write_text("")
    env = {**os.environ, "T": str(tmp_path), "REAL_DATE": shutil.which("date"), "REPO": "o/r",
           "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
           **{k: _env(k) for k in ("OPENS", "CLOSES", "REACH_MINUTES", "TARGETS")}}
    for s in starts:
        t0 = int(dt.datetime.fromisoformat(s + "+00:00").timestamp())
        (tmp_path / "now").write_text(str(t0))
        done = subprocess.run(["bash", "-e", str(tmp_path / "clock.sh")], env=env, capture_output=True, text=True, timeout=60)
        assert done.returncode == 0, done.stderr
        assert int((tmp_path / "now").read_text()) - t0 < 358 * 60
    log = [x.split() for x in (tmp_path / "log").read_text().splitlines()]
    assert [w for w, _ in log] == ["public_daily.yml", "site_public.yml"] * len(served)
    assert [f"{dt.datetime.fromtimestamp(int(t), dt.timezone.utc):%H:%M}" for w, t in log if w == "public_daily.yml"] == served
