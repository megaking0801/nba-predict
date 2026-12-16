# 公開網站（可放廣告）改用 balldontlie 免費資料：設計

日期：2026-12-16（台北）。狀態：**設計 r2，已經過三路紅隊審查（模型統計、資料流程、網站合規）並修正；待使用者決定 §9**。尚未實作、尚未寫 DB。
修正紀錄見 §10。

## 0. 目的與範圍
使用者要把網站做成正式網站，放在自己的子網域：先衝流量，之後放 Google AdSense 賺廣告費。
放廣告就是商業使用。ESPN（Disney 使用條款）只准個人非商業使用，並禁止自動抓取，所以**公開網站上的一切內容與數字，都必須來自允許商用的來源，或由這些來源自行計算**。

- **資料來源：balldontlie 免費版**。條款（Last Updated 2026-10-20）原文：「You may use Data you lawfully obtain for any lawful personal or commercial purpose」。
  - §6 列出 free or paid apps、displaying、publishing、caching、storing、衍生模型都是允許用途，不必標示來源。
  - §17：終止後仍可保留已取得的資料與衍生模型。
  - §6 禁止做成替代 balldontlie 的資料 API。§7(f) 禁止宣稱或暗示是聯盟官方資料、或與聯盟球隊有關聯。§11 表明不代表第三方（例如 NBA）同意。§2 寫明合法性、廣告與消費者保護由使用者自己負責。
- **免費版只有** Teams、Players、Games（含比分），每分鐘 5 次請求；沒有球員數據、box score、傷兵。
- **不在範圍內**：投注建議、盤口、讓分、大小分、付費方案、改動現有的 ESPN 研究流程（見 §2）。

## 1. 已驗證的事實
### 1.1 只用比分特徵的參考比較（ESPN 比賽集合上）
2026-12-16 唯讀 walk-forward，2015-16～2024-25，n＝11,657 場。2025-26 起的確認段**未碰**。程式見附錄 A。

| | fs1（17 特徵） | 6 個比分特徵 | 收盤盤口（n＝11,609 有收盤線的子集合） |
| :- | -: | -: | -: |
| MAE | 10.530 | 10.568 | 10.182 |
| 猜中勝隊 | 65.4% | 65.0% | 67.6% |

- 6 特徵是 `elo_diff`、`rest_diff`、`home_b2b`、`away_b2b`、`three_in_four_diff`、`games_played_min`，都不讀 box score 數值（`jobs/features.py:283-309`）。
- **結果是小幅但穩定的變差**：+0.038 分（約 0.4%），99% 區間 +0.005～+0.069，10 季中 8 季變差。
- **這只是參考值，不是 sc1 的證據**。比賽集合與狀態軌跡和 bdl 版本不同：
  - `load_bundles` 跳過沒有 box score 的比賽（`features.py:509-511`）。
  - `EXCLUDE_PRESEASON=False`，季前賽也會更新 Elo、日期、出賽數（`features.py:450-458`），而 bdl 沒有季前賽。前例 E1（排除季前賽）MAE 變動 +0.0185（`docs/handoff/2026-10-23-roadmap.md:107-108`）。
  - sc1 真正的數字，要在階段 B 用 bdl 重建後才算數（§4.1）。
- 這些數字的評估段，和 G1 門檻 10.5、12-15 重新訓練的 10.65 都不同（後者含季前賽與 2025-26），不能直接比較。

### 1.2 balldontlie 免費版資料
資料 repo 的 `balldontlie_games.jsonl.gz`（commit `e1bbd0b`）共 15,399 列。比對程式見附錄 A。
- **欄位意義**：
  - `season` 是**起始年**（2026 代表 2026-27），和 ESPN 的結束年相反（`jobs/ingest_espn.py:56`）。
  - `status` 只有兩種：`"Final"`（14,551 列）和 ISO 開賽時間字串（848 列，代表未開賽）。比賽進行中的值未觀察到。
  - `postponed` 全部是 False。非 Final 列的比分全部是 null。
