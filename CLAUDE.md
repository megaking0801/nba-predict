# NBA 公開站與小遊戲

## 使用者怎麼工作（先讀這段）
- 使用者不是工程師。回報先講結論，用完整句子。給一個決定好的方案，不要列選項。
- 只有 push、上線、寫正式 DB、對外發文或投稿、花錢、法律風險，以及「安全與營運」列的動作才問使用者。其餘自己決定，並寫下理由。
- 使用者不需要開口要求自我檢查。每次回覆之前，先查證裡面的數字、檔名與說法；沒查證的直接標「未驗證」。
- 請使用者看的每一個頁面，都在 Chrome 各開一個分頁，不要只給連結。
- 使用者已經否決、不要再提：會員、排行榜、逐場猜勝負、付費資料、即時比分、大量產生的薄內容頁、長期經營社群、「連勝闖關」以外的新遊戲。
- 回覆用繁體中文；程式碼、識別字、commit 訊息用英文。

## 這個專案
- **公開站**「NBA勝負預報」https://predict.allcorrectlearn.com ：主要產品。只用 balldontlie 免費方案，只預測勝負，不碰盤口與傷兵。
- **小遊戲**：每日猜球隊（中文 `/guess/`，英文 Five Clues 在 `/en/`）已上線；「連勝闖關」（中文 `/run/`，英文 Ten in a Row 在 `/en/ten-in-a-row/`）的程式在 `webui/public/streak_run/`，產生資料與模擬難度的工具在 `scripts/streak_run/`，上線狀態看 `CURRENT.md`。
- **研究站**（Streamlit＋舊靜態站，ESPN 資料）：2026-12-25 決定停止開發。要動它，或動 `jobs/` 裡兩站共用的特徵、模型、設定之前，先讀 `docs/research-site.md`。排程 `daily_nba.yml` 照跑；第一次亮紅燈時不修，告訴使用者，取得當下同意後停用。

定位是數據預測與娛樂，**不是投注建議**。高命中率不等於能獲利，介面與文案要維持這個誠實立場。

**現況與下一步只寫在 `docs/handoff/CURRENT.md`**，接手先讀它，每次收工覆寫。AdSense、Bing 通知、`public_clock` 調時間、Cloudflare 金鑰這類等待事項與期限也在那裡，做完才能刪。帶日期的檔案只放不會再變的結果，唯一例外是 `2026-12-18-public-site.md`，它的頁面表要跟著網站更新。

## 指令
程式 repo https://github.com/megaking0801/nba-predict 是公開的；資料 repo https://github.com/megaking0801/nba-predict-data 是私有的，clone 在 `data/`（本 repo 的 `.gitignore` 擋住）。
新環境先 `gh auth login`，clone 程式 repo 後跑 `scripts/setup.sh`（自動 clone／更新資料 repo、建 venv、裝依賴、問一次 `DATABASE_URL`）；之後用 `scripts/run.sh <模組> [參數]` 帶著 secrets 跑只讀 job。
```bash
python -m pytest tests -q               # 測試，約 2 分半到 3 分半，需在 repo 根目錄執行
python scripts/preview_public_site.py   # 不用 DB，用假資料產生公開站預覽到 data_local/site-public-preview/
scripts/run.sh webui.public.build --out site_public  # 從 DB 產生公開站（只讀連線；site_public/ 不提交）
python scripts/preview_public_site.py --mode season  # 同上，用整季假資料，約半分鐘；含 /guess/、/run/ 與 /en/ 全部頁面
scripts/run.sh scripts.streak_run.make_data          # 重算「連勝闖關」的牌與對手，寫進 webui/public/streak_run/data.json
node scripts/streak_run/sim.js 400 normal            # 模擬難度；normal 可換成 daily、late、tasks
node scripts/streak_run/daily_table.js check         # 複查每日題目難度，約 1 分鐘；不加 check 會重新挑題並改掉今天的題目
```

## 架構：公開站
頁面清單、排程、搜尋引擎設定見 `docs/handoff/2026-12-18-public-site.md`；文案與設計規則見 `webui/public/CLAUDE.md`（讀寫那個資料夾的檔案時會自動載入）。
- `jobs/run_public.py`：`ingest_bdl` → `settle_bdl` → `predict_bdl`。模型由 `train_sc` 訓練，特徵在 `score_features.py`，DDL 在 `bdl_schema.py`（刻意不放進 `jobs/schema.py`）。只碰 `public.bdl_*`。
- `webui/public/`：`queries.py`（唯一的 SQL）→ `pages.py` 等頁面模組 → `build.py`。不准 import 研究站的程式，由 `tests/test_public_isolation.py` 檢查。
- `site_public.yml`：建置並部署到 Cloudflare Pages。**合併進 main 就等於上線**：動到 `webui/public/`（含裡面的 `CLAUDE.md`）、公開站測試、`requirements.txt` 等路徑會立刻部署，其他改動在下一次 `public_daily` 跑完後也會上線。推分支不會部署。部署後用 IndexNow 通知 Bing 有變動的網址（`scripts/indexnow_payload.py` 比對線上 `/indexnow-state.json` 的頁面雜湊；失敗只警告，不擋部署）。`site.INDEXNOW_KEY` 本來就是公開的，不是密鑰。
- Cloudflare 會擋 Python `urllib` 預設的 User-Agent（403），程式抓自己的網站要自訂。

