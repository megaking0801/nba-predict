# 階段 C 實作計畫（r2）：`margin_sc` 訓練、確認段一次、預測、結算、回測

設計：`docs/superpowers/specs/2026-12-16-public-site-balldontlie-design.md` §2、§4、§6、§9。日期 2026-12-16。前置：階段 B 結果 `docs/handoff/stage-b-sc1.json`（sc1 = 6 特徵，pd 對被否決）、階段 A 的 `bdl_games`。
本文件只是計畫，實作前先經主線與支線互審。不動 fs1、`Config` 欄位、`CONFIG_HASH`（現值 `00c53d1984b2`）。所有寫正式 DB 的動作需使用者當下同意（§6）。
r2 已納入紅隊審查與使用者 2026-12-16 的決定（Q1 每週比 G1b、確認段失敗退路、Q2/Q4/Q6/Q7/Q8 照案、paper 維持）。

## 0. 已查到的現況
- `model_registry_v2` 取用一律帶 `model_name`，不會誤取；但 `save_model` 把 `feature_set` 寫死 `CONFIG.FEATURE_SET`（`model.py:234`），且不是 `bdl_*` 表。使用者已同意改用新表 `bdl_model_registry`（偏離設計 §2.5 字面，要回頭修設計文字）。
- `train.py main()`、`check_gates()`（`evaluate.py:267`）、升級保護（`train.py:205`）都寫死 fs1 與 cover Brier：不改，另寫 sc 版本。
- `walk_forward()` 是純函式（`evaluate.py:41`），只含 eligible 列；`evaluate.py:17-22` 在模組層 import `jobs.features.load_bundles`、`jobs.picks`（含 ESPN SQL 的函式）。公開模組 import `evaluate` 會「傳遞性」載入它們，但不會執行其中的 SQL；隔離測試因此不能用「模組不得載入某名稱」，改用 §5 的執行期 SQL 記錄（見 `test_public_entrypoints_execute_only_bdl_sql`）。
- `features.py:450-451` 的 `dates.append` 不看順序，`_rest_days` 用 `dates[-1]`（`features.py:200-204`）：餵入順序錯，休息天數就錯。
- `score_features.LOAD_SQL`（`score_features.py:92-98`）只取 `status='final'`，沒有 `tipoff_utc`、`status`：預測不能用它載待預測比賽。
- `ensure_bdl_schema` 每次 `ingest_bdl.daily` 都會跑（`ingest_bdl.py:133-134`），所以 DDL 必須便宜、只新增、不含 DROP。
- 本機不是 git repo：程式版本紀錄用檔案 sha256。

## 1. 設計決定

### 1.1 G1b 每週重算（研究側算、公開側只讀 `bdl_gate_checks`）
- 新研究側 job `jobs/g1b_check.py`（可讀 ESPN／fs1；**不屬公開模組**，不在 SQL 白名單內）。流程：
  1. 建 sc1 表（bdl）與 fs1 表（ESPN `build_feature_table(load_bundles)`），兩者都先經 `cut_for_state`（§2 護欄：確認段跑完前截到 2024-25）。
  2. 各自 `walk_forward(alpha=10)`，用（美東日期、主隊、客隊）配對（沿用階段 B `pair_reference` 的斷言與未配對原因統計）。
  3. 配對 ΔMAE（sc − fs1）與 99% 區塊 bootstrap（`reps=2000, seed=0, block_days=14`，同階段 B）。
  4. 寫入一列到 `bdl_gate_checks`（只 INSERT，append-only）。
- `bdl_gate_checks` 欄位：`check_id` IDENTITY PK、`run_at`、`sc_config_hash`（= `SC_CONFIG_HASH`）、`fs1_model_version`（研究側讀 `model_registry_v2` active 的 `margin_model`）、`fs1_config_hash`、`through_date`（配對集最大日期）、`bdl_max_final_date`、`espn_max_final_date`、`n_paired`、`mean`、`lo`、`hi`、`threshold`（0.10）、`pass`、`source_hash`（`features.py`、`score_features.py`、`config.py`、`evaluate.py`、`g1b_check.py` 的 sha256 加配對 game 鍵集合的 hash）。
- 公開側 `train_sc` 只 `SELECT ... FROM bdl_gate_checks ORDER BY run_at DESC LIMIT 1`，**fail closed**：下列任一不成立 → 不升級，現行 active 繼續服務，原因寫進 gates JSON：
  - 有列；`pass = TRUE`；`sc_config_hash == SC_CONFIG_HASH`（特徵、alpha、gate 值或 `CONFIG_HASH` 一變就作廢）；
  - 新鮮：`run_at >= now − 8 天`，且 `bdl_max_final_date − through_date <= 8 天`，且 `espn_max_final_date >= bdl_max_final_date − 8 天`（ESPN 停了，這一條就失敗）。
