# 階段 A 實作計畫：bdl_games 與 balldontlie 抓取

設計：`docs/superpowers/specs/2026-12-16-public-site-balldontlie-design.md` §1.2、§3。日期 2026-12-16。

## 範圍
**要做**：`bdl_games` schema、HTTP client、解析與寫入、daily／full／backfill、唯讀品質檢查、測試。
**不做**：特徵、模型、workflow、網站（階段 B～E）。

**會寫 DB 的動作，都要使用者當下同意，才在本機執行**：
- 建立 `bdl_games` 表
- backfill
- 第一次 daily

## 關鍵決定
1. **schema 獨立**：放在新檔 `jobs/bdl_schema.py`，提供 `ensure_bdl_schema(conn)`，**不併入** `jobs/schema.py` 的 `DDL`。
   原因：`ensure_schema` 在每次 `daily_nba` 都會執行。併進去的話，push 之後下一次排程就會在正式 DB 建表，等於沒經同意就改了正式 schema。獨立出來，只有執行 `ingest_bdl` 才會建表。
2. **HTTP client**：放在 `jobs/bdl_http.py`。
   - 金鑰只放 `Authorization` header。
   - 同一個 process 內，兩次請求至少間隔 12.5 秒（免費版每分鐘 5 次）。
   - 遇到 429 退避重試，最多 6 次後 raise。其他 HTTP 錯誤直接 raise，不吞掉。
   - 例外訊息裡不能出現金鑰。
3. **`load_bdl_key()`**：先讀環境變數 `BALLDONTLIE_API_KEY`，沒有再讀 `data_local/balldontlie.key`，都沒有就 `RuntimeError`（訊息不含值）。不改 `scripts/run_with_db.py`。
4. **解析是純函式**：`parse_game(raw) -> dict`，同時接受 API 的原始格式（`home_team.abbreviation`）和資料 repo 的精簡格式（`home`／`away`）。
5. **比賽階段表**：`jobs/config.py` 新增**模組層級常數**（不放進 `Config` dataclass，所以 `CONFIG_HASH` 不變；驗證時貼出 `python -m jobs.config` 改前改後的 hash）`BDL_SEASON_PHASES = {season: (regular_end, playoffs_start)}`，全部是美東日期。`playoffs_start` 可為 `None`（季後賽日期未公布），這時 `regular_end` 之後的比賽 raise，提醒更新。
   - `game_date_et ≤ regular_end` → `regular`；
   - `regular_end < d < playoffs_start` → `playin`；
   - `d ≥ playoffs_start` → `playoffs`；
   - 季節不在表內 → `ValueError`。
   - 2015-16、2016-17、2017-18、2018-19 沒有附加賽，`regular_end` 的隔天就是 `playoffs_start`。
   - 表中日期是公開的賽程事實，由執行者填入，再用 bdl 資料交叉檢查（見測試 T4）：每季最後一場例行賽、第一場附加賽、第一場季後賽。另外**只讀**地對照 `games_v2.season_type`，對照結果只出現在報告裡，不進程式。
5b. **NBA 盃冠軍賽**：`BDL_CUP_FINALS = {season: bdl_id}`（2023-24 起：8258317、17195500、20377171、25248214；最後一筆是 2026-12-11 BOS–SAS，已用新聞查證）。它被標成 `regular`，但 `is_cup_final=TRUE`，不計入戰績（階段 B 和網站的戰績要排除）。季節表裡有、這裡沒有的 2023-24 以後季節，在 12 月 20 日之後跑 daily 要警告。
6. **`score_suspect`**：完賽卻平手就設 TRUE，比分照存原始值。下游怎麼處理是階段 B 的事。
7. **`datetime` 空的完賽比賽**：已知 13 場寫成 `KNOWN_NULL_DATETIME`（bdl_id 集合），用 `date` 補。不在清單內的新案例在 daily 直接 raise，backfill 則列進報告。
8. **daily 的三種抓取**：
   - (a) `dates[]` 帶今天往前 3 天到往後 2 天（美東），1 次請求、cursor 分頁；
   - (b) 若 DB 內本季有 `game_date_et < 今天` 但不是 final 的比賽，就整季重抓；
   - (c) `--full`，或今天是美東週一，就整季重抓（約 13 頁，約 3 分鐘）。
   - (b)、(c) 同一次執行最多跑一次。
   - 本季由 `jobs/config.py` 的 `BDL_CURRENT_SEASON`（起始年 2026）決定。