- **對照 ESPN**：2015-16～2025-26 每季完賽場數與 `games_v2` 相同，用（美東日期、主隊、客隊）可全部對上。
- **日期**：
  - 延賽比賽的 `date` 是原定日期。58 場完賽的 `datetime` 換成美東日期後與 `date` 不同，最多晚 116 天；另有 8 場提前 1～14 天。
  - **必須用 `datetime` 轉美東日期**，否則延賽比賽會在中間那些比賽之前就被更新進狀態，造成資料洩漏。
  - 13 場 `datetime` 是空的：2020-08-25 兩場、2022-12-02 十一場，改用 `date`。
- **比分錯誤**：4 場延長賽記成正規時間的平手（2015～2019，例：CHI–DET 127–127，實際 144–147）。2019-20 起零錯誤。
- **季前賽**：沒有。每季最早一場都是例行賽開幕日。
- **附加賽**：`postseason` 旗標不一致（全部 931 列 True；附加賽 12 場 True、25 場 False）。
- **隊名縮寫**：30 隊都是標準三碼，可直接用 `require_abbr`。
- 另外發現 `games_v2` 約 6 場的 `game_date_et` 其實是 UTC 日期（例：POR–DET 記成 2020-02-24，實際是美東 02-23 21:00）。這是既有的 ESPN 小問題，不在本次範圍，只記錄。

## 2. 架構：公開站與研究流程分開
```
GitHub Actions
 ├─ daily_nba（不動）：ESPN → games_v2 … predictions → Streamlit、研究 job（個人、非商業）
 └─ 新的公開流程：balldontlie → bdl_games → sc1 特徵 → bdl_predictions → 公開靜態站（Cloudflare Pages）
```
**硬規則（要有測試）**
1. 公開流程（`jobs/ingest_bdl.py`、`ScoreFeatureBuilder`、`margin_sc` 的訓練與預測、`webui/public/`）**只讀 `bdl_*` 表與 `bdl_*` view**。
   - 測試：掃描公開模組的 SQL 字串，只准出現 `bdl_` 開頭的表或 view。
2. 公開站上的每個數字（戰績、命中率、方法頁的比較）都由 `bdl_*` 重算。**不引用 ESPN 時代的數字**，包括 §1.1 的 65%、盤口的 67.6%。
3. `webui/public/` **不得 import** `webui.render` 的 `DISCLAIMER_HTML`、隊色、`static_page`，也不得 import `jobs.teams.normalize_espn_abbr`。
   - 可以共用的只有純工具（`esc()`）和自有資料（`jobs/teams.py` 的三碼與 `TEAM_NAME_CH`，那是我們自己的表）。
   - 測試：輸出的 HTML 不得出現「ESPN」。
4. 不改 `webui/render.py`：Streamlit 也用它，改了會動到 `tests/test_streamlit_golden.py` 的整頁 golden。
5. 公開模型用**自己的表 `bdl_model_registry`**（`margin_sc`、退路 `margin_elo`），不使用 `model_registry_v2`，不與 ESPN 模型共用版本（2026-12-16 階段 C 修正；原文寫 `model_registry_v2`）。版本記錄 `SC_CONFIG_HASH`（sc1 常數加 `CONFIG_HASH`），欄位含 `config_hash`、`feature_set`、`ridge_alpha`、`trained_at`、`activated_at`、`is_active`、`eval_through_date`、`metrics`、`gates`；網站只讀 view `bdl_v_active_model`、`bdl_v_model_mode`（`model_mode` 為 `sc`／`elo`／`none`，不含序列化的模型內容）。

**ESPN 流程**：照舊當個人研究。上廣告前由使用者決定停掉或保留（§9）。
**舊 GitHub Pages 站**：內容是 ESPN 資料，而且寫著「資料來源：ESPN」。新站上線後要處理，選項列在 §9。

