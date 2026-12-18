"""Lock-down for public_daily.yml / public_weekly.yml and the isolation of the existing workflows."""
from __future__ import annotations

import re

from tests import workflow_text as W

DAILY, WEEKLY = W.text("public_daily.yml"), W.text("public_weekly.yml")
WF_DIR = W.WF_DIR


def _step_of(job_text: str, needle: str) -> str:
    found = [n for n, body in W.steps(job_text).items() if needle in body]
    assert len(found) == 1, (needle, found)
    return found[0]


def test_existing_workflows_untouched_by_the_public_pipeline():
    for name in ("daily_nba.yml", "site.yml"):
        src = W.text(name)
        for forbidden in ("BALLDONTLIE", "run_public", "site_public", "public-pipeline", "public_daily"):
            assert forbidden not in src, (name, forbidden)


def test_balldontlie_key_only_in_the_run_public_step():
    for name in sorted(p.name for p in WF_DIR.glob("*.yml")):
        src = W.text(name)
        if name != "public_daily.yml":
            assert "BALLDONTLIE" not in W.code(src), name
    lines = [ln for ln in DAILY.splitlines() if "BALLDONTLIE" in ln and not ln.lstrip().startswith("#")]
    assert len(lines) == 1
    assert _step_of(W.jobs(DAILY)["run"], "secrets.BALLDONTLIE_API_KEY") == "Run public pipeline"
    assert "run: python -u -m jobs.run_public" in DAILY


def test_secrets_scoped_to_one_step_each():
    run_job = W.jobs(DAILY)["run"]
    assert len(W.secret_lines(DAILY)) == 2
    assert _step_of(run_job, "secrets.DATABASE_URL") == "Run public pipeline"
    assert "secrets." not in W.jobs(DAILY)["keepalive"]
    sw = W.secret_lines(WEEKLY)
    assert len(sw) == 2 and all("DATABASE_URL" in ln for ln in sw)
    steps = W.steps(W.jobs(WEEKLY)["weekly"])
    assert {n for n, b in steps.items() if "secrets." in b} == {"G1b check", "Train public model"}
    for src in (DAILY, WEEKLY):
        for forbidden in ("SUPABASE_", "ODDS_API_KEY", "CLOUDFLARE", "secrets: inherit"):
            assert forbidden not in src


def test_no_pull_request_triggers():
    for src in (DAILY, WEEKLY):
        assert "pull_request" not in W.code(src)
        assert "push:" not in W.triggers(src)


def test_daily_triggers_and_keepalive_split():
    on = W.triggers(DAILY)
    assert re.findall(r'- cron: "([^"]+)"', on) == ["50 2 * * *", "20 4 * * *", "50 5 * * *", "20 7 * * *", "20 12 * * *",
                                                         "40 12 * * 1"]
    assert "workflow_dispatch:" in on
    j = W.jobs(DAILY)
    assert "if: ${{ github.event.schedule != '40 12 * * 1' }}" in j["run"]
    assert "if: ${{ github.event.schedule == '40 12 * * 1' }}" in j["keepalive"]
    assert re.search(r"permissions:\n\s+actions: write", j["keepalive"])
    assert "actions/workflows/public_daily.yml/enable" in j["keepalive"]
    assert DAILY.count("actions: write") == 1 and ": write" in DAILY
    assert "timeout-minutes: 45" in j["run"]
    assert 'python-version: "3.11"' in DAILY and re.search(r"pip install .*pytest==\d", DAILY)
    assert "tests/test_bdl_isolation.py tests/test_sc_predict.py tests/test_public_*.py" in DAILY


def test_weekly_has_no_schedule_and_no_model_variable():
    on = W.triggers(WEEKLY)
    assert "workflow_dispatch:" in on and "schedule" not in on and "cron" not in on
    assert set(re.findall(r"inputs\.(\w+)", W.code(WEEKLY))) == {"activate"}
    assert "PUBLIC_MODEL" not in WEEKLY
    assert re.search(r"activate:\n(?:.*\n)*?\s+default: false", on)
    for p in WF_DIR.glob("*.yml"):
        assert "vars.PUBLIC_MODEL" not in p.read_text(encoding="utf-8"), p.name
    for name in ("public_daily.yml", "public_weekly.yml", "site_public.yml", "ci.yml"):
        assert "vars." not in W.code(W.text(name)), name       # no repo variables at all
    # if a cron is ever added it must come with a keepalive job
    assert "cron" not in on or "keepalive:" in WEEKLY


def test_weekly_steps_and_activation_rule():
    steps = W.steps(W.jobs(WEEKLY)["weekly"])
    names = list(steps)
    assert names.index("G1b check") < names.index("Train public model")
    assert "run: python -u -m jobs.g1b_check" in steps["G1b check"]
    train = steps["Train public model"]
    assert "if: ${{ !cancelled() }}" in train
    assert 'args="--model auto"' in train and "--model margin" not in train
    assert 'ACTIVATE: ${{ inputs.activate }}' in train and 'EVENT: ${{ github.event_name }}' in train
    assert re.search(r'if \[ "\$ACTIVATE" = "true" \] \|\| \[ "\$EVENT" = "schedule" \]; then\n\s+args="\$args --activate"', train)
    assert train.count("--activate") == 1
    assert "${{" not in train.split("run:")[1], "no expression interpolation inside the shell script"
    assert "timeout-minutes: 30" in WEEKLY


def test_shared_concurrency_group():
    for src in (DAILY, WEEKLY):
        m = re.search(r"(?m)^concurrency:\n  group: (\S+)\n  cancel-in-progress: (\w+)", src)
        assert m and m.groups() == ("public-pipeline", "false")
    site = W.text("site_public.yml")
    assert "group: public-pipeline" in W.jobs(site)["build"]


def test_least_privilege():
    for src in (DAILY, WEEKLY):
        assert re.search(r"^permissions:\n  contents: read\n", src, re.M)
        assert "id-token" not in src and "pages: write" not in src
    assert "ref:" not in W.code(DAILY) + W.code(WEEKLY)