9. **寫入**：`INSERT ... ON CONFLICT (bdl_id) DO UPDATE`，`fetched_at = now()`。一個 transaction 寫完再 commit。
10. **品質檢查**：`jobs/quality/bdl_checks.py`，只用 SELECT、不呼叫 `ensure_schema`，有自己的 CLI（`python -m jobs.quality.bdl_checks`）。**不接進** `jobs/quality/runner.py` 和 `baseline.json`，以免動到既有的品質流程。四項檢查：
    - Q1：已過美東日期但不是 final 的場數；
    - Q2：`score_suspect` 場數；
    - Q3：`postseason` 旗標與日期階段矛盾的場數（例行賽區間內卻 `postseason=True`）。要做這項，`bdl_games` 需要存 `postseason_flag` 欄位；
    - Q4：`max(fetched_at)` 距今幾小時。

## 資料表
```sql
CREATE TABLE IF NOT EXISTS public.bdl_games (
  bdl_id          INTEGER PRIMARY KEY,
  season          TEXT NOT NULL,          -- '2026-27' (bdl season = start year)
  season_type     TEXT NOT NULL,          -- regular | playin | playoffs (from BDL_SEASON_PHASES)
  game_date_et    DATE NOT NULL,          -- datetime -> America/New_York; date only if datetime is null
  tipoff_utc      TIMESTAMPTZ,            -- null when bdl has no datetime
  home_abbr       TEXT NOT NULL REFERENCES public.teams(team_abbr),
  away_abbr       TEXT NOT NULL REFERENCES public.teams(team_abbr),
  status          TEXT NOT NULL CHECK (status IN ('scheduled','live','final')),
  status_raw      TEXT,
  postseason_flag BOOLEAN,
  home_score      INTEGER,
  away_score      INTEGER,
  margin          INTEGER,
  score_suspect   BOOLEAN NOT NULL DEFAULT FALSE,
  is_cup_final    BOOLEAN NOT NULL DEFAULT FALSE,  -- NBA Cup final: tagged regular, not counted in standings
  fetched_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS bdl_games_season_date ON public.bdl_games (season, game_date_et);
```
（`teams.team_abbr` 見 `jobs/schema.py:27`。`teams` 表是我們自己的種子資料，不是 ESPN 資料。`SCHEMA_VERSION` 不變。）

## 檔案
| 檔案 | 內容 |
| :- | :- |
| `jobs/bdl_schema.py`（新） | `BDL_DDL`、`ensure_bdl_schema(conn)` |
| `jobs/bdl_http.py`（新） | `load_bdl_key`、`get_games(params)`、`iter_games(params)`（cursor）、節流與 429 |
| `jobs/ingest_bdl.py`（新） | `parse_game`、`season_label`、`season_type_for`、`upsert_games`、`daily`、`full`、`backfill`、CLI |
| `jobs/config.py` | `BDL_SEASON_PHASES`、`BDL_CURRENT_SEASON`（只新增，不改現有參數，不影響 `CONFIG_HASH`；實作時核對 hash 是否只從 CONFIG dataclass 算） |
| `jobs/quality/bdl_checks.py`（新） | Q1～Q4，CLI |
| `tests/fixtures/bdl/games_sample.json`（新） | 從資料 repo 挑出約 12 列真實資料：一般、延後、提前、`datetime` 空、OT 平手、未開賽、附加賽（旗標 True／False 各一）、季後賽 |
| `tests/test_ingest_bdl.py`（新） | 見下 |
| `tests/test_bdl_http.py`（新） | 見下 |
| `tests/test_quality_bdl.py`（新） | 見下 |

## 測試（先寫測試，再寫程式）
- **T1 `season_label`**：2015→`2015-16`，2026→`2026-27`，2099→`2099-00`。
- **T2 美東日期**：
  - 一般場次：`datetime` 00:00Z → 前一天的美東日期；
  - 延後：`date` 與 `datetime` 差 116 天時取 `datetime`；
  - `datetime` 空 → 用 `date`。
