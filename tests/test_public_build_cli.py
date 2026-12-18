"""build CLI: --out safety, self-check failure -> non-zero, readonly connection, .gitignore."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from tests import public_fakes as F
from webui.public import build

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("bad", ["/", "~", ".", ""])
def test_out_dir_refuses_dangerous_paths(bad):
    with pytest.raises(ValueError):
        build.safe_out_dir(Path(bad).expanduser(), repo_root=ROOT)


def test_out_dir_refuses_repo_root_and_foreign_nonempty(tmp_path):
    with pytest.raises(ValueError):
        build.safe_out_dir(ROOT, repo_root=ROOT)
    other = tmp_path / "stuff"
    other.mkdir()
    (other / "a.txt").write_text("x")
    with pytest.raises(ValueError):
        build.safe_out_dir(other, repo_root=ROOT)
    ok = tmp_path / "site_public"
    ok.mkdir()
    (ok / "a.txt").write_text("x")
    assert build.safe_out_dir(ok, repo_root=ROOT) == ok.resolve()
    assert build.safe_out_dir(tmp_path / "new-site", repo_root=ROOT)


def test_gitignore_lists_public_output():
    lines = (ROOT / ".gitignore").read_text().splitlines()
    assert "site_public/" in lines and "site_public.tmp/" in lines


def test_main_exits_nonzero_when_self_check_fails(tmp_path, monkeypatch, capsys):
    db = F.scenario()

    class Conn:
        def set_session(self, **kw): pass
        def close(self): pass
        def cursor(self): raise AssertionError("fake run is used instead")

    monkeypatch.setattr(build, "connect_readonly", lambda: Conn())
    monkeypatch.setattr(build, "make_run", lambda conn: db.run)
    out = tmp_path / "site_public"
    assert build.main(["--out", str(out), "--now", "2026-12-16T15:00:00+00:00"]) == 0
    assert (out / "index.html").exists()
    monkeypatch.setattr(build, "check_site", lambda p: ["broken link"])
    out2 = tmp_path / "site_public2"
    assert build.main(["--out", str(out2)]) == 1
    assert "broken link" in capsys.readouterr().out
    assert not out2.exists()


def test_main_reports_connection_failure_without_secret(tmp_path, monkeypatch, capsys):
    def boom():
        raise RuntimeError("postgres://user:SECRET@host/db")
    monkeypatch.setattr(build, "connect_readonly", boom)
    assert build.main(["--out", str(tmp_path / "site_public")]) == 1
    assert "SECRET" not in capsys.readouterr().out


def test_connect_readonly_sets_readonly_session_and_timeout(monkeypatch):
    calls = []

    class Cur:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, sql, params=None): calls.append(("sql", sql))

    class Conn:
        def set_session(self, **kw): calls.append(("session", kw))
        def cursor(self): return Cur()

    monkeypatch.setattr(build, "db_connect", lambda: Conn())
    build.connect_readonly()
    assert ("session", {"isolation_level": "REPEATABLE READ", "readonly": True}) in calls
    assert any(k == "sql" and "statement_timeout" in v for k, v in calls)


def test_whole_build_uses_only_the_given_run(tmp_path):
    db = F.scenario()
    build.build(db.run, tmp_path / "site_public", F.NOW)
    assert db.calls and set(db.calls) <= {
        "registry_active", "games_window", "all_final", "season_schedule", "live_window", "live_season",
        "backtest_run", "backtest_rows", "backtest_coverage", "first_live", "data_updated"}