## 3. 資料層
### 3.1 `bdl_games`（新表；DDL 只新增、可重複執行，放 `jobs/schema.py`）
| 欄位 | 說明 |
| :- | :- |
| `bdl_id` INT PK | balldontlie game id |
| `season` TEXT | `f"{s}-{(s+1)%100:02d}"`，s 是 bdl 的起始年。**不可重用** `ingest_espn._season_str` |
| `season_type` TEXT | `regular`／`playin`／`playoffs`，由日期區間表（`jobs/config.py`）判斷。季節不在表內就 **raise**。`postseason` 旗標只用來交叉檢查：`postseason=True` 卻落在例行賽區間 → quality 警告 |
| `game_date_et` DATE | `datetime` 轉 America/New_York；`datetime` 空才用 `date` |
| `tipoff_utc` TIMESTAMPTZ NULL | 可以是 NULL。特徵與休息天數只用 `game_date_et` |
| `home_abbr`、`away_abbr` | `require_abbr` |
| `status` | 三種狀態：`final`（`=="Final"`）、`scheduled`（符合 `^\d{4}-\d\d-\d\dT`）、其他一律 `live` |
| `status_raw` TEXT | 原始字串 |
| `home_score`、`away_score`、`margin` | 只有 `final` 才有值 |
| `score_suspect` BOOL | 完賽卻平手 → TRUE |
| `fetched_at` TIMESTAMPTZ | |

- 用 `ON CONFLICT (bdl_id) DO UPDATE` 寫入：比分、狀態、時間都會變。`bdl_games` 不屬於 CLAUDE.md 列為 append-only 的表。
- view 新增欄位只能加在最後，寫在 DDL 註解裡。

### 3.2 抓取 `jobs/ingest_bdl.py`
- **`daily()`**
  - 開頭呼叫 `ensure_schema`，比照 `ingest_espn.py:493-495`。
  - 每天抓三件事：
    1. 前 3 天到後 2 天的視窗；
    2. 本季所有 `game_date_et` 已過、狀態卻還不是 `final` 的比賽，用 `seasons[]` 加 cursor 分頁補抓；
    3. **每週一次整季重抓**，約 13 頁，13 秒間隔，約 3 分鐘。用來接住延賽搬家和 balldontlie 事後更正的比分。
  - 一定要處理 `next_cursor` 分頁。
  - 失敗要看得到：請求失敗過半就 raise。新出現的「完賽但 `datetime` 空」直接報錯。
- **`backfill(path)`**
  - 讀資料 repo 的 `balldontlie_games.jsonl.gz`。Actions 只 checkout 程式 repo，所以只能在本機跑，而且要**使用者同意**才能寫 DB。
  - 可重跑。跑完驗證列數：15,399 列，其中 final 14,551 列。
- **金鑰**
  - 新增 `load_bdl_key()`：先讀環境變數 `BALLDONTLIE_API_KEY`，沒有再讀 `data_local/balldontlie.key`，都沒有就報錯，不印出值。
  - **不改** `scripts/run_with_db.py` 的 `KEYS_PREFIX`，也不放進 `.streamlit/secrets.toml`：Streamlit Cloud 會把 secrets.toml 給整個 app 讀。
  - 金鑰只放在 `Authorization` header，不放網址參數，避免出現在 log 或 traceback。
  - Actions 用 repo secret，掛在 job 的 env，不 echo。
- **掛在哪裡**：獨立的 `jobs/run_public.py`（抓取 → 結算 → 預測），在新的 workflow 裡排程。不加進 `run_daily.STEPS`，以免動到 `tests/test_run_daily.py:9-12` 鎖住的順序，也讓兩條流程的成敗分開。
- **以誰為準**：bdl 和 ESPN 不一致時，公開流程以 bdl 為準，只在 quality 報告標記，不回寫 ESPN 表。

### 3.3 資料品質 `jobs/quality/bdl_checks.py`（唯讀，沿用 `jobs/quality` 只能 SELECT 的規則與測試）
- 已過開賽時間卻不是 `final` 的場數（超過門檻就警告）
- `score_suspect` 場數
- `postseason` 旗標與日期區間是否矛盾
- 同一個美東日期，bdl 與 `games_v2` 的場數差（只讀比對，研究用途）
- `max(fetched_at)` 新鮮度