- **ESPN 流程停止時**：研究側 job 因 ESPN 資料過舊而不寫列（以非零退出），最新列過期 → 之後所有新版本都不升級；現行模型照常預測（不依賴 G1b）。代價：模型凍結、不隨新資料更新。設計 §9 第 3 項（上廣告前是否停 ESPN）因此多一條後果，列入開放問題。
- 移除 `SC_G1B_QUALIFIED` 釘住設計。公開側不 import `score_ablation`、`feature_ablation`、`features.load_bundles`，不讀 ESPN 表、不讀 JSON。
- 弱點：G1b 上界開發期 +0.0927，門檻 +0.10，餘裕小，每週重算可能週週在邊緣翻動；`g1b_check` 的排程需在 stage E 安排於 `train_sc` 之前（本階段不改 workflow）。

### 1.2 `ridge_alpha` 固定 10.0（使用者已接受）
`SC_RIDGE_ALPHA = 10.0`（`config.py` 模組層級）；訓練、gate、回測、確認段、G1b 一律用它；不呼叫 `train.tune_hyperparams`。理由：開發期數字都是 10；6 特徵 ridge 對 alpha 不敏感（未驗證，§7 有唯讀敏感度檢查，只報告）；一次性確認段少一個自由度。sigma 沿用 walk-forward 的「只用先前 fold 殘差」；最終模型 sigma = `estimate_sigma(oof 殘差)`。

### 1.3 Registry 與 `SC_CONFIG_HASH`
- 新表 `bdl_model_registry`：欄位同 `model_registry_v2`，加 `config_hash NOT NULL`、`gates JSONB`；PK (`model_name`,`model_version`)；`CREATE UNIQUE INDEX IF NOT EXISTS uq_bdl_model_active ... (model_name) WHERE is_active`。
- 兩個 model_name：`margin_sc`（sc1，6 特徵）與 `margin_elo`（只用 `elo_diff`，ridge，`kind="elo"`，退路用）。版本 `YYYY.MM.DD-rN`。
- `SC_CONFIG_HASH` = sha256 前 12 碼 of `{SC 常數, CONFIG_HASH}`。含 `CONFIG_HASH` 是刻意的（sc1 與 fs1 共用 Elo、窗口參數）。

### 1.4 Gates（模組層級常數，`config.py`；不進 `Config`）
`SC_GATES`：G1a 0.25、G1b 上界 0.10、G2 Brier（≤ Elo-only）、斜率引用 `CONFIG.GATE_CAL_SLOPE`、截距 0.3、G3 bias 引用 `CONFIG.GATE_BIAS_ABS`、`PROMOTION_BRIER_TOL` 引用 `CONFIG`。`ELO_FALLBACK_G1A = 0.25`。**沒有絕對 10.5**。
- 誠實的說明：這些門檻是使用者在**看過階段 B 數字之後**核准的（設計 §9 第 5 項，偏誤已記錄），不是「看數字前寫定」。階段 B 數字：sc1 MAE 10.599、const 11.700、win Brier 0.2171、Elo-only 0.2178、斜率 1.082、截距 −0.051（只贏 Elo-only 0.0007）。
- G1a：MAE ≤ const MAE − 0.25（同批比賽 `kind="const"`）。G2'：win Brier ≤ Elo-only win Brier（`kind="elo"`）、斜率在 (0.7,1.3)、|截距| ≤ 0.3，win = `margin_to_win_prob(mu,sigma)`。G3：|bias| ≤ 0.5 與 30 隊覆蓋。
- 評估段：全部 walk-forward 預測（無 tune，alpha 固定）。每週重訓（確認後）= **全部 bdl 歷史**（Q8 已接受）。
- **每個 gate 常數都必須被評估**：`test_every_gate_constant_is_evaluated` 以 spy 驗證 `check_gates_sc` 讀取 `SC_GATES` 的每個鍵（G1b 鍵由 `g1b_check` 與 `train_sc` 讀取列時比對 `threshold`）。
- 升級保護（修正評估集不一致）：同一 spec 的 walk-forward 預測在日期 ≤ X 的部分不會因之後資料而改變（擴張視窗）。active 版本的 `metrics` 存 `eval_through_date`、`n`、`win_brier`、`eval_set_hash`（排序後 game_id 的 sha256）。新候選把自己的預測**截到 active 的 `eval_through_date`**、重算 hash，**hash 相同**才比較：候選 Brier > active Brier + 0.002 → 不升級；hash 不同（例如 bdl 事後更正比分、集合改變）→ fail closed 不升級並寫原因，需使用者同意 `--rebaseline` 才可繞過。沒有 active 時直接過。
- **啟用前必須用 `SC_CONFIRM_THROUGH` 之前（含）的全部資料重訓**：確認段跑完前 `train_sc` 只能 dry-run（截到 2024-25，不寫 registry）；確認段後，第一次寫入 registry 的模型，`trained_through` ≥ `SC_CONFIRM_THROUGH`，`train_sc --activate` 檢查此欄位。

