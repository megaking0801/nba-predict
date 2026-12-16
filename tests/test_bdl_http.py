"""balldontlie HTTP client: key handling, auth header, paging, throttle and errors."""
from __future__ import annotations

import pytest

from jobs import bdl_http

KEY = "test-key-0000"


class Resp:
    def __init__(self, status, payload=None):
        self.status_code, self._payload = status, payload or {}

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def get(self, url, headers=None, params=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "params": params})
        return self.responses.pop(0)


def client(responses):
    sleeps = []
    c = bdl_http.Client(KEY, session=FakeSession(responses), sleep=sleeps.append, clock=lambda: 0.0)
    return c, sleeps


def test_key_goes_in_header_not_params():
    c, _ = client([Resp(200, {"data": [], "meta": {}})])
    list(c.iter_games({"dates[]": ["2026-12-16"]}))
    call = c.session.calls[0]
    assert call["headers"] == {"Authorization": KEY}
    assert KEY not in str(call["params"]) and KEY not in call["url"]
    assert call["params"]["per_page"] == 100


def test_follows_next_cursor():
    c, _ = client([Resp(200, {"data": [{"id": 1}], "meta": {"next_cursor": 7}}),
                   Resp(200, {"data": [{"id": 2}], "meta": {}})])
    assert [g["id"] for g in c.iter_games({"seasons[]": 2026})] == [1, 2]
    assert c.session.calls[1]["params"]["cursor"] == 7


def test_throttle_waits_between_requests():
    c, sleeps = client([Resp(200, {"data": [], "meta": {"next_cursor": 1}}),
                        Resp(200, {"data": [], "meta": {}})])
    list(c.iter_games({}))
    assert sleeps and all(s >= bdl_http.MIN_INTERVAL for s in sleeps)


def test_429_retries_then_succeeds():
    c, sleeps = client([Resp(429), Resp(200, {"data": [{"id": 1}], "meta": {}})])
    assert [g["id"] for g in c.iter_games({})] == [1]
    assert any(s >= 60 for s in sleeps)


def test_repeated_429_raises_without_key():
    c, _ = client([Resp(429)] * bdl_http.MAX_429)
    with pytest.raises(bdl_http.BdlError) as e:
        list(c.iter_games({}))
    assert KEY not in str(e.value)


def test_server_error_raises_without_key():
    c, _ = client([Resp(500)])
    with pytest.raises(bdl_http.BdlError, match="500") as e:
        list(c.iter_games({}))
    assert KEY not in str(e.value)


def test_load_key_prefers_env(tmp_path):
    f = tmp_path / "k"
    f.write_text("from-file\n")
    assert bdl_http.load_bdl_key(env={"BALLDONTLIE_API_KEY": " from-env "}, path=f) == "from-env"
    assert bdl_http.load_bdl_key(env={}, path=f) == "from-file"


def test_load_key_missing_raises(tmp_path):
    with pytest.raises(RuntimeError, match="BALLDONTLIE_API_KEY"):
        bdl_http.load_bdl_key(env={}, path=tmp_path / "missing")