## 4. 模型
### 4.1 特徵集 `sc1` 與預先登記
- **`ScoreFeatureBuilder`**：只讀 `bdl_games`，一樣「先 `emit`、再 `update`」，比賽依 (`game_date_et`, `bdl_id`) 排序。
  - `score_suspect` 的比賽以 `margin=None` 送入：Elo 跳過（`features.py:455-458`），但日期與出賽數照常記錄，避免下一場的休息天數算錯。
  - 13 場 `datetime` 空的比賽寫成固定清單測試。
  - 新 builder 要有與 `tests/test_features_point_in_time.py` 同等的無洩漏測試，**另外加一個延賽案例**：原本的 golden 測試用同一種排序，抓不到用錯 `date` 的錯。
- **階段 B 第一步：重建參考值**。用 bdl 建 sc1 表，與 fs1 只在雙方共有的比賽上配對比較，列出 n 和涵蓋率。結果照實報告，不設通過與否。
- **預先登記的候選（只此一組，看結果前寫死）**：
  - 候選是 {`pd10_diff`, `pd30_diff`}，當**一組**對 sc1 只判斷一次。
  - 算法照抄 net_rtg10／30（`features.py:271-277`），只把每百回合淨效率換成每場得失分差（延長賽照最終比分算）：
    - pd10：`SHRINK_K_SHORT`，prior 0；
    - pd30：`SHRINK_K_LONG`，prior 取 `PREV_SEASON_PRIOR_W` × 上季最後的值；
    - 換季處理與 net_rtg 相同。
  - 保留規則：MAE 至少改善 0.02、99% 區塊 bootstrap 區間不含 0、2/3 的季變好。
  - **偏離原規則的地方（明寫）**：`feature_ablation.decide()` 要求 `cover_brier_delta ≤ 0`，沒有盤口就判失敗（`feature_ablation.py:118-123`）。公開流程不用盤口，所以改成「勝率 Brier 差 ≤ 0」。
  - 評估段 2015-16～2024-25。
- **確認段（只跑一次）**：特徵定案後，在 2025-26 起的資料上跑一次，事先寫好判準：§4.2 的 G1a 與 G2' 兩項。不管結果如何都照實報告，不再回頭改特徵。
  - **決策表（階段 C 修正，2026-12-16；實作在 `jobs/sc_confirm.py`，判準雜湊 `criteria_hash` 涵蓋它）**：
    - sc1 通過 G1a 與 G2' → `decision = margin_sc`，啟用 `margin_sc`；
    - sc1 任一項失敗，且 Elo-only 在**同一批比賽**通過 G1a（MAE ≤ 常數基準 − 0.25）→ `decision = margin_elo`，啟用 `margin_elo`（退路；校準只報告、不入判準，模型名稱與說明由階段 D 定）；
    - 兩者都失敗 G1a（或 sc1 失敗且 Elo-only 失敗 G1a）→ `decision = none`：不發布任何預測，網站只顯示賽程與比分；
    - G1b、G3 不在確認段判準內；失敗後不改特徵、alpha、門檻，不重跑；之後只訓練 `decision` 指定的模型，不會自動切換或回升。
  - `ridge_alpha` 固定 10.0（不再搜尋），確認段資料截止日 `SC_CONFIRM_THROUGH = 2026-12-15`（寫死在 `jobs/config.py`）。
- `FEATURE_SET` 新增 `sc1`，fs1 不動。

### 4.2 Gates（**在看 sc1 任何數字之前寫進 `jobs/config.py`**）
現行 G1 有兩條：MAE ≤ 10.5（絕對），以及 MAE ≤ 常數基準 − 0.25（相對，`evaluate.py:275-278`）。G2 用 cover Brier，沒有盤口就被默默跳過（`evaluate.py:279`）；升級保護也比 cover Brier（`train.py:205-207`）。所以沒有盤口的模型，等於完全沒有保護。