## 2. 確認段「只跑一次」與預先登記的決策規則

**資料**：`season >= "2025-26"` 且 `game_date_et <= SC_CONFIRM_THROUGH = date(2026, 12, 15)`（**寫死的字面常數，沒有參數**）。前置檢查（在佔位前、不輸出指標）：該區間內沒有非 `final` 的過去比賽，否則中止並只列出筆數。
**方法**：全歷史建表 → `walk_forward(SC1, alpha=10)`、`kind="elo"`、`kind="const"` → 只取確認段 → 同一批比賽。
**判準與決策表（現在寫死，與本計畫同一次變更進 `config.py`）**
- sc1 通過 G1a 與 G2'（Brier、斜率、截距）→ `decision="margin_sc"`，啟用 `margin_sc`。
- sc1 任一項失敗，且 Elo-only（`margin_elo`）在**同一次執行**的同一批比賽通過 G1a（MAE ≤ const − 0.25）→ `decision="margin_elo"`，啟用 `margin_elo`。
- 兩者都失敗 G1a（或 sc1 失敗且 Elo-only 失敗 G1a）→ `decision="none"`：不發布任何預測，網站只顯示賽程與比分（階段 D 處理）。
- G1b、G3 不在確認段判準內。Elo-only 的斜率、截距只報告、不入判準（弱點：退路模型的校準不受 gate 保護）。
- 全部（兩模型的 MAE、Brier、斜率、截距、n、bootstrap 區間、decision）寫入 `docs/handoff/margin-sc-confirmation.json` 與 `bdl_oneshot.result`。失敗不改特徵、alpha、門檻，不重跑。
- `train_sc` 之後只訓練 `decision` 指定的模型（`none` → 拒絕訓練）。`margin_elo` 的每週重訓只套 G1a + G3，不比 fs1。`margin_sc` 之後不會自動切到 `margin_elo`，也不會自動回升；切換需使用者決定。
- **G2' 檢定力（執行前、只用開發期資料）**：`jobs/sc_power.py`（唯讀）在 2015-16～2024-25 的 walk-forward 預測上，取連續約 1,500 場的視窗（步幅 100 場；視窗彼此重疊，不獨立，報告要註明），報告「sc1 win Brier 輸給 Elo-only」「斜率出界」「|截距|>0.3」「G1a 失敗」的視窗佔比，存 `docs/handoff/margin-sc-g2-power.json`。**不改門檻**；數字在使用者同意執行確認段前一併貼出。確認段預期 n 約 1,500。