## 不能違反的規則
**安全與營運**
- 不讀、不印、不 commit `.streamlit/secrets.toml` 與 `data_local/*.key`（已在 `.gitignore` 與 `settings.json` 的 deny）。
- 未經同意，不跑會寫入 DB 的 job、不手動觸發 workflow_dispatch、不啟用或停用 workflow、不 push、不 force push、不 merge。每次都要當下問，之前同意過不算。所有環境共用同一個正式 Supabase。
- 公開站會寫入 DB 的 job（`run_public`、`ingest_bdl`、`predict_bdl`、`settle_bdl`、`train_sc`、`g1b_check`）由 `public_daily.yml`、`public_weekly.yml`（沒有排程，只能手動觸發，要先問）執行，不在本機跑；`backtest_bdl`（重建回測表）與 `sc_confirm --confirm`（不可逆）也會寫入，只在使用者同意時手動跑；`train_sc --dry-run` 與 `g1b_check --dry-run` 不寫入。
- 研究站會寫入 DB 的 job（`schema`、`ingest_*`、`backfill`、`settle`、`snapshot_*`、`predict_daily`、`predict_history`、`train`、`calibrate`、`run_daily`）由 `daily_nba.yml` 執行，不在本機跑。不確定會不會寫入的 job，當作會寫入。
- 新依賴必須能在 Streamlit Cloud 建置（`lxml` 曾因此被移除，見 commit 64231f3）。`requirements.txt` 版本維持固定。
- 這個 repo 是公開的。流量數字、帳號細節與私人紀錄寫在資料 repo 的 `notes/`，不寫進這裡。

**資料與模型**
- 特徵先 `emit` 再 `update`；校準與驗證只用時間順序切分；不用最終模型回填歷史當戰績；隊名走 `require_abbr`；參數只改 `jobs/config.py`。動任何模型或特徵檔（含 `score_features.py`、`train_sc.py`、`ratings.py`）先讀 `docs/research-site.md`。
- 時間：DB 存 UTC；比賽日用 ET；台北時間只出現在 App 顯示層。
- schema 變更只做可重複執行、只新增的 migration（`ADD COLUMN IF NOT EXISTS`）。view 的新欄位只能加在最後。
- 不為了通過 gate 而放寬門檻。要放寬，先報告原因與 `evaluate` 改前改後的數字。
- 抓取成本高（要連網路或花時間）的衍生資料，存成 `.gz` 放 `data/`，在**資料 repo** commit 並 push，不放 `data_local/`、不進程式 repo。換電腦 `setup.sh` 會自動帶下來，不用重抓。單檔壓縮後超過約 10 MB 先問使用者。`data_local/` 只放暫存或含密鑰的東西。
- 公開站只用 balldontlie 免費方案，不加要付費的來源。

## 工作流程
- 不使用 plan mode（使用者 2026-10-26 明確指示：不要為了核准計畫停下來等）。動到特徵、模型、schema、gates、picks 之前，先寫設計與實作計畫，交給 `reviewer` 子代理審過再實作。
- 新功能要補測試。除錯先找根因，不要壓掉錯誤訊息。
- 交接要能換電腦接手：收工前寫好 `docs/handoff/CURRENT.md`，程式 repo 與資料 repo 都 commit 並 push（push 仍須使用者同意）。只有在 `scripts/setup.sh`、`requirements.txt` 或資料 repo 的結構有變時，才在乾淨的 clone 驗證。
- commit 訊息簡短說明做了什麼與原因。不要改動已被追蹤的 `tests/__pycache__/*.pyc`（待清理）。
- 對話被壓縮時保留：已修改的檔案清單、測試指令、尚未解決的問題。
- 本檔目標 90 行以內，只放讀程式碼猜不到的內容。每月第一次對話，檢查本檔有沒有過期或互相矛盾的內容。

## 完成前驗證
先驗證再回報。貼出實際執行的指令與輸出，不要只說「應該可以」。測試失敗就照實貼出輸出，不要說成功；引用的數字、行號、檔名，回頭對照原始碼再說。

| 改了什麼 | 要做什麼 |
| :- | :- |
| 任何 `.py` | `python -m pytest tests -q` |
| `webui/public/` | 跑 `python scripts/preview_public_site.py`，在 Chrome 用電腦寬度與 390 px 寬各看一次改到的頁面 |
| schema / SQL | 說明是否可重複執行；沒有真的跑過就明說「未驗證」 |

- 預設的假資料預覽沒有 `/guess/`、`/hardest/`、`/overrated/` 與 `/en/`，看這幾頁要加 `--mode season`，再用 `python -m http.server` 開（站內連結與字型是絕對路徑，直接開檔案會壞）。
- 公開站的頁面與資料層有測試（`tests/test_public_*.py`）。`tests/test_public_run.py` 會用 Node 把「連勝闖關」從頭玩到尾。`scripts/game_prototypes/` 是停用的舊樣品，沒有測試。
- `.claude/hooks/pytest_gate.py` 是 Stop hook：有 `.py` 變更時自動跑 pytest，失敗會擋一次結束。

## 子代理與模型分工
- 預設在主對話做。只有要讀很多檔案的唯讀調查、會產生大量輸出（log、測試）、可平行的獨立工作、需要全新視角的審查，才開子代理。小修改、需要來回討論的事不要開，子代理冷啟動而且吃同一份用量。
- 專案子代理在 `.claude/agents/`：`explorer`（haiku，唯讀）找定義與用法、摘要 log；`builder`（sonnet）做一般修改；`reviewer`（opus，唯讀）審查 diff。動到模型、統計、洩漏、校準、gates，或跨檔重構、原因不明的除錯，都交給 `reviewer`。
- 開子代理時，在 prompt 裡重述關鍵規則；內建的 Explore 與 Plan 不會載入本檔。
