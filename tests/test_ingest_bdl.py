"""balldontlie ingest (public flow): parsing rules, season phases, upsert and the daily plan."""
from __future__ import annotations

import datetime as dt
import gzip
import json
from collections import Counter
from pathlib import Path

import pytest

from jobs import config, ingest_bdl
from jobs.bdl_schema import BDL_DDL

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests" / "fixtures" / "bdl" / "games_sample.json").read_text())
DATA_FILE = ROOT / "data" / "balldontlie_games.jsonl.gz"


def parse(key):
    return ingest_bdl.parse_game(SAMPLE[key])


# ---- T1 season label ----
@pytest.mark.parametrize("y,label", [(2015, "2015-16"), (2026, "2026-27"), (2099, "2099-00")])
def test_season_label(y, label):
    assert ingest_bdl.season_label(y) == label


# ---- T2 ET date ----
def test_normal_game_et_date_from_datetime():
    r = parse("normal")                      # 2024-10-22T23:30Z -> 19:30 ET same day
    assert r["game_date_et"] == dt.date(2024, 10, 22)
    assert r["tipoff_utc"] == dt.datetime(2024, 10, 22, 23, 30, tzinfo=dt.timezone.utc)


def test_postponed_game_uses_datetime_not_original_date():
    r = parse("postponed_later")             # date 2021-01-18, played 2021-05-14
    assert r["game_date_et"] == dt.date(2021, 5, 14)


def test_late_tip_utc_after_midnight_is_previous_et_day():
    r = parse("moved_earlier")               # 2021-02-12T00:30Z -> 2021-02-11 19:30 ET
    assert r["game_date_et"] == dt.date(2021, 2, 11)


def test_null_datetime_falls_back_to_date():
    r = parse("null_datetime")
    assert r["game_date_et"] == dt.date(2020, 8, 25) and r["tipoff_utc"] is None
    assert r["null_datetime"] is True


# ---- T3 status ----
def test_status_final_and_scores():
    r = parse("normal")
    assert (r["status"], r["status_raw"]) == ("final", "Final")
    assert (r["home_score"], r["away_score"], r["margin"]) == (132, 109, 23)


def test_status_scheduled_has_no_scores():
    r = parse("scheduled")                   # bdl sends 0-0 for games not played yet
    assert r["status"] == "scheduled" and r["status_raw"].startswith("2026-12-17T")
    assert (r["home_score"], r["away_score"], r["margin"]) == (None, None, None)


@pytest.mark.parametrize("raw", ["3rd Qtr", "Halftime", "1st Qtr"])
def test_status_other_is_live(raw):
    g = dict(SAMPLE["normal"], status=raw)
    r = ingest_bdl.parse_game(g)
    assert r["status"] == "live" and r["status_raw"] == raw and r["margin"] is None


# ---- T4 season type ----
def test_season_type_boundaries():
    f = ingest_bdl.season_type_for
    assert f("2023-24", dt.date(2024, 4, 14)) == "regular"
    assert f("2023-24", dt.date(2024, 4, 16)) == "playin"
    assert f("2023-24", dt.date(2024, 4, 20)) == "playoffs"
    assert f("2015-16", dt.date(2016, 4, 16)) == "playoffs"


def test_season_type_unknown_season_raises_with_hint():
    with pytest.raises(ValueError, match="BDL_SEASON_PHASES"):
        ingest_bdl.season_type_for("2030-31", dt.date(2030, 11, 1))


def test_season_type_after_regular_end_with_unknown_playoffs_raises():
    assert ingest_bdl.season_type_for("2026-27", dt.date(2027, 4, 11)) == "regular"
    with pytest.raises(ValueError, match="BDL_SEASON_PHASES"):
        ingest_bdl.season_type_for("2026-27", dt.date(2027, 4, 14), {"2026-27": (dt.date(2027, 4, 11), None)})


def test_sample_season_types_and_cup_final():
    assert parse("playin_flag_true")["season_type"] == "playin"
    assert parse("playin_flag_false")["season_type"] == "playin"
    assert parse("playoffs")["season_type"] == "playoffs"
    cup = parse("cup_final")
    assert cup["season_type"] == "regular" and cup["is_cup_final"] is True
    assert parse("normal")["is_cup_final"] is False


# Counts read from games_v2 on 2026-12-16 (read-only): regular / playin / playoffs per season.
EXPECTED = {
    "2015-16": (1230, 0, 86), "2016-17": (1230, 0, 79), "2017-18": (1230, 0, 82),
    "2018-19": (1230, 0, 82), "2019-20": (1059, 1, 83), "2020-21": (1080, 6, 85),
    "2021-22": (1230, 6, 87), "2022-23": (1230, 6, 84), "2023-24": (1231, 6, 82),
    "2024-25": (1231, 6, 84), "2025-26": (1231, 6, 85),
}


@pytest.mark.skipif(not DATA_FILE.exists(), reason="data repo not cloned")
def test_full_file_phase_counts_flags_and_cup_finals():
    with gzip.open(DATA_FILE, "rt", encoding="utf-8") as f:
        raw = [json.loads(line) for line in f]
    rows = [ingest_bdl.parse_game(g) for g in raw]
    final = [r for r in rows if r["status"] == "final"]
    counts = Counter((r["season"], r["season_type"]) for r in final)
    for season, (reg, pin, po) in EXPECTED.items():
        assert (counts[(season, "regular")], counts[(season, "playin")], counts[(season, "playoffs")]) \
            == (reg, pin, po), season
    # every game bdl flags as postseason falls in play-in or playoffs
    assert all(r["season_type"] != "regular" for r in rows if r["postseason_flag"])
    assert sorted(r["bdl_id"] for r in rows if r["is_cup_final"]) == sorted(config.BDL_CUP_FINALS.values())
    # design §1.2 numbers, reproduced with the production parser
    assert len(final) == 14551 and sum(r["status"] == "scheduled" for r in rows) == 848
    assert sum(r["score_suspect"] for r in final) == 4
    assert {r["bdl_id"] for r in final if r["null_datetime"]} == set(config.BDL_KNOWN_NULL_DATETIME)