`margin_sc` 的 gates 提案：
- **G1a**：保留「MAE ≤ 常數基準 − 0.25」。
- **G1b**：與 fs1 在共有比賽上配對比較，ΔMAE 的 99% 上界 ≤ +0.10。**階段 C 修正（2026-12-16）**：G1b 由研究側 `jobs/g1b_check.py` **每週**重算（可讀 ESPN／fs1），結果 INSERT 到 `bdl_gate_checks`；公開側 `train_sc` 只讀最新一列且 **fail closed**：沒有列、`pass` 不為真、`sc_config_hash` 與現行 `SC_CONFIG_HASH` 不符、或不夠新鮮（列的 `run_at`、`bdl_max_final_date − through_date`、`bdl_max_final_date − espn_max_final_date` 任一超過 8 天）都不升級，現行 active 版本照常服務。代價：ESPN 流程停止後 G1b 無法更新，模型凍結（見 §9 第 3 項）。
- **G2'**：
  - 勝率 Brier ≤ Elo-only 基準的 Brier；
  - 校準斜率在 `GATE_CAL_SLOPE` (0.7, 1.3) 內；
  - |截距| ≤ 0.3。
- **G3**：不變。
- **升級保護**：改用勝率 Brier。
- **拿掉絕對門檻 10.5 是放寬**。依 CLAUDE.md，要先報告原因，附 fs1 與 sc1 改前改後的 `evaluate` 數字，由使用者決定。
  - 原因：這個門檻連目前啟用中的 fs1 都過不了（12-15 是 10.65）。而且 sc1 不用 box score 和盤口，本來就該用「相對基準」判斷，不是絕對 MAE。
- 「不比 Elo-only 差」不能單獨當 gate：sc1 本身就包含 `elo_diff`，幾乎一定過。所以只用在 G2' 的 Brier 那項，搭配 G1a、G1b。

其他：
- **大小分**：第一版不做（現有 totals 特徵需要 box score；方向命中約 48%）。
- **傷兵擋單**：沒有傷兵資料就不做。每場預測頁都要寫「模型不考慮傷兵」。

### 4.3 預測與戰績
- **`bdl_predictions`**（append-only）：
  - 欄位：`prediction_id`、`bdl_id`（FK）、`model_name`、`model_version`、`config_hash`、`predicted_at`、`pred_margin`、`p_home_win`、`is_paper`、`settled_at`、`win_result`。
  - 只有結算時 UPDATE `settled_at`、`win_result`，比照 `predictions`。結算用新的 `settle_bdl`（`jobs/settle.py` 只 JOIN `games_v2`，不能共用）。
- **即時戰績**：只算 `predicted_at < tipoff_utc` 的預測，**是過濾**，不是現有 `track_record()` 的「優先取」（`webui/queries.py:41-49`）。`tipoff_utc` 空的比賽排除。每場取開賽前最後一筆。
- **歷史回測**放另一張表 `bdl_backtest`（可整批重建）。不寫進 `bdl_predictions`，以免和 append-only 衝突；`predict_history.py:56` 是先 DELETE 再寫。
  - 標示要清楚：2015-25 是「開發期回測」（特徵與 `ridge_alpha` 都在這段決定），2025-26 起才是「未參與開發的期間」。
  - walk-forward 只算 eligible 比賽（`evaluate.py:48`），即時預測卻每場都做。所以公開時要寫出涵蓋率，或另外補上非 eligible 的比賽，不能讓歷史數字因此看起來比較好。
- 不准用最終模型回填歷史當戰績。

## 5. 公開網站
### 5.1 內容
- **首頁**：今明兩天的比賽（台北時間）、模型勝率、預估分差、近 30 天即時戰績。
- **每場一頁**：
  - 賽前顯示預測，加上「模型不考慮傷兵」；
  - 賽後顯示結果與對錯、兩隊本季交手紀錄、兩隊近 10 場走勢，讓賽後頁本身也有價值。
- **每隊一頁**：本季戰績、近期比分、Elo 走勢。
- **方法說明頁**：
  - 模型用什麼、不用什麼（傷兵、盤口、球員數據）；
  - 開發期回測與未參與開發期間的數字分開寫，附基準（例如永遠猜主隊、只用 Elo，都用 `bdl_games` 重算）與樣本區間；
  - 「猜中勝隊」的百分比**不得當標題或 meta description 的賣點**。
