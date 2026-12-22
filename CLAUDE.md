# NBA 勝負預測

球迷向的 NBA 預測網站，資料放 Supabase Postgres。目前有兩套互相隔離的流程：
- **公開站**「NBA勝負預報」https://predict.allcorrectlearn.com ：主要產品。只用 balldontlie 免費方案，只預測勝負，不碰盤口與傷兵。
- **研究站**（Streamlit＋舊靜態站）：ESPN 資料，模型預測主客場分差，再換算成勝率、讓分過盤機率與大小分估計。
定位是數據預測與娛樂，**不是投注建議**。高命中率不等於能獲利，介面與文案要維持這個誠實立場。

<!-- 維護筆記：本檔目標 200 行內，只放「讀程式碼猜不到」的內容。改完用 /doctor prompt-audit 檢查矛盾與過期內容。 -->

## 指令
兩個 repo：程式 https://github.com/megaking0801/nba-predict （public）；資料 https://github.com/megaking0801/nba-predict-data （private，clone 在 `data/`，本 repo 的 `.gitignore` 擋住）。
新環境先 `gh auth login`，clone 程式 repo 後跑 `scripts/setup.sh`（自動 clone／更新資料 repo、建 venv、裝依賴、問一次 `DATABASE_URL`）；之後用 `scripts/run.sh <模組> [參數]` 帶著 secrets 跑只讀 job。接手流程見 `docs/handoff/` 最新的檔案。
```bash
python -m pytest tests -q            # 測試，約 45 秒（第一次約 3 分鐘），需在 repo 根目錄執行
streamlit run auto_nba_predict.py    # 啟動網站，需 DATABASE_URL 或 SUPABASE_* 環境變數，或 .streamlit/secrets.toml
python -m jobs.config                # 印出全部參數與 CONFIG_HASH
python -m jobs.evaluate              # walk-forward 評估 + ATS 回測（只讀，但需要 DB 連線）
python -m jobs.diagnose              # DB 狀態體檢（只讀，需要 DB 連線）
python -m webui.build_site --out site  # 從 DB 產生靜態網站到 site/（只讀連線，需要 DB 連線；site/ 不提交）
python -m webui.public.build --out site_public  # 從 DB 產生公開站（只讀連線，需要 DB 連線；site_public/ 不提交）
python scripts/preview_public_site.py  # 不用 DB，用假資料產生公開站預覽到 data_local/site-public-preview/
python scripts/preview_site.py         # 不用 DB，用 tests/fakes 的假資料產生靜態站預覽（淺色、強制深色）到 data_local/site-preview/
python -m jobs.feature_ablation --experiment data_scope|context|four_factor  # 特徵／資料範圍的配對 walk-forward 比較（只讀連線，需要 DB 連線）
python -m jobs.market_layer --report baseline|clv|residual  # P5.0：盤口本身的基準與預測當下線對收盤線的差（只讀連線，需要 DB 連線）
python -m jobs.referee_persistence --out docs/handoff/c3-referee-persistence.json  # C3 第一步：裁判對總分殘差的分半持續性（只讀連線，需要 DB 連線）
python -m jobs.playbook fetch|moneyline|totals  # 玩法搜尋（只讀 DB、只 GET ESPN；抓下來的賠率存 data/moneylines.jsonl.gz，在資料 repo 提交）
python -m jobs.market_bias --out docs/handoff/market-bias-c1.json  # C1：盤口在事前登記的子集合上有沒有固定偏差（只讀連線，需要 DB 連線）
python -m jobs.family_search --out docs/handoff/family-search.json  # 事前登記的特徵族群搜尋（目標＝對盤口殘差；BH 篩選、Bonferroni 驗證、雜訊族群作廢規則；只讀連線）
python -m jobs.quality --all           # 資料品質檢查（只讀連線，需要 DB 連線）；--since 7d 只看基準線之後的新資料；--verify-flags 驗證旗標 SQL
```
公開站會寫入 DB 的 job（`run_public`、`ingest_bdl`、`predict_bdl`、`settle_bdl`、`train_sc`、`g1b_check`）由 `public_daily.yml`、`public_weekly.yml` 執行，同樣不在本機跑；`backtest_bdl`（重建回測表）與 `sc_confirm --confirm`（不可逆）也會寫入，只在使用者同意時手動跑；`train_sc --dry-run` 與 `g1b_check --dry-run` 不寫入。
研究站會寫入 DB 的 job（`schema`、`ingest_*`、`backfill`、`settle`、`snapshot_*`、`predict_daily`、`predict_history`、`train`、`calibrate`、`run_daily`）
平常由 GitHub Actions `daily_nba.yml` 排程執行，不在本機跑。

