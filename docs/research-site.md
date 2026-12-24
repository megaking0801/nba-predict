# 研究站規則與架構（已停止開發）

**2026-12-25 使用者決定：研究站不再開發。** 這份文件是從 `CLAUDE.md` 搬過來的，條文照原文，改過的地方都有標明。要動研究站，或動 `jobs/` 裡兩站共用的檔案（`features.py`、`ratings.py`、`model.py`、`config.py`、`teams.py`、`evaluate.py`）之前，先讀完這份。

- 每日排程 `daily_nba.yml` 照跑，不用管它。
- 它第一次亮紅燈時（包含資料品質檢查那一步）不要修。先告訴使用者，當下取得同意後再停用：`gh workflow disable daily_nba.yml`。
- 停用的代價有兩個。盤口與傷兵的歷史紀錄會中斷，之後補不回來。另外 `jobs/g1b_check.py` 要讀研究站的 `games_v2`，ESPN 資料落後超過 `SC_FRESH_DAYS`（8 天）就會報錯而且不寫入，公開站的 `margin_sc` 模型就不能換新版本；已經啟用的版本會照常預測。
- 停用之後，下一次 push 到 `main` 要再用 `gh workflow list --all` 看一次，因為 2026-10-24 那次 push 曾讓它自動恢復。
- 密鑰、寫正式 DB、push、依賴版本、gate 門檻、時間格式、抓取資料存放的規則兩站共用，寫在 `CLAUDE.md`，這裡不重複。

## 是什麼
- **研究站**（Streamlit＋舊靜態站）：ESPN 資料，模型預測主客場分差，再換算成勝率、讓分過盤機率與大小分估計。

## 指令
```bash
streamlit run auto_nba_predict.py    # 啟動網站，需 DATABASE_URL 或 SUPABASE_* 環境變數，或 .streamlit/secrets.toml
python -m jobs.config                # 印出全部參數與 CONFIG_HASH
python -m jobs.evaluate              # walk-forward 評估 + ATS 回測（只讀，但需要 DB 連線）
python -m jobs.diagnose              # DB 狀態體檢（只讀，需要 DB 連線）
python -m webui.build_site --out site  # 從 DB 產生靜態網站到 site/（只讀連線，需要 DB 連線；site/ 不提交）
python scripts/preview_site.py         # 不用 DB，用 tests/fakes 的假資料產生靜態站預覽（淺色、強制深色）到 data_local/site-preview/
python -m jobs.feature_ablation --experiment data_scope|context|four_factor  # 特徵／資料範圍的配對 walk-forward 比較（只讀連線，需要 DB 連線）
python -m jobs.market_layer --report baseline|clv|residual  # P5.0：盤口本身的基準與預測當下線對收盤線的差（只讀連線，需要 DB 連線）
python -m jobs.referee_persistence --out docs/handoff/c3-referee-persistence.json  # C3 第一步：裁判對總分殘差的分半持續性（只讀連線，需要 DB 連線）
python -m jobs.playbook fetch|moneyline|totals  # 玩法搜尋（只讀 DB、只 GET ESPN；抓下來的賠率存 data/moneylines.jsonl.gz，在資料 repo 提交）
python -m jobs.market_bias --out docs/handoff/market-bias-c1.json  # C1：盤口在事前登記的子集合上有沒有固定偏差（只讀連線，需要 DB 連線）
python -m jobs.family_search --out docs/handoff/family-search.json  # 事前登記的特徵族群搜尋（目標＝對盤口殘差；BH 篩選、Bonferroni 驗證、雜訊族群作廢規則；只讀連線）
python -m jobs.quality --all           # 資料品質檢查（只讀連線，需要 DB 連線）；--since 7d 只看基準線之後的新資料；--verify-flags 驗證旗標 SQL
```
研究站會寫入 DB 的 job（`schema`、`ingest_*`、`backfill`、`settle`、`snapshot_*`、`predict_daily`、`predict_history`、`train`、`calibrate`、`run_daily`）
平常由 GitHub Actions `daily_nba.yml` 排程執行，不在本機跑。

## 架構
- `auto_nba_predict.py`：Streamlit 前端外殼，只讀 DB（`v_app_board` 等），不在前端跑模型。渲染與 SQL 已抽到 `webui/`。
- `webui/`：`render.py`（純 HTML 渲染，不 import streamlit、不查 DB）、`queries.py`（只含 SELECT）、`build_site.py`（產生靜態站）。
  靜態站由 `.github/workflows/site.yml` 部署到 GitHub Pages（`daily_nba` 完成後、手動、或 `webui/**` 等路徑變動時觸發）。