**護欄（任一層擋下即退出，且不印、不記錄任何指標）**
1. 輸出檔 `margin-sc-confirmation.json` 已存在 → 退出碼 2。
2. 需要旗標 `--confirm <criteria_hash>`（`criteria_hash` = sha256(判準 JSON：特徵、alpha、`SC_CONFIRM_THROUGH`、`SC_GATES`、決策表、`CONFIG_HASH`)，由 `--print-criteria-hash` 先印出）；`PYTEST_CURRENT_TEST` 在環境中 → 拒絕執行。
3. 流程順序：前置檢查 → 載資料 → 算 `rows_hash`（確認段列的 `bdl_id, game_date_et, status, margin, score_suspect` 排序後 sha256）→ **用獨立連線**執行 `INSERT bdl_oneshot (name='margin_sc_confirmation', criteria_hash, source_sha256, rows_hash, attempts=1) ON CONFLICT DO NOTHING` 並 commit；`rowcount==0` 退出 → 之後才算指標 → 另一條獨立連線 `UPDATE ... SET result, finished_at`。佔位 commit 之前 stdout／log 不得出現任何指標（測試以 capsys 與呼叫順序斷言）。
4. `source_sha256` = `features.py`、`config.py`、`teams.py`、`score_features.py`、`bdl_gates.py`、`sc_confirm.py`、`evaluate.py`、`model.py` 的 sha256。
5. 崩潰於出結果前（`result IS NULL`）：`--resume-after-crash` 才可重跑，`attempts += 1`、每次嘗試記錄；有 `result` 則永不重跑。
6. 旁門：`bdl_oneshot` 沒有 `finished_at` 時，`train_sc`、`backtest_bdl`、`g1b_check` 都經 `cut_for_state()` 截到 `season <= 2024-25`，呼叫 `walk_forward` 前 assert。
7. dry-run 只允許合成資料或截到 2024-25 的真資料，禁止對確認段。
弱點：護欄只擋自己的程式，擋不住人手動重算；`source_sha256`、`rows_hash`、`attempts` 供事後稽核。團隊已看過 fs1 在 2025-26 的 MAE（10.65），對 sc1 是輕微間接偷看，報告註明。

## 3. 檔案清單與職責
| 檔案 | 新/改 | 職責 |
| :- | :- | :- |
| `jobs/config.py` | 改（只加模組層級常數） | `SC_MODEL_NAME`、`ELO_MODEL_NAME`、`SC_RIDGE_ALPHA`、`SC_GATES`、`ELO_FALLBACK_G1A`、`SC_CONFIRM_THROUGH`、`SC_LAST_DEV_SEASON`、`SC_FRESH_DAYS=8`、`sc_config_hash()`。不碰 `Config` |
| `jobs/bdl_schema.py` | 改（只加 DDL；更新 docstring） | `bdl_model_registry`、`bdl_predictions`＋觸發器、`bdl_backtest`、`bdl_backtest_coverage`、`bdl_oneshot`、`bdl_gate_checks`、view `bdl_v_live_record`、`bdl_v_live_coverage`。docstring 改寫：`ensure_bdl_schema` 每次 `ingest_bdl.daily` 都會跑，所以全部「只新增、不含 DROP、觸發器僅在缺少時建立」 |
| `jobs/bdl_gates.py` | 新 | 純函式：`win_metrics`、`check_gates_sc`、`elo_fallback_verdict`、`confirmation_decision`、`criteria_hash`、`eval_set_hash`。不 import `score_ablation`／`feature_ablation` |
| `jobs/bdl_model.py` | 新 | `bdl_model_registry` 的存取、`bdl_is_paper()`（預設 True；環境 `PAPER_MODE=="0"` 才 False；Q5 已決定維持 paper）、`cut_for_state()` |
| `jobs/g1b_check.py` | 新（研究側） | §1.1 |
| `jobs/sc_power.py` | 新（研究側，唯讀） | §2 的檢定力報告 |
| `jobs/train_sc.py` | 新 | 讀 `bdl_games` → 表 → `cut_for_state` → const/elo 基準 → walk-forward → `check_gates_sc` → 讀 `bdl_gate_checks`（fail closed）→ 升級保護 → 最終 fit → 寫 registry（預設不啟用，`--activate`）；`--model margin_sc|margin_elo`，只准 `decision` 指定的 |
| `jobs/sc_confirm.py` | 新 | §2 |
| `jobs/predict_bdl.py` | 新 | §4 |
| `jobs/settle_bdl.py` | 新 | 只 UPDATE `settled_at`、`win_result`（首次結算的稽核欄位） |
| `jobs/backtest_bdl.py` | 新 | 重建 `bdl_backtest` 與 `bdl_backtest_coverage`（同一交易；唯一可 DELETE 的程式，對象只有這兩張） |
| `jobs/run_public.py` | 新 | `ingest_bdl.daily` → `settle_bdl` →（僅當 ingest 成功且 `max(fetched_at)` 在 6 小時內）`predict_bdl`；各步獨立 try，失敗非零結束。不含 train、sc_confirm、backtest、g1b_check |
| `jobs/score_features.py` | 小改 | 新增 `UPCOMING_SQL`、`load_upcoming_rows`、`replay_and_emit_upcoming`（§4）；既有函式不動 |
| `.github/workflows/*` | 不改 | 階段 E 備註：`run_public`、`g1b_check`（在 `train_sc` 前）、每週 `train_sc --activate`；各自的 secrets 與排程 |
| `tests/test_sc_*.py`、`tests/test_bdl_isolation.py`、`tests/test_bdl_schema_db.py` | 新 | §5 |