## 架構：公開站
細節、排程、設計規則見 `docs/handoff/2026-12-18-public-site.md`。
- `jobs/run_public.py`：`ingest_bdl` → `settle_bdl` → `predict_bdl`。模型由 `train_sc` 訓練，特徵在 `score_features.py`，DDL 在 `bdl_schema.py`（刻意不放進 `jobs/schema.py`）。只碰 `public.bdl_*`。
- `webui/public/`：`queries.py`（唯一的 SQL）→ `pages.py` 等頁面模組 → `build.py`。不准 import 研究站的程式，由 `tests/test_public_isolation.py` 檢查。
- `site_public.yml`：建置並部署到 Cloudflare Pages；部署到 main 後用 IndexNow 通知 Bing 有變動的網址（`scripts/indexnow_payload.py` 比對線上 `/indexnow-state.json` 的頁面雜湊；失敗只警告，不擋部署）。`site.INDEXNOW_KEY` 本來就是公開的，不是密鑰。
- Cloudflare 會擋 Python `urllib` 預設的 User-Agent（403），程式抓自己的網站要自訂。

## 架構：研究站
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
- 排程：07:00 UTC（台北 15:00）`run_daily` 全流程，是當天的正式預測（GitHub 排程實測會晚 3～4 小時才開跑，所以提早設，實際落在台北約 18:30～19:00，趕在使用者晚上 9 點看網站之前）；22:30、00:30、02:00 UTC 跑 `run_daily --close`（只抓開賽前 150 分鐘內比賽的盤口與傷兵，**不預測**）；週一 12:00 UTC 重新訓練與 keepalive。10:30 UTC 的 `run_daily` 之後另有獨立的 step `v2 quality (read-only data checks)`（`jobs.quality --since 7d --fail-on warn --ignore-types preseason`，`!cancelled()`）：有新問題會讓 CI 變紅，與資料抓取的紅燈分開；要消掉已確認的新問題，修資料或重跑 `--all --write-baseline`（`as_of_date` 往後移）。手動 `v2_quality` 跑完整檢查。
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
- 不為了通過 gate 而放寬門檻。要放寬，先報告原因與 `evaluate` 改前改後的數字。
- 不要用最終模型回填歷史預測再當戰績（in-sample）。可信的數字是 walk-forward，`predict_history.py` 是正確做法。
- 大小分方向命中率約 48%（walk-forward；實際數字看 `total_model` 的 metrics，可能已變）。App 以「模型估總分」為主並附警語，不要做成有信心的大小方向下注。
- `train_cal`（舊校準）是刻意從 workflow 移除的，不要加回去。

**資料與 DB**
- 時間：DB 存 UTC；比賽日用 ET；台北時間只出現在 App 顯示層。
- schema 變更只做可重複執行、只新增的 migration（`ADD COLUMN IF NOT EXISTS`）。`v_app_board` 的新欄位只能加在最後，`CREATE OR REPLACE VIEW` 不能重排欄位。
- `market_lines`、`predictions` 設計上是 append-only。除了 `predict_history.py` 與 `ingest_espn --odds --force-rebuild` 這兩個既有的重建流程，不要刪改歷史列。`--odds` 預設拒絕執行，加 `--force-rebuild` 也只刪回填列（`captured_at` 等於開賽時間），不會動即時盤口快照；一般補盤口用 `backfill_odds_missing`（只補缺的，不刪）。
- `jobs/quality` 全模組只准 SELECT、不寫 DB、不呼叫 `ensure_schema`（有測試掃描）；基準線（`jobs/quality/baseline.json`）只能由對正式 DB 實際執行檢查產生，修改必須在 commit 訊息說明原因，不為了讓檢查變綠而放寬門檻。
- `webui/queries.py` 只准 SELECT；`webui/render.py` 不 import streamlit，DB 來的文字一律經 `esc()`。`build_site` 連線必須 `readonly`。
- Streamlit 頁面輸出由 `tests/test_streamlit_golden.py` 的整頁 golden 鎖住；改渲染時 golden 不可因搬動而變，要改就是刻意的行為變更並說明。
- 抓取成本高（要連網路或花時間）的衍生資料，存成 `.gz` 放 `data/`，在**資料 repo**（`data/` 本身是 nba-predict-data 的 clone）commit 並 push，不放 `data_local/`、不進程式 repo（程式 repo 是 public）。
  換電腦 `setup.sh` 會自動帶下來，不用重抓。`jobs/playbook.py` 看副檔名讀寫 gzip，可續跑。單檔壓縮後超過約 10 MB 先問使用者。`data_local/` 只放暫存或含密鑰的東西。
- 研究站的新資料來源用 ESPN；公開站只用 balldontlie 免費方案，不加要付費的來源。stats.nba.com 會擋 GitHub runner 與非美國 IP。