- **關於、隱私權、聯絡頁**：
  - 隱私權頁寫清楚：GA4 蒐集什麼、cookie、第三方（Google）、如何停用；日後的 AdSense cookie 也要寫。
  - 台灣個資法的告知要求：未驗證，寫完再確認。
- **footer 與關於頁要有非官方聲明**（條款 §7(f)）：「本站非 NBA 或任何球隊的官方網站，與其無隸屬、贊助或背書關係；比賽資料來自 balldontlie。」
- **拿掉**：讓分、獨贏、大小分面板，ESPN 隊色，球員數據，傷兵面板，任何「ESPN」字樣。
- 隊色改成自己的中性配色。設計只用 `frontend-design` skill（2026-10-29 的指示）。
- **文案規則照舊**：
  - 不寫過盤機率、不寫「看好」、不寫「把握／信心」；
  - 警語必須保留：「非投注建議」「模型會猜勝負，但不比盤口準」「命中率高不等於獲利」「不是穩賺明牌」；
  - 除了警語，不出現賠率、運彩、下注等字眼；
  - 不放任何博弈網站連結。

### 5.2 SEO／GEO
- **每頁**：`<title>`、meta description、canonical、Open Graph、`lang="zh-Hant"`、`robots.txt`、`sitemap.xml`。這些都要**新寫**，現在的 `static_page`／`build_site.py` 一個都沒有。
- **網址**：
  - `/game/{bdl_id}-{away}-{home}/`，全小寫、結尾斜線一致。日期只當顯示欄位，延賽不會讓網址變錯。
  - `/team/{abbr}/`。
- **JSON-LD `SportsEvent`**：成本低就做，**不指望 rich result**（Google 的 Event 結果是為可參加、可購票的活動設計）。
  - 沒有場館資料就不填 `location`，不塞假值。結構化資料必須和頁面上看得到的內容一致。
- **分批收錄**：
  - 第一批放首頁、30 隊頁、方法頁，以及當天和明天的比賽頁；
  - 其他比賽頁先 `noindex`，也不放進 sitemap；
  - 看 Search Console 的收錄與品質訊號，再逐步開放；
  - 不宣稱這樣能「避開」大量產生內容的判定，只是先小量觀察。
- `llms.txt` 不做（目前沒有主流引擎在用）。

### 5.3 代管與網域
- **Cloudflare Pages**，用獨立的 workflow `site_public.yml` 跑 `wrangler pages deploy`。
  - **不改** `site.yml`：`tests/test_site_workflow.py:17-26` 規定 secrets 只能出現在 Build site 那一步，`:35-40` 也有限制。
  - 新 workflow 另寫自己的鎖定測試。
- **需要使用者做的事**：
  - 建立 Cloudflare API token、確認帳號 ID，放進 GitHub secret（要同意）；
  - 在 Pages 專案綁定自訂網域；
  - 在自己的 DNS 加一筆 CNAME。
- **404 頁**：根網域下直接連 `/`，不要沿用 `build_site.py:139-146` 推算 `/repo/` 的寫法。

### 5.4 流量分析與廣告
- **第一階段**：只裝 GA4 和 Search Console，**不放廣告**。廣告版位先預留，程式碼關閉。
- **上廣告前要做完**：
  - 舊站處理（§9）；
  - 改掉「不商業化」規則（要使用者同意）；
  - 隱私權頁補上 AdSense 的部分；
  - 有歐洲流量的話，加同意視窗（CMP）。
  - AdSense 以根網域審核，`ads.txt` 放根網域。這兩點是先前調查的結論，**要在申請時再確認**。

