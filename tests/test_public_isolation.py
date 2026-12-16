"""The public site must stay isolated from the research/ESPN code (plan stage D §7)."""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PUB = ROOT / "webui" / "public"
FILES = sorted(PUB.rglob("*.py"))

FORBIDDEN_MODULES = ("webui.render", "webui.queries", "webui.build_site", "streamlit",
                     "jobs.features", "jobs.ingest_espn", "jobs.schema")
FORBIDDEN_NAMES = ("normalize_espn_abbr", "DISCLAIMER_HTML", "static_page")
FORBIDDEN_ATTR_PREFIX = ("webui.render", "jobs.features")
TABLE_WHITELIST = {"bdl_games", "bdl_v_live_record", "bdl_v_pre_game_pred", "bdl_backtest",
                   "bdl_backtest_coverage", "bdl_v_active_model"}


def _bad_module(mod: str) -> bool:
    return any(mod == m or mod.startswith(m + ".") for m in FORBIDDEN_MODULES)


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def test_files_exist():
    names = {p.name for p in FILES}
    assert {"site.py", "model.py", "queries.py", "elo.py", "render.py", "seo.py", "pages.py",
            "build.py"} <= names


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_imports_and_names(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if _bad_module(a.name):
                    bad.append(f"import {a.name}")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if node.level >= 2:
                bad.append("relative import above the package")
            if node.level == 0:
                if _bad_module(mod):
                    bad.append(f"from {mod}")
                for a in node.names:
                    if _bad_module(f"{mod}.{a.name}"):
                        bad.append(f"from {mod} import {a.name}")
                    if a.name in FORBIDDEN_NAMES:
                        bad.append(f"imports {a.name}")
                if mod == "jobs.teams":
                    extra = {a.name for a in node.names} - {"TEAM_NAME_CH", "require_abbr"}
                    if extra:
                        bad.append(f"jobs.teams imports {sorted(extra)}")
        elif isinstance(node, ast.Attribute):
            d = _dotted(node)
            if d and (any(d.startswith(p) for p in FORBIDDEN_ATTR_PREFIX)
                      or d.split(".")[-1] in FORBIDDEN_NAMES):
                bad.append(f"attribute {d}")
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_NAMES or node.id in ("__import__", "importlib", "eval", "exec"):
                bad.append(f"name {node.id}")
    assert not bad, bad


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_source_has_no_research_names(path):
    text = path.read_text(encoding="utf-8").lower()
    for word in ("espn", "games_v2", "model_registry_v2", "v_app_board"):
        assert word not in text, f"{path.name} mentions {word}"


def _run_calls():
    tree = ast.parse((PUB / "queries.py").read_text(encoding="utf-8"))
    return [n for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "run"]


def test_every_run_call_uses_a_plain_string_literal():
    calls = _run_calls()
    assert len(calls) >= 10
    for c in calls:
        assert c.args and isinstance(c.args[0], ast.Constant) and isinstance(c.args[0].value, str), \
            f"line {c.lineno}: SQL must be a literal string"
    tree = ast.parse((PUB / "queries.py").read_text(encoding="utf-8"))
    for n in ast.walk(tree):
        assert not isinstance(n, ast.JoinedStr), f"f-string at line {n.lineno}"
        if isinstance(n, ast.Attribute) and n.attr in ("format", "join"):
            pytest.fail(f".{n.attr} at line {n.lineno}")


def _sql_literals():
    return [c.args[0].value for c in _run_calls()]


def _strip_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def test_sql_reads_only_whitelisted_bdl_objects():
    seen = set()
    for sql in _sql_literals():
        body = _strip_comments(sql)
        for ident in re.findall(r"\b(?:FROM|JOIN)\s+([A-Za-z_][\w.]*)", body, flags=re.I):
            name = ident.split(".")[-1]
            assert name.startswith("bdl_"), f"non-bdl object {ident}"
            assert name in TABLE_WHITELIST, f"{name} not whitelisted"
            seen.add(name)
        assert not re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE)\b", body, flags=re.I)
        assert "%" not in body.replace("%s", ""), "only %s bind parameters allowed"
        assert re.match(r"\s*--\s*q:\w+", sql), "each query starts with a -- q:<name> marker"
    assert seen == TABLE_WHITELIST