**安全與營運**
- 不讀、不印、不 commit `.streamlit/secrets.toml`（已在 `.gitignore` 與 `settings.json` 的 deny）。
- 未經同意，不跑會寫入 DB 的 job、不手動觸發 workflow_dispatch、不 push、不 force push、不 merge。所有環境共用同一個正式 Supabase。
- 新依賴必須能在 Streamlit Cloud 建置（`lxml` 曾因此被移除，見 commit 64231f3）。`requirements.txt` 版本維持固定。

## 工作流程
- 不使用 plan mode（使用者 2026-10-26 明確指示：不要讓支線為了核准計畫停下來等他）。動到特徵、模型、schema、gates、picks 之前，改為：先寫設計與實作計畫，經主線與支線互相審過再實作。寫正式 DB、push／合併 main、啟用或觸發 workflow 仍須使用者當下同意。
- 交接要能換電腦接手：收工前把 handoff 寫好，程式 repo 與資料 repo 都 commit 並 push（push 仍須使用者同意），並在乾淨的 clone 裡跑過 `scripts/setup.sh` 確認可用；沒 push 就不算交接。
- 修根因，不要壓掉錯誤訊息。
- 對話被壓縮時保留：已修改的檔案清單、測試指令、尚未解決的問題。
- 回覆用繁體中文；程式碼、識別字、commit 訊息用英文。

## 完成前驗證
先驗證再回報。貼出實際執行的指令與輸出，不要只說「應該可以」。

| 改了什麼 | 要做什麼 |
| :- | :- |
| 任何 `.py` | `python -m pytest tests -q` |
| 特徵、模型、gates、picks、`config.py` | 另外跑 `python -m jobs.evaluate`，貼出改前改後的 MAE / Brier |
| 前端 | 啟動 Streamlit 確認能載入；沒有 DB 連線就明說「未驗證」 |
| schema / SQL | 說明是否可重複執行；沒有真的跑過就明說「未驗證」 |

- 引用的數字、行號、檔名，回頭對照原始碼再說。
- 現有測試只涵蓋機率數學、特徵無洩漏、回測記帳。`calibrate`、`ingest_*`、`predict_daily`、前端沒有測試，動到要自己多一道檢查。
- 測試失敗就照實貼出輸出，不要說成功。沒驗證的部分直接寫「未驗證」。
- `.claude/hooks/pytest_gate.py` 是 Stop hook：有 `.py` 變更時自動跑 pytest，失敗會擋一次結束。

## 子代理與模型分工
- 預設在主對話做。只有符合下列情況才開子代理：要讀很多檔案的唯讀調查、會產生大量輸出（log、測試）、可平行的獨立工作、需要全新視角的審查。
  小修改、需要來回討論的事不要開，子代理冷啟動而且吃同一份用量。
- 專案子代理在 `.claude/agents/`：
  - `explorer`（haiku）：找定義與用法、摘要 log 與 Actions 輸出。唯讀。
  - `builder`（sonnet）：一般修改，如 UI、單一模組、補測試、文件。
  - `reviewer`（opus）：審查 diff。動到模型、統計、洩漏、校準、gates，或跨檔重構、原因不明的除錯，都交給它。唯讀。
- 開子代理時，在 prompt 裡重述關鍵規則；內建的 Explore 與 Plan 不會載入本檔。

## Git
- 未經同意不 push。commit 訊息用英文，簡短說明做了什麼與原因。
- 不要改動已被追蹤的 `tests/__pycache__/*.pyc`（待清理）。

## 已知待釐清（不要擅自改）
- `daily_nba` 已於 2026-10-24 恢復 active（push 到 `main` 時自動恢復）；新表與 2026-27 的比賽已寫進正式 DB。P2 逐季回補做到一半暫停，進度與恢復步驟見 `docs/handoff/2026-10-23-roadmap.md`「P2 回補進度」。
- `daily_nba.yml` 的 `keepalive` job 每週用 API 重新啟用 workflow，但「重新啟用能重置 60 天計時」**官方文件沒有說明（未驗證）**；合併後約 50 天人工跑 `gh workflow list` 確認仍為 active。網站的過期提示是停擺的警報。
- `snapshot_lines.py` 的 Odds API 只抓 `spreads`，大小分盤口目前只靠 ESPN。
- Legacy 流程仍在（P1 起 `preload` 不再排程，只剩手動 `workflow_dispatch`）：`public.games`、`cache_nba`、`sync_daily`、`settle_daily`、`train_base_model`、`train_calibrator`、
  `rebuild_features_from_boxscore`、`fill_b2b_nulls`、`preload_nba_data`、`export_legacy_csv`。不要擴充；要移除前先確認。