## 6. 分階段與驗證
| 階段 | 內容 | 要使用者同意的事 | 驗證 |
| :- | :- | :- | :- |
| A | `bdl_games` DDL、`ingest_bdl`（daily／backfill／延賽補抓／每週全量）、`load_bdl_key`、`bdl_checks`、解析測試（§1.2 每條規則都有 fixture） | 匯入歷史（寫 DB） | pytest；匯入後列數驗證；quality 檢查 |
| B | `ScoreFeatureBuilder`、無洩漏與延賽測試、重建參考值、gates 寫進 config、{pd10,pd30} 判斷 | — | pytest；ablation 報告存 `docs/handoff/*.json` |
| C | `margin_sc` 訓練、確認段一次、gates 報告、`bdl_backtest`、`bdl_predictions`、`settle_bdl`、`run_public` | 啟用模型、寫預測、拿掉 10.5 門檻 | `evaluate` 改前改後（fs1 與 sc1） |
| D | `webui/public/`、SEO 基礎、方法／關於／隱私頁、隔離測試（SQL 白名單、HTML 不得出現 ESPN） | — | pytest；假資料預覽 |
| E | `site_public.yml` 與它的測試、Cloudflare、子網域、GA4 | 新增 secret、新 workflow、push | 線上檢查；在 Search Console 送出 sitemap |
| F | 看 2～3 個月流量，再決定上廣告（§5.4 的前置條件） | 改「不商業化」規則 | — |

每個階段完成就停下來回報。動到特徵、模型、gates 之前，照 CLAUDE.md 先寫實作計畫，並經過互審。

## 7. 風險
- **條款可能改**：balldontlie 的條款或額度可能改變。緩解：資料存在自己的 DB 與資料 repo；條款允許退訂後保留。
- **NBA 商標**：balldontlie 的授權不代表 NBA 同意。隊名只用文字、不用 logo、有非官方聲明，風險較低但不是零。**站名或網域裡有「NBA」會提高這個風險**（§9）。
- **AdSense 可能判為博弈相關**：內容和運彩相鄰。Google 對線上博弈內容有發布限制，台灣不在允許清單上。可能被拒審，或只能放受限廣告。
- **大量自動產生的頁面**：可能被 Google 判為低價值內容（緩解見 §5.2，不保證有效）。
- **收入**：可能長期很小。台灣 RPM 沒有可靠數據，先前「每千次瀏覽 US$1～2」只是估計，可能偏高，**不應當作決策依據**。

## 8. 不做的事
在公開站做盤口或大小分；為了通過 gate 調整門檻；用最終模型回填戰績；從公開流程讀 ESPN 表。

## 9. 待使用者決定
**已決定（2026-12-16 使用者）**
- 設計 push，開始階段 A。
- 舊 GitHub Pages 站：新站穩定後**直接下架**（舊連結會失效）。
- 站名（2026-12-16 最後決定，取代下一行）：**「NBA勝負預報」**，使用者選定。站名含 NBA，靠 footer 與關於頁的非官方聲明降低誤認；商標面未驗證。
- （舊）站名：**拿掉「NBA」**，但要讓搜尋「NBA 勝率」的人找得到。做法：站名與網域不用 NBA；頁面標題、meta description、內文以描述方式使用「NBA」，例如「今日 NBA 勝率預測｜站名」「湖人 vs 塞爾提克 勝率預測」。這屬於描述性使用，搭配非官方聲明。法律上是否完全沒問題：未驗證。
- Gates：**先看數字再決定**。後果要記錄清楚：門檻不是事先定好的，新模型的啟用判斷有「看了結果才定標準」的偏差。緩解如下：
  - 階段 C 報告時，同時列出 §4.2 提案的判定結果與數字，讓決定看得到依據；
  - 確認段（2025-26 起）只跑一次的規則不變，它的判準照 §4.1 事先寫好。

- 網域（使用者 2026-12-16 提供，依他另一個專案的文件，未登入 Cloudflare 主控台核對）：
  - 網域 `allcorrectlearn.com` 在 Cloudflare 註冊，DNS 也用 Cloudflare；
  - 主站是 A 紀錄，指向 Lightsail 的 43.206.46.233（DNS only）；
  - `mail.` 子網域給 Resend 寄信用。
  - 新站用 Cloudflare Pages：在 Pages 專案的 Custom domains 綁子網域，Cloudflare 會在同一個 DNS 自動建 CNAME 並發 HTTPS 憑證，不需要手動加 A 紀錄、也不需要 certbot。不能動到主站的 A 紀錄和 `mail.` 的紀錄。
  - AdSense 會以根網域 `allcorrectlearn.com` 審核，所以主站的內容與品質會一起被看（見 §5.4、第 10 項）。

