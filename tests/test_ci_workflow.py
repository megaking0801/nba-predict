"""Text-level checks for .github/workflows/ci.yml: full pytest on every push / PR, never any secret."""
from __future__ import annotations

import re

from tests import workflow_text as W

SRC = W.text("ci.yml")


def test_no_secrets_at_all():
    assert "secrets." not in SRC and "secrets:" not in SRC
    assert "pull_request_target" not in SRC


def test_triggers_push_and_pull_request_without_path_filter():
    on = W.triggers(SRC)
    assert re.search(r"(?m)^  push:", on) and re.search(r"(?m)^  pull_request:", on)
    assert "paths" not in SRC and "branches" not in W.code(on)
    assert "schedule" not in on and "workflow_dispatch" not in on


def test_runs_the_full_suite_on_python_311():
    assert re.search(r"(?m)^\s+run: python -m pytest tests -q\s*$", SRC)
    assert 'python-version: "3.11"' in SRC
    assert "pip install -r requirements.txt" in SRC and re.search(r"pip install .*pytest==\d", SRC)
    assert "timeout-minutes: 15" in SRC


def test_read_only_and_cancelling_concurrency():
    assert re.search(r"^permissions:\n  contents: read\n", SRC, re.M)
    assert ": write" not in SRC and "id-token" not in SRC
    assert "group: ci-${{ github.ref }}" in SRC and "cancel-in-progress: true" in SRC