## 4. 預測與資料表
**待預測比賽與特徵（無洩漏、與訓練一致）**
- `UPCOMING_SQL`（只讀 `bdl_games`）：`bdl_id, season, season_type, game_date_et, tipoff_utc, status, home_abbr, away_abbr, is_cup_final`，條件 `status <> 'final' AND game_date_et BETWEEN today_et AND today_et + 1`。finals 另用既有 `LOAD_SQL`。
- **合併成單一序列**，依 (`game_date_et`, `bdl_id`) 排序：finals（`margin`，suspect 為 None）＋日期 ≥ 今天 ET 的非 final（占位，`margin=None`）。逐項：`begin_season` → 若是**目標**則 `emit` → `update`。`dates.append` 因此永遠依時間順序。
- 目標 = `status='scheduled'` 且（`tipoff_utc IS NULL` 或 `> now()`）的占位項；live 與已過 `tipoff_utc` 的只當占位，不預測。`tipoff_utc` 為 NULL 的可寫入，但不進 live 戰績。
- **過去日期仍非 final 的比賽**（延賽、資料未更新）：不餵入。有這種比賽的球隊，其下一場預測**略過並記錄原因**（狀態不完整，不寫列），直到該場變 final 或改期到未來（改期後它在序列中的位置自然正確）。
- 與訓練表差異：占位不更新 Elo（真的還不知道）；寫入方法說明。
- **預測範圍今明兩天**（Q7）。

**`bdl_predictions`**（append-only）
- 欄位：`prediction_id` IDENTITY PK、`bdl_id` FK、`model_name`、`model_version`、`config_hash`、`predicted_at` DEFAULT now()、`pred_day_et` DATE NOT NULL、`pred_margin`、`sigma`、`p_home_win`、`eligible`、`games_played_min`、`features` JSONB、`features_hash`（`features`＋`pred_margin` 的 sha256）、`is_paper` NOT NULL、`settled_at`、`win_result`。
- `UNIQUE (bdl_id, model_version, pred_day_et, features_hash)`＋`ON CONFLICT DO NOTHING`：同一天重跑、輸入沒變不堆列；輸入變了（延賽補抓、比分更正）會新增一列，不凍結過期預測。`run_public` 在 ingest 失敗或資料過舊時跳過 predict。
- **觸發器**（`bdl_schema.py` 以 `DO $$` 區塊先查 `pg_proc`／`pg_trigger`，缺才建立，每日 `ensure` 不重建、無 DROP）：
  - 函式 `bdl_predictions_guard()`：`BEFORE DELETE`（row）→ raise；`BEFORE UPDATE`（row）→ 當 `(to_jsonb(NEW) - 'settled_at' - 'win_result') IS DISTINCT FROM (to_jsonb(OLD) - 'settled_at' - 'win_result')`，或 `OLD.settled_at IS NOT NULL` 時 raise；`BEFORE TRUNCATE`（statement 觸發器）→ raise。
  - 修改函式本身需手動 migration（日後有需要再提）。
- **結算更正**：每週全量重抓可能更正比分，但觸發器禁改 `win_result`。所以公開戰績**讀取時**由 `bdl_games.margin` 推導結果，`win_result` 只是首次結算的稽核欄位。