- `jobs/`：v2 流程，資料只走 ESPN。`ingest_espn.py`（比賽、box score、盤口；scoreboard 抓失敗過半會 raise）、`snapshot_injuries.py`（傷兵）、`snapshot_rosters.py`（名單；隊伍 id 每次從 ESPN `/teams` 取）
  → `features.py`（`FeatureBuilder`）→ `train.py` / `calibrate.py` / `evaluate.py` → `predict_daily.py`（用 `picks.py` 決定出手）→ `settle.py`。
- `jobs/quality/`：只讀的資料品質檢查（A 場次、B box score、C 先發與裁判、D 出手桶、E 盤口）、每場品質旗標 `game_quality()`、已知問題基準線 `baseline.json`。
  設計見 `docs/superpowers/specs/2026-10-25-p3-data-quality-design.md`。P4／P5 篩選資料用 `game_quality()` 的 `usable_*` 旗標。
- 所有參數集中在 `jobs/config.py`；每個模型版本與預測都記錄 `CONFIG_HASH`。
- DDL 在 `jobs/schema.py`。表：`games_v2`（含 `neutral_site`）、`team_game_stats`、`player_game_stats`（只含有上場的球員，沒有 DNP 列）、`market_lines`（含 `price_point`／`total_price_point`，標示讓分與總分各取自 close／current／open）、`injury_snapshots`、`predictions`、`model_registry_v2`。
  P2 新表：`player_game_status`（box score 列出的每位球員：先發、DNP 與原因、驅逐）、`game_officials`、`team_shot_buckets`（每隊每場的投籃距離桶，罰球不計；P4 自行重新分組）。
  `neutral_site` 來自 scoreboard，**抓不到 2020 泡泡賽**（實測為 False），P4 要用日期區間標記泡泡。
  `ingest_espn` 的 `daily()`／`backfill()` 會先 `ensure_schema`，因為 `run_daily` 在 ESPN 抓取前不會呼叫它。
  view：`v_latest_lines`、`v_closing_lines`、`v_app_board`。
- 排程：07:00 UTC（台北 15:00）`run_daily` 全流程，是當天的正式預測（GitHub 排程實測會晚 3～4 小時才開跑，所以提早設，實際落在台北約 18:30～19:00，趕在使用者晚上 9 點看網站之前）；22:30、00:30、02:00 UTC 跑 `run_daily --close`（只抓開賽前 150 分鐘內比賽的盤口與傷兵，**不預測**）；週一 12:00 UTC 重新訓練與 keepalive。07:00 UTC 的 `run_daily` 之後（原文寫 10:30，排程後來改了）另有獨立的 step `v2 quality (read-only data checks)`（`jobs.quality --since 7d --fail-on warn --ignore-types preseason`，`!cancelled()`）：有新問題會讓 CI 變紅，與資料抓取的紅燈分開；要消掉已確認的新問題，修資料或重跑 `--all --write-baseline`（`as_of_date` 往後移）。手動 `v2_quality` 跑完整檢查。
- 傷兵與名單歷史：`injury_reports`（每次抓取 append，含 ESPN 的 `reported_at`）、`roster_snapshots`（每隊每個 ET 日一份）；舊表 `injury_snapshots` 照寫，`predict_daily` 讀它。
- workflow 設 `PAPER_MODE=1`：模型證明贏得了市場（P5）之前，預測一律記為 paper。
- `track_record()` 每場只算一次（`DISTINCT ON`，優先取開賽前最後一筆；是偏好不是過濾，回填的歷史預測才不會歸零）。
- 模型通過 `evaluate.py` 的 gates 才會啟用；訓練列數低於 `MIN_TRAIN_ROWS` 時不訓練。
  品質 gates 沒過時 `jobs.train` 以代碼 3 結束，`daily_nba.yml` 只顯示警告並跳過 `calibrate`（它一執行就會啟用新校準器，不看警示）；缺隊伍資料或程式出錯是代碼 1，會亮紅燈。