# ---- T5 / T6 ----
def test_tie_final_is_suspect_and_keeps_scores():
    r = parse("ot_tie")
    assert r["score_suspect"] is True and (r["home_score"], r["away_score"]) == (127, 127)
    assert parse("normal")["score_suspect"] is False


def test_unknown_team_abbreviation_raises():
    with pytest.raises(ValueError):
        ingest_bdl.parse_game(dict(SAMPLE["normal"], home="GS"))


def test_accepts_api_shape():
    g = dict(SAMPLE["normal"])
    home, away = g.pop("home"), g.pop("away")
    g["home_team"], g["visitor_team"] = {"abbreviation": home}, {"abbreviation": away}
    assert ingest_bdl.parse_game(g) == parse("normal")


# ---- T7 upsert ----
class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=None):
        self.conn.calls.append((sql, params))
        self.conn.last = sql

    def fetchone(self):
        return self.conn.fetchone_value

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeConn:
    def __init__(self, fetchone_value=(0,)):
        self.calls, self.commits, self.fetchone_value, self.last = [], 0, fetchone_value, ""

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


def test_upsert_is_on_conflict_update_and_one_commit():
    conn = FakeConn()
    rows = [parse("normal"), parse("ot_tie")]
    ingest_bdl.upsert_games(conn, rows)
    ingest_bdl.upsert_games(conn, rows)
    inserts = [s for s, _ in conn.calls if "INSERT INTO public.bdl_games" in s]
    assert len(inserts) == 4 and all("ON CONFLICT (bdl_id) DO UPDATE" in s for s in inserts)
    assert conn.commits == 2                 # one commit per batch


# ---- T8 / T11 daily plan ----
class FakeClient:
    def __init__(self, window_games=(), season_games=()):
        self.window_games, self.season_games, self.calls = list(window_games), list(season_games), []

    def iter_games(self, params):
        self.calls.append(params)
        return iter(self.season_games if "seasons[]" in params else self.window_games)


def run_daily(now_utc, *, stale=0, window=(), season=(), full=False):
    conn, client = FakeConn(fetchone_value=(stale,)), FakeClient(window, season)
    ingest_bdl.daily(client=client, conn=conn, now_utc=now_utc, full=full, ensure=lambda c: None)
    return client, conn


TUE_UTC = dt.datetime(2026, 12, 15, 3, 0, tzinfo=dt.timezone.utc)    # Mon 22:00 ET
WED = dt.datetime(2026, 12, 16, 18, 0, tzinfo=dt.timezone.utc)        # Wed ET


def test_monday_is_decided_in_et():
    client, _ = run_daily(TUE_UTC)
    assert sum("seasons[]" in p for p in client.calls) == 1


def test_window_dates_are_et_minus3_plus2():
    client, _ = run_daily(WED)
    assert client.calls[0]["dates[]"] == [
        "2026-12-13", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]
    assert all("seasons[]" not in p for p in client.calls)


def test_stale_games_trigger_one_season_refetch():
    client, _ = run_daily(TUE_UTC, stale=3)  # stale AND Monday: still one refetch
    assert sum("seasons[]" in p for p in client.calls) == 1
    client, _ = run_daily(WED, stale=2)
    assert [p.get("seasons[]") for p in client.calls if "seasons[]" in p] == [config.BDL_CURRENT_SEASON]


def test_offseason_window_with_no_games_is_fine():
    client, conn = run_daily(dt.datetime(2027, 8, 4, 18, 0, tzinfo=dt.timezone.utc))
    assert not any("INSERT INTO public.bdl_games" in s for s, _ in conn.calls)


def test_unknown_null_datetime_final_is_written_then_raises():
    bad = dict(SAMPLE["normal"], id=999999, datetime=None)
    client = FakeClient([bad])
    conn = FakeConn()
    with pytest.raises(RuntimeError, match="999999"):
        ingest_bdl.daily(client=client, conn=conn, now_utc=WED, ensure=lambda c: None)
    assert any("INSERT INTO public.bdl_games" in s for s, _ in conn.calls)


def test_known_null_datetime_is_accepted():
    client = FakeClient([SAMPLE["null_datetime"]])
    ingest_bdl.daily(client=client, conn=FakeConn(), now_utc=WED, ensure=lambda c: None)


# ---- T13 / T14 ----
def test_bdl_ddl_is_rerunnable_and_kept_out_of_the_shared_schema():
    from jobs import schema
    stmts = [s.strip() for s in BDL_DDL.split(";") if s.strip()]
    assert stmts and all(s.startswith(("CREATE TABLE IF NOT EXISTS", "CREATE INDEX IF NOT EXISTS"))
                         for s in stmts)
    assert "bdl_" not in schema.DDL and "bdl_" not in schema.MIGRATIONS and "bdl_" not in schema.VIEWS


def test_config_hash_unchanged_by_public_constants():
    assert config.CONFIG_HASH == "00c53d1984b2"