**`bdl_v_live_record`（view，階段 D 唯讀它）**
- `DISTINCT ON (bdl_id)`，`ORDER BY bdl_id, predicted_at DESC`，條件（過濾，非偏好）：`g.tipoff_utc IS NOT NULL AND p.predicted_at < g.tipoff_utc AND p.pred_day_et BETWEEN g.game_date_et - 1 AND g.game_date_et`（延賽改期後舊預測不計）。
- 輸出欄位：`bdl_id, prediction_id, model_name, model_version, predicted_at, pred_day_et, tipoff_utc, game_date_et, home_abbr, away_abbr, pred_margin, sigma, p_home_win, eligible, is_paper, game_status, home_score, away_score, margin, home_won_now`（`status='final' AND NOT score_suspect AND margin IS NOT NULL` 才有值）、`correct_now`（`(p_home_win>0.5) = home_won_now`）。日後新增欄位只加最後。
- `bdl_v_live_coverage`：依 `game_date_et` 或 `season`，列出 `n_final`、`n_with_counted_prediction`、`n_tipoff_null`（**計入，不默默排除**）、`n_ineligible`、`n_skipped_stale_state` 不在 DB（只在 log），故不列。

**`bdl_backtest`**（可重建）：`run_id, bdl_id, segment('dev_period'|'untouched'), model_name, pred_margin, sigma, p_home_win, margin, built_at`。`bdl_backtest_coverage (run_id, segment, model_name, n_final, n_eligible, n_predicted)`，同一交易寫入，網站從 DB 取涵蓋率。`untouched` = 2025-26 起至 `SC_CONFIRM_THROUGH`；`bdl_oneshot.finished_at` 為空時拒寫。截止日之後只由即時預測涵蓋，啟用日若晚於 12-16，中間空窗如實標示。