def _split_top_level(text: str) -> list:
    parts, depth, cur = [], 0, []
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def _view_columns(ddl: str) -> dict:
    """`CREATE OR REPLACE VIEW public.x AS SELECT [DISTINCT ON (...)] <list> FROM ...` -> {x: [aliases in order]}."""
    out = {}
    for m in re.finditer(r"CREATE OR REPLACE VIEW\s+(?:public\.)?(\w+)\s+AS\s+SELECT\s+(.*?)\n\s*FROM\b", ddl, re.S):
        body = m.group(2)
        body = re.sub(r"^DISTINCT ON\s*\([^)]*\)\s*", "", body.strip())
        cols = []
        for item in _split_top_level(body):
            alias = re.search(r"\bAS\s+(\w+)\s*$", item, re.I | re.S)
            cols.append(alias.group(1) if alias else re.search(r"(\w+)\s*$", item).group(1))
        out[m.group(1)] = cols
    return out


def _ddl_columns() -> dict:
    from jobs import bdl_schema
    ddl = bdl_schema.BDL_DDL + "\n" + "\n".join(bdl_schema.BDL_SC_STATEMENTS)
    out = {}
    for m in re.finditer(r"CREATE TABLE IF NOT EXISTS\s+(?:public\.)?(\w+)\s*\((.*?)\n\);", ddl, re.S):
        cols = set()
        for line in m.group(2).splitlines():
            line = line.strip()
            tok = line.split()[0] if line else ""
            if tok and tok.upper() not in ("PRIMARY", "UNIQUE", "CONSTRAINT", "CHECK", "FOREIGN") \
                    and re.match(r"^[a-z_]+$", tok):
                cols.add(tok)
        out[m.group(1)] = cols
    for name, cols in _view_columns(ddl).items():
        out[name] = set(cols)
    return out


def test_view_parser_sees_live_views_and_keeps_column_order_stable():
    from jobs import bdl_schema
    ddl = "\n".join(bdl_schema.BDL_SC_STATEMENTS)
    views = _view_columns(ddl)
    live, pre = views["bdl_v_live_record"], views["bdl_v_pre_game_pred"]
    assert live[:4] == ["bdl_id", "prediction_id", "model_name", "model_version"] and live[-2:] == ["is_cup_final", "score_suspect"]
    assert pre[:len(live)] == live and pre[len(live):] == ["counted"]      # additive: new columns only at the end
    assert "bdl_id" in _ddl_columns()["bdl_v_live_record"]


def test_every_whitelisted_object_has_a_parsed_definition():
    assert TABLE_WHITELIST <= set(_ddl_columns()), TABLE_WHITELIST - set(_ddl_columns())


@pytest.mark.parametrize("table", sorted(TABLE_WHITELIST))
def test_column_contract_against_bdl_schema(table):
    cols = _ddl_columns()
    assert table in cols, f"{table} is not defined in jobs/bdl_schema.py"
    for sql in _sql_literals():
        body = _strip_comments(sql)
        aliases = {}
        for m in re.finditer(r"\b(?:FROM|JOIN)\s+(?:public\.)?(bdl_\w+)(?:\s+(?:AS\s+)?(?!ON\b|WHERE\b|GROUP\b|ORDER\b|JOIN\b|LIMIT\b)(\w+))?", body, flags=re.I):
            aliases[m.group(2) or m.group(1)] = m.group(1)
        for alias, col in re.findall(r"\b(\w+)\.(\w+)\b", body):
            if aliases.get(alias) == table:
                assert col in cols[table], f"{table}.{col} missing from DDL"


def test_build_module_has_no_forbidden_connection_sharing():
    text = (PUB / "build.py").read_text(encoding="utf-8")
    assert "readonly=True" in text and 'isolation_level="REPEATABLE READ"' in text
