"""Tiny text helpers for the workflow lock-down tests (PyYAML is not in requirements.txt, so no yaml)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List

WF_DIR = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def text(name: str) -> str:
    return (WF_DIR / name).read_text(encoding="utf-8")


def jobs(src: str) -> Dict[str, str]:
    """{job id: its text} for the top-level `jobs:` mapping (jobs are indented two spaces)."""
    body = src.split("\njobs:\n", 1)[1]
    parts = re.split(r"(?m)^  ([A-Za-z_][\w-]*):\s*$", body)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def steps(job_text: str) -> Dict[str, str]:
    """{step name: its text} (steps start with `      - name:`)."""
    parts = re.split(r"(?m)^      - name:\s*(.+?)\s*$", job_text)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def triggers(src: str) -> str:
    """The text of the top-level `on:` block."""
    m = re.search(r"(?ms)^on:\n(.*?)(?=^\S)", src)
    assert m, "no on: block"
    return m.group(1)


def secret_lines(src: str) -> List[str]:
    return [ln for ln in src.splitlines() if "secrets." in ln and not ln.lstrip().startswith("#")]


def code(src: str) -> str:
    """Source without comment-only lines (so comments can mention names the tests forbid in code)."""
    return "\n".join(ln for ln in src.splitlines() if not ln.lstrip().startswith("#"))