- **T3 `status`**：`"Final"`→final；`"2027-04-11T22:00:00Z"`→scheduled；`"3rd Qtr"`、`"Halftime"`→live；`status_raw` 保留原字串；非 final 的比分是 None。
- **T4 `season_type_for`**：
  - 三個階段的邊界日；未知季節 raise；`playoffs_start=None` 時 `regular_end` 之後 raise；
  - 用資料 repo 檔案（存在才跑，否則 skip）驗證：所有 `postseason=True` 的比賽都落在 playin／playoffs 區間；**逐季寫死**三個階段的場數，以 2026-12-16 從 `games_v2` 唯讀查到的數字為準（例行賽：2015～2018、2021、2022 季都是 1230；2019-20 為 1059（含泡泡排位賽）；2020-21 為 1080；2023-24 起為 1231（含盃賽冠軍賽）。附加賽：2019-20 為 1 場，2020-21 起每季 6 場）。
  - 盃賽冠軍賽 4 場的 `is_cup_final=TRUE`，其他全部 FALSE。
- **T5 `score_suspect`**：final 且平手 → TRUE，比分仍存。
- **T6 隊名**：未知縮寫 raise（走 `require_abbr`）。
- **T7 寫入 SQL**：以 fake conn 確認 `ON CONFLICT (bdl_id) DO UPDATE`；同一批跑兩次結果一樣；全部在同一個 transaction。
- **T8 `KNOWN_NULL_DATETIME`**：daily 遇到清單外的 null datetime final → raise；清單內 → 用 `date`。
- **T9 HTTP**（monkeypatch `requests`）：
  - header 帶金鑰、網址參數不帶；
  - 依 `next_cursor` 翻頁；
  - 429 重試後成功；
  - 連續 429 → raise；
  - 500 → raise；
  - 例外訊息不含金鑰字串；
  - 節流：兩次呼叫間的 sleep ≥ 12.5（monkeypatch time）。
- **T10 `load_bdl_key`**：環境變數優先；退回讀檔；兩者都沒有 → `RuntimeError`，且訊息不含路徑以外的內容。
- **T11 daily 的抓取組合**：今天的日期用 `ZoneInfo("America/New_York")` 計算。用 fake client 加 fake DB：
  - UTC 已經是週二、美東還是週一 → 算週一；
  - 休賽期，視窗內沒有比賽 → 正常結束、不 raise；
  - 視窗日期落在表裡沒有的季節 → 錯誤訊息要寫明「請更新 BDL_SEASON_PHASES」；
  - 有過期未完賽 → 整季重抓一次；
  - 週一 → 整季重抓；
  - 兩個條件同時成立 → 只重抓一次。
- **T12 `bdl_checks`**：四項查詢都是 SELECT，沒有 INSERT、UPDATE、DELETE；模組不含 `ensure_schema`（已有 `tests/test_quality_readonly.py` 掃整個 `jobs/quality`，確認會掃到新檔）。
- **T14 `CONFIG_HASH`**：新增常數前後的 `config_hash()` 相同（寫死目前的值）。
- **T13 `ensure_bdl_schema`**：DDL 字串只含 `CREATE TABLE IF NOT EXISTS`、`CREATE INDEX IF NOT EXISTS`，可以重複執行；`jobs/schema.py` 的 `DDL` 不含 `bdl_`（防止被併進每次都會跑的 ensure）。

## 完成條件與驗證
1. `python -m pytest tests -q` 全過，貼出輸出。
2. 只讀檢查：用新的 `parse_game` 跑一遍資料 repo 檔案，重現設計 §1.2 的數字（14,551 final、848 scheduled、4 suspect、13 null datetime、58＋8 個延期日期差），用的是正式程式，不是一次性腳本。
3. 停下來回報，問使用者三件事：(a) 建表；(b) backfill（預期寫入 15,399 列）；(c) 跑一次 daily。同意後執行，並跑 `bdl_checks` 貼出結果。
4. 不 push，除非使用者同意。

## 已知限制
- 視窗查詢用的是 bdl 的 `date`（原定日期）。延賽改期後，用新日期查不到這場，只能靠整季重抓（(b)、(c)）補上。
- `bdl_checks.py` 的程式碼、註解、docstring 都不能出現 `commit()`、`executemany`、`ensure_schema` 這些字（`tests/test_quality_readonly.py` 會掃）。
- 測試沿用 `tests/fakes.py`、`tests/quality_fakes.py` 的假連線與 `assert_select_only`。T7 要斷言整批寫入只 commit 一次。

## 風險
- `BDL_SEASON_PHASES` 若填錯，`season_type` 會錯。T4 用 `postseason` 旗標與場數交叉檢查。
- balldontlie 進行中比賽的 `status` 格式沒有觀察到。T3 的 live 分支是推測，進行中的資料第一次出現時要核對。