**還沒決定**
1. （已決定：子網域 `predict.allcorrectlearn.com`，使用者 2026-12-16）
2. （已決定，見上）
3. 上廣告前，ESPN 研究流程要停掉，還是保留當個人研究。（階段 C 後果：G1b 每週由研究側用 ESPN 重算，ESPN 停了就沒有新的 G1b 列，`margin_sc` 新版本無法升級、模型凍結；現行版本照常預測。要停就得先另訂 gate，需另行核准。）
4. （已決定，見上）
5. （已決定，使用者 2026-12-16，看過階段 B 數字後）：`margin_sc` 採用 §4.2 提案 G1a／G1b／G2'，**拿掉絕對門檻 10.5**（放寬，依據見 `docs/handoff/stage-b-sc1.json`）。
   - 開發期數字：MAE 10.599 ≤ 常數基準 11.700 − 0.25；對 fs1 的 ΔMAE 99% 上界 +0.093 ≤ +0.10（勉強）；Brier 0.2171 ≤ Elo-only 0.2178；斜率 1.08；截距 −0.05。
   - 已知偏差：門檻是看過數字才定的。確認段 2025-26 起只跑一次，判準不變。
6. （已決定，使用者 2026-12-16：同意以「勝率 Brier 差 ≤ 0」取代 cover Brier，記為偏離原規則。）
7. 第一版不做大小分、不做傷兵擋單。
8. 比賽頁分批收錄（`noindex` 策略）。
9. 接不接受「和運彩相鄰」帶來的 AdSense 拒審風險。
10. 根網域的網站：是不是同一個 AdSense 帳號、審核過了沒、內容有沒有和博弈相鄰。
11. 建立 Cloudflare API token 並放進 GitHub secret。

## 10. 修正紀錄（r1 → r2，2026-12-16 紅隊審查）
- **模型統計**：§1.1 改為「ESPN 集合上的參考值」，措辭改成「小幅但穩定變差」，盤口欄補上 n；保留規則沒有盤口會判失敗，明寫改用勝率 Brier 的偏離；{pd10,pd30} 寫清楚算法並當一組判斷；補上確認段只跑一次；gates 改為 G1a、G1b、G2'，並在看數字前寫進 config；`score_suspect` 改送 `margin=None`；延賽洩漏測試；戰績過濾與回測表分開；回測區間要標示。
- **資料流程**：`status` 改三態加原始字串；延賽補抓與每週全量；cursor 分頁；`ensure_schema`；失敗要看得到；`bdl_checks`；season 是起始年；季節不在表內就 raise，季前賽分支刪除；金鑰不進 secrets.toml、只放 header；`run_public` 獨立，不動 `run_daily`；`settle_bdl`；以 bdl 為準。
- **網站合規**：硬規則（SQL 白名單、不准 import ESPN 文案或隊色、HTML 不得出現 ESPN、數字一律重算）；非官方聲明；警語補上「不比盤口準」；每頁寫「不考慮傷兵」；不用百分比當賣點；JSON-LD 降低期待、不放假的 location；分批收錄；網址用 `bdl_id`；獨立 workflow 與測試；舊站處理；隱私權頁內容；CMP；博弈相鄰與站名的風險。

## 附錄 A：§1 的一次性程式
- §1.1：唯讀，在 repo 根目錄用 `.venv/bin/python` 執行。`load_secrets()` 之後跑 `build_feature_table(load_bundles(conn), CONFIG)`，再 `walk_forward(df, "ridge", features=FEATURE_NAMES)` 與 `walk_forward(df, "ridge", features=SCORES_ONLY)`，接著 `feature_ablation.compare(base, cand, load_closing_lines(conn), meta, FEATURE_SEGMENT…, reps=2000, seed=0)`。準確率與盤口 MAE 用同一批比賽計算（排除平手分差與讓分 0 的比賽）。
- §1.2：`data_local/bdl_fetch.py`（抓取）、`data_local/bdl_compare.py`（比對）。這兩支是一次性程式，不進 repo；階段 A 會改寫成正式模組與測試，屆時用正式程式重現這些數字。