## 不能違反的規則
**特徵與模型**
- 特徵一律「先 `emit`、再 `update`」（`jobs/features.py`）。新特徵必須通過 `tests/test_features_point_in_time.py` 的無洩漏 golden test。
- 隊名只能走 `jobs/teams.py` 的 `normalize_espn_abbr` / `require_abbr`。未知縮寫要報錯，不准默默補零（舊系統曾讓 6 隊特徵歸零）。
- 校準與驗證只能用時間順序切分，不准用隨機 KFold。
- 參數只改 `jobs/config.py`；改特徵清單要升 `FEATURE_SET` / `FEATURE_SET_TOTAL`。
- 不要用最終模型回填歷史預測再當戰績（in-sample）。可信的數字是 walk-forward，`predict_history.py` 是正確做法。
- 大小分方向命中率約 48%（walk-forward；實際數字看 `total_model` 的 metrics，可能已變）。App 以「模型估總分」為主並附警語，不要做成有信心的大小方向下注。
- `train_cal`（舊校準）是刻意從 workflow 移除的，不要加回去。

**資料與 DB**
- schema 變更只做可重複執行、只新增的 migration（`ADD COLUMN IF NOT EXISTS`）。`v_app_board` 的新欄位只能加在最後，`CREATE OR REPLACE VIEW` 不能重排欄位。
- `market_lines`、`predictions` 設計上是 append-only。除了 `predict_history.py` 與 `ingest_espn --odds --force-rebuild` 這兩個既有的重建流程，不要刪改歷史列。`--odds` 預設拒絕執行，加 `--force-rebuild` 也只刪回填列（`captured_at` 等於開賽時間），不會動即時盤口快照；一般補盤口用 `backfill_odds_missing`（只補缺的，不刪）。
- `jobs/quality` 全模組只准 SELECT、不寫 DB、不呼叫 `ensure_schema`（有測試掃描）；基準線（`jobs/quality/baseline.json`）只能由對正式 DB 實際執行檢查產生，修改必須在 commit 訊息說明原因，不為了讓檢查變綠而放寬門檻。
- `webui/queries.py` 只准 SELECT；`webui/render.py` 不 import streamlit，DB 來的文字一律經 `esc()`。`build_site` 連線必須 `readonly`。
- Streamlit 頁面輸出由 `tests/test_streamlit_golden.py` 的整頁 golden 鎖住；改渲染時 golden 不可因搬動而變，要改就是刻意的行為變更並說明。
- `jobs/playbook.py` 看副檔名讀寫 gzip，可續跑。
- 研究站的新資料來源用 ESPN。stats.nba.com 會擋 GitHub runner 與非美國 IP。

## 完成前驗證
| 改了什麼 | 要做什麼 |
| :- | :- |
| 特徵、模型、gates、picks、`config.py` | 另外跑 `python -m jobs.evaluate`，貼出改前改後的 MAE / Brier |
| Streamlit 前端 | 啟動 Streamlit 確認能載入；沒有 DB 連線就明說「未驗證」 |

- `calibrate`、`predict_daily`、`ingest_games`、`ingest_stats` 沒有直接測試，動到要自己多一道檢查。

## 已知待釐清（不要擅自改）
以下是 2026-10 的狀態，之後沒有逐條更新。2026-12-25 用 `gh workflow list` 看過，`daily_nba` 仍是 active。
- `daily_nba` 已於 2026-10-24 恢復 active（push 到 `main` 時自動恢復）；新表與 2026-27 的比賽已寫進正式 DB。P2 逐季回補做到一半暫停，進度與恢復步驟見 `docs/handoff/2026-10-23-roadmap.md`「P2 回補進度」。
- `daily_nba.yml` 的 `keepalive` job 每週用 API 重新啟用 workflow，但「重新啟用能重置 60 天計時」**官方文件沒有說明（未驗證）**；合併後約 50 天人工跑 `gh workflow list` 確認仍為 active。網站的過期提示是停擺的警報。
- `snapshot_lines.py` 的 Odds API 只抓 `spreads`，大小分盤口目前只靠 ESPN。
- Legacy 流程仍在（P1 起 `preload` 不再排程，只剩手動 `workflow_dispatch`）：`public.games`、`cache_nba`、`sync_daily`、`settle_daily`、`train_base_model`、`train_calibrator`、
  `rebuild_features_from_boxscore`、`fill_b2b_nulls`、`preload_nba_data`、`export_legacy_csv`。不要擴充；要移除前先確認。