## 5. 測試（TDD，先看它紅）
`tests/test_sc_gates.py`
- `test_gate_values_pinned`：`SC_GATES` 值如 §1.4、無絕對 MAE 鍵；`test_every_gate_constant_is_evaluated`。
- `test_config_hash_unchanged`（`00c53d1984b2`，`Config` 無 `SC_` 欄位）。
- `test_check_gates_sc_each_branch`：G1a、G2' 三項、G3 各自獨立失敗只出一條原因。
- `test_win_metrics_match_score_ablation`（研究側，容差 1e-9）。
- `test_alpha_fixed_not_tuned`：mock 驗證 alpha=10、不呼叫 `tune_hyperparams`。
- `test_g1b_fail_closed`：無列、`pass=FALSE`、`sc_config_hash` 不符、`run_at` 超過 8 天、`espn_max_final_date` 過舊、`bdl_max_final_date − through_date` 過大 → 各自不升級且 active 不變；全新鮮且 pass → 放行。`test_train_sc_never_selects_espn_tables`。
- `test_promotion_guard_same_eval_set`：截到 active 的 `eval_through_date` 比較；hash 不同 → 不升級；差 0.0021 不升級、0.0019 升級；無 active 升級。
- `test_activate_requires_trained_through_confirm_date`。
`tests/test_sc_confirm.py`
- `test_refuses_if_output_exists`、`test_refuses_without_confirm_hash_or_wrong_hash`、`test_refuses_under_pytest_env`、`test_refuses_if_claim_conflict`。
- `test_claim_commits_before_any_metric`（呼叫順序＋capsys 無指標）；`test_claim_uses_separate_connection`；`test_attempt_counter_and_resume_rules`；`test_result_present_never_reruns`。
- `test_source_sha256_covers_required_files`（含 `features.py`、`config.py`、`teams.py`、`score_features.py`）與 `rows_hash` 隨資料變。
- `test_confirm_through_is_literal_2026_12_15`；`test_segment_rows_only`；`test_precondition_nonfinal_past_games_abort_before_claim`。
- `test_decision_table`：sc 過→`margin_sc`；sc 敗＆elo G1a 過→`margin_elo`；兩者敗→`none`；G1b/G3 不影響；elo 與 sc 在同一批比賽上算。
- `test_other_flows_cut_to_dev_until_confirmed`（`train_sc`、`backtest_bdl`、`g1b_check`）。
`tests/test_sc_predict.py`
- `test_no_leakage_prediction_rows`：對第 k 場，參照 = **目標之前的 finals 與占位合併後依 (date, bdl_id) 排序**餵 builder 後 `emit`；與 `replay_and_emit_upcoming` 逐欄相同；改亂 k 之後的 final 結果，列不變。
- `test_serve_train_parity`（無占位時等於 `build_score_table` 同場特徵）。
- `test_placeholder_ordering`：占位與 finals 同日、不同 `bdl_id` 時序列正確，`rest_diff`／b2b／`games_played_min` 與訓練表一致，`elo_diff` 為「缺該結果」值。
- `test_postponed_game_skips_team`：過去日期非 final 的比賽 → 該隊下一場不預測並記錄；改期到未來後，預測恢復且特徵正確。
- `test_upcoming_sql_reads_only_bdl_games`（含 `tipoff_utc`、`status`）。
- `test_opening_night_season_reset`；`test_only_future_scheduled_targets`；`test_tipoff_null_written_but_not_counted`。
- `test_same_day_rerun_idempotent_but_changed_features_append`；`test_run_public_skips_predict_if_ingest_failed_or_stale`。
- `test_decision_none_or_no_active_model_writes_nothing`；`test_paper_default_true`。
`tests/test_sc_settle_guard.py`
- `test_settle_sql_sets_only_two_columns`（含 `settled_at IS NULL`、`NOT score_suspect`）；`test_no_delete_or_other_update_on_bdl_predictions`（掃 `jobs/`、`webui/`，DELETE 只在 `backtest_bdl` 對 `bdl_backtest*`）。
- `test_schema_ddl_additive_idempotent`：`bdl_schema.py` 不含 `DROP`、`TRUNCATE`（觸發器除外的字面）；全部 `IF NOT EXISTS`；觸發器建立包在 `pg_trigger` 存在檢查內；docstring 提到每日執行。
- `test_live_view_filters`：含 `predicted_at <`、`tipoff_utc IS NOT NULL`、`pred_day_et BETWEEN`；輸出欄位齊全（§4 清單）；結果由 `bdl_games.margin` 推導。
- `test_correction_changes_live_result_not_win_result`（fake rows）。
`tests/test_bdl_schema_db.py`（`requires_db`，無 DB 自動 skip；跑它需使用者同意，因為連到正式庫）
- 在**單一交易內**插入測試列、驗證：改 `pred_margin` 失敗、再次改 `win_result` 失敗、DELETE 失敗、TRUNCATE 失敗、首次設 `settled_at`／`win_result` 成功；用 savepoint 吸收錯誤，結尾 `ROLLBACK`（不 DELETE、不 COMMIT）。
`tests/test_bdl_isolation.py`
- `test_public_sql_only_bdl_tables`：靜態掃描 `ingest_bdl, score_features, bdl_gates, bdl_model, train_sc, sc_confirm, predict_bdl, settle_bdl, backtest_bdl, run_public`（研究側 `g1b_check`、`sc_power` 不在內）的 SQL 字串，表名須 `bdl_` 開頭；`bdl_schema.py` 只准 FK 到 `public.teams`。
- `test_public_entrypoints_execute_only_bdl_sql`：用記錄所有 `execute()` SQL 的 fake conn 跑各入口，斷言實際執行的 SQL 的表都是 `bdl_*`（涵蓋傳遞性 import 與間接呼叫；`evaluate` 的模組層 import 容許，因為不執行其 SQL）。
- `test_public_imports_allowlist`：顯式 import 限 `jobs.evaluate` 的 `walk_forward`、`margin_metrics`、`team_coverage`；`jobs.model` 的純函式；不得 import `jobs.train`、`jobs.schema`、`score_ablation`、`feature_ablation`、`webui.render`，也不得**呼叫** `load_bundles`、`load_closing_lines`（AST）。
- `test_registry_not_shared`（原始碼不含 `model_registry_v2`、`games_v2`、`predictions` 字詞）；`test_fs1_untouched`（`features.py`、`train.py`、`predict_daily.py`、`evaluate.py`、`model.py`、`schema.py` 的 sha256 與實作前記錄相同）。

