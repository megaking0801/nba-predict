"""Text-level checks for .github/workflows/site_public.yml (public site -> Cloudflare Pages).
Mirrors tests/test_site_workflow.py: no yaml import."""
from __future__ import annotations

import re

from tests import workflow_text as W

SRC = W.text("site_public.yml")
CODE = W.code(SRC)
JOBS = W.jobs(SRC)
BUILD, DEPLOY, FRESH = JOBS["build"], JOBS["deploy"], JOBS["freshness"]


def _enclosing_step(job_text: str, needle: str) -> str:
    found = [n for n, body in W.steps(job_text).items() if needle in body]
    assert len(found) == 1, (needle, found)
    return found[0]


def test_jobs_are_exactly_build_deploy_freshness():
    assert list(JOBS) == ["build", "deploy", "freshness"]


def test_secrets_only_in_their_own_steps():
    assert len(W.secret_lines(SRC)) == 3
    assert _enclosing_step(BUILD, "secrets.DATABASE_URL") == "Build public site"
    assert _enclosing_step(DEPLOY, "secrets.CLOUDFLARE_API_TOKEN") == "Deploy to Cloudflare Pages"
    assert _enclosing_step(DEPLOY, "secrets.CLOUDFLARE_ACCOUNT_ID") == "Deploy to Cloudflare Pages"
    assert "CLOUDFLARE" not in BUILD and "DATABASE_URL" not in DEPLOY and "secrets." not in FRESH
    for forbidden in ("BALLDONTLIE", "SUPABASE_", "ODDS_API_KEY", "daily_nba", "GITHUB_TOKEN"):
        assert forbidden not in CODE, forbidden
    assert "secrets: inherit" not in SRC and "toJSON(secrets)" not in SRC


def test_no_untrusted_checkout_triggers_or_extra_privileges():
    for forbidden in ("head_sha", "head_branch", "ref:", "pull_request", "pull_request_target"):
        assert forbidden not in CODE, forbidden
    assert not re.search(r"(?m)^  schedule:", W.triggers(SRC))
    assert ": write" not in SRC and "id-token" not in SRC
    assert re.search(r"^permissions:\n  contents: read\n", SRC, re.M)
    assert "uses: actions/checkout@v4" in BUILD and "actions/checkout" not in DEPLOY


def test_triggers():
    on = W.triggers(SRC)
    m = re.search(r"workflow_run:\n\s+workflows: \[(.*?)\]\n\s+types: \[completed\]", on)
    assert m and [x.strip() for x in m.group(1).split(",")] == ['"public_daily"', '"public_weekly"']
    dispatch = on.split("workflow_dispatch:")[1].split("\n  push:")[0]
    assert re.search(r"(?m)^      target:", dispatch) and re.search(r"(?m)^      deploy:", dispatch)
    assert "options: [main, preview]" in dispatch and "default: preview" in dispatch
    assert re.search(r"(?m)^      deploy:\n(?:.*\n)*?\s+default: true", dispatch)
    push = on.split("  push:")[1]
    assert "branches: [main]" in push
    paths = re.findall(r'- "([^"]+)"', push)
    assert paths == ["webui/public/**", "jobs/teams.py", "jobs/config.py", "jobs/db_utils.py", "requirements.txt",
                     ".github/workflows/site_public.yml", "tests/test_public_*.py",
                     "tests/test_site_public_workflow.py"]


def test_concurrency_is_per_job_not_workflow_level():
    assert not re.search(r"(?m)^concurrency:", SRC)
    b = re.search(r"concurrency:\n\s+group: (\S+)\n\s+cancel-in-progress: (\w+)", BUILD)
    d = re.search(r"concurrency:\n\s+group: (\S+)\n\s+cancel-in-progress: (\w+)", DEPLOY)
    assert b and b.groups() == ("public-pipeline", "false")
    assert d and d.groups() == ("pages-public", "false")
    assert "concurrency" not in FRESH


def test_deploy_condition_is_verbatim_and_needs_build():
    assert "    if: ${{ github.event_name != 'workflow_dispatch' || inputs.deploy }}\n" in DEPLOY
    assert "needs: build" in DEPLOY


def test_freshness_is_an_alarm_not_a_gate():
    assert "needs: build" in FRESH and "needs: deploy" not in FRESH
    assert "needs: deploy" not in DEPLOY + BUILD
    assert "> 36" in FRESH and "limit 36" in FRESH
    assert re.search(r"data_age_hours: \$\{\{ steps\.age\.outputs\.data_age_hours \}\}", BUILD)


def test_build_commands_verbatim_and_timeouts():
    assert "run: python -m webui.public.build --out site_public --meta-out build_meta.json" in BUILD
    assert "tests/test_public_*.py" in BUILD and "python -m pytest tests -q" not in SRC   # full suite lives in ci.yml
    assert "timeout-minutes: 15" in BUILD and "timeout-minutes: 10" in DEPLOY
    assert 'python-version: "3.11"' in BUILD and "pip install -r requirements.txt" in BUILD
    assert re.search(r"pip install .*pytest==\d", BUILD)
    assert "pytest" not in (W.WF_DIR.parents[1] / "requirements.txt").read_text()
    assert "retention-days: 1" in BUILD and "if-no-files-found: error" in BUILD


def test_verify_artifact_step_checks_headers_and_friends():
    body = W.steps(DEPLOY)["Verify artifact"]
    for f in ("_headers", "robots.txt", "sitemap.xml", "404.html"):
        assert f"test -f site_public/{f}" in body


def test_action_pins():
    uses = re.findall(r"uses:\s*(\S+)", CODE)
    wr = [u for u in uses if u.startswith("cloudflare/wrangler-action@")]
    assert len(wr) == 1 and re.fullmatch(r"cloudflare/wrangler-action@[0-9a-f]{40}", wr[0])
    assert re.search(r"wrangler-action@[0-9a-f]{40} # v4\.\d+\.\d+", SRC)
    assert all(re.fullmatch(r"actions/[\w-]+@v\d+", u) for u in uses if u not in wr), uses
    assert re.search(r'wranglerVersion: "\d+\.\d+\.\d+"', SRC) and "wranglerVersion: \"latest\"" not in CODE
    assert 'WRANGLER_SEND_METRICS: "false"' in SRC


def test_deploy_command_fixed_project_branch_dir():
    cmd = re.search(r"command: (pages deploy .*)", SRC).group(1)
    assert cmd.startswith("pages deploy site_public ")
    assert "--project-name=allcorrectlearn-predict" in cmd
    assert "--branch=${{ env.TARGET_BRANCH }}" in cmd
    # TARGET_BRANCH can only ever be the literal 'preview' or 'main'
    assert re.search(r"TARGET_BRANCH: \$\{\{ github\.event_name == 'workflow_dispatch' && inputs\.target == "
                     r"'preview' && 'preview' \|\| 'main' \}\}", SRC)
    assert "gitHubToken" not in SRC and "deployments: write" not in SRC
    assert "cloudflare/wrangler-action" not in BUILD and "setup-node" in DEPLOY