## 6. 正式 DB 寫入
**需要使用者當下同意（逐項）**
1. `ensure_bdl_schema` 新增表、view、觸發器（只新增，每日重跑安全）。觸發器行為在真 DB 前**未驗證**。
2. `tests/test_bdl_schema_db.py`（單一交易、ROLLBACK，不留列；序列號會前進，無害）。
3. `g1b_check`：INSERT `bdl_gate_checks`（每週）。
4. `sc_confirm`：INSERT／UPDATE `bdl_oneshot`（**一次性、不可逆**；同意前貼出 `criteria_hash`、判準、檢定力報告）。
5. `train_sc`：INSERT `bdl_model_registry`（未啟用）；`--activate` 的 UPDATE `is_active`（獨立同意，且在確認段之後）。
6. `backtest_bdl`：DELETE＋INSERT `bdl_backtest`、`bdl_backtest_coverage`。
7. `predict_bdl`：INSERT `bdl_predictions`。 8. `settle_bdl`：UPDATE `settled_at`、`win_result`。 9. `run_public` 的排程或手動執行（含階段 A 的 `bdl_games` upsert）。
**不需同意**：純函式與 fake-conn 測試；唯讀查詢；`config.py` 常數與新檔案（仍須互審）；截到 2024-25 的 dry-run（不寫 DB）；`sc_power` 唯讀報告。不 push、不觸發 workflow、不改 workflow。

## 7. 驗證指令與順序
1. 實作前：`python -m jobs.config` 記錄 hash；記錄 `test_fs1_untouched` 的 sha256。
2. 紅燈：`python -m pytest tests/test_sc_gates.py tests/test_sc_confirm.py tests/test_sc_predict.py tests/test_sc_settle_guard.py tests/test_bdl_isolation.py -q`。
3. 綠燈：`python -m pytest tests -q` 全過，貼輸出。`python -m jobs.evaluate` 改前改後數字一致（fs1 沒動）。
4. 唯讀報告（截到 2024-25）：`scripts/run.sh jobs.sc_power --out docs/handoff/margin-sc-g2-power.json`；`scripts/run.sh jobs.train_sc --dry-run --alpha-sensitivity`（alpha ∈ {1,3,10,30,100}；任一比 10 的 MAE 好超過 0.01 就報告給使用者，不自行改）；dry-run 重現階段 B 數字（MAE 10.599、Brier 0.2171、斜率 1.082，容差 1e-3），不符就停下查。
5. 使用者同意後：建 schema → `g1b_check`（寫列，確認 pass）→ `sc_confirm --print-criteria-hash`，使用者核可 → `sc_confirm --confirm <hash>` 一次 → 報告 → `train_sc --model <decision>`（全資料重訓）→ `--activate` → `backtest_bdl` → `run_public` 一次。
6. 收尾：沒有殘留測試列與錯誤；未對 DB 驗證的項目寫「未驗證」。

## 8. 風險與失敗情境
- 確認段 n 約 1,500，Brier 優勢量級約 0.0007，G2' 可能因噪音失敗；退路為 Elo-only，其校準不受 gate 保護。
- G1b 餘裕小且每週重算；ESPN 停擺或資料過舊 → 模型凍結。
- G2' 通過後每週重訓全歷史 gate 很難翻轉，監控力有限（最近兩季指標只作資訊）。
- 升級保護的 `eval_set_hash` 對 bdl 比分更正敏感，可能長期 fail closed，需 `--rebaseline`。
- 觸發器與 `bdl_oneshot` 的原子性、`DO` 區塊語法在真 DB 前未驗證。
- 隔離測試靠靜態掃描＋執行期 SQL 記錄，不是資料庫權限；動態拼表名可繞過（規定禁止）。
- 回測只含 eligible 場次；占位使跨日預測的 Elo 略有差異。

## 9. 開放問題
- **Q-A** 上廣告前若停掉 ESPN 研究流程（設計 §9 第 3 項），G1b 無法產生、模型凍結。接受「凍結」，還是屆時改為另一種 gate（需另行核准）？
- **Q-B** 新鮮度定義：`bdl_gate_checks` 與兩邊最大日期都在 8 天內。同意嗎？
- **Q-C** `g1b_check`（讀 ESPN、寫 `bdl_*`）排在研究側，階段 E 由哪個 workflow／機器跑（需 ESPN 與 bdl 都可讀寫的 DB 連線）？
- **Q-D** 退路 `margin_elo` 只受 G1a 約束（不查校準），同意嗎？它在網站上的模型名稱與說明由階段 D 定。
- **Q-E** `--rebaseline`（升級保護比較集不一致時）要求使用者同意，可以嗎？
- **Q-F** 設計 §2.5 要改成 `bdl_model_registry`、§4.2 加註 G1b 由研究側每週寫入 `bdl_gate_checks`、§4.1 加註決策表，我在實作時一併更新設計文字，可以嗎？
