# 階段 E 實作計畫（r2）：公開站部署（Cloudflare Pages）、排程、GA4／Search Console、舊站轉址

日期：2026-12-16（台北）。狀態：計畫，待主線／支線互審。不寫程式、不寫 DB、不 commit、不 push、不觸發 workflow。
依據：設計 `docs/superpowers/specs/2026-12-16-public-site-balldontlie-design.md` §5.3、§5.4、§6 E、§9；階段 C／D 計畫；現有 `.github/workflows/{daily_nba,site}.yml`、`tests/test_site_workflow.py`。
r2 納入紅隊 11 項與使用者決定：Cloudflare Pages（不改 Workers）；公開模型由 DB 決定（移除 `vars.PUBLIC_MODEL`）；`g1b_check` 放 `public_weekly` 為接受的隔離例外；Search Console 用 URL-prefix＋HTML 標籤；暫沿用現有 `DATABASE_URL`，唯讀 role 為選用步驟；舊站連續 7 天成功後改放轉址頁。

## 0. 已查到的現況
- `site.yml`：DB secrets 只在 `Build site` 一步；`pages: write`、`id-token: write` 只在 deploy job；`workflow_run` 觸發 `daily_nba`；build 跑完整 `pytest tests -q`（:60-61），**是目前 repo 唯一在 push 時跑全套測試的 CI**。
- `daily_nba.yml`：job 層 `env` 把全部 SUPABASE／`DATABASE_URL`／`ODDS_API_KEY` 給每一步；concurrency `daily-nba`；`keepalive` 只重新啟用它自己，觸發判斷用 `github.event.schedule == '0 12 * * 1'`（:234）。
- 已落地：`webui/public/build.py`（`connect_readonly()` 用 `set_session(readonly=True)`；無 meta 輸出、無 `_headers`）、`jobs/run_public.py`、`jobs/bdl_http.py`、`jobs/bdl_schema.py`；`.gitignore` 已含 `site_public*`。
- **`jobs/predict_bdl.py`（已讀）**：寫入前只取 `is_target`＝`status=='scheduled'` 且（`tipoff_utc` 為 NULL 或 `> now`）（`score_features.py:199-201`）；已開賽的比賽不是目標，**不寫入**；只有「開賽超過 `PLACEHOLDER_GRACE` 的占位」會以 `ignored stale` 印 log，剛開賽的不會被特別記錄（可在 C 補一行 log，非必要）。第二層保護在 view：`bdl_v_live_record` 要求 `p.predicted_at < g.tipoff_utc`（`bdl_schema.py:225-226`）。無 active 模型時印 `no active model (or decision none): nothing written` 並回傳（不 raise），所以 `decision=none` 時 `run_public` 仍 ingest、settle，結束碼 0。
- **`jobs/train_sc.py`（已讀）**：`--model` 預設 `margin_sc`，`decision` 不符就 refuse（:59-61）；沒有「自動依 decision 選模型」。要移除 `PUBLIC_MODEL`，需 C 的**後續小改**：新增 `--model auto`（讀 `confirmation_state()["decision"]`；`none` 或確認段未完成時印訊息、結束碼 0、不寫）。weekly 只用 `--model auto`（§2）。
- **bdl 請求量（`ingest_bdl.py:37,157-163`、`bdl_http.py:14-17,56-70`）**：窗口＝ET 今天 −3～+2（6 天，單次 `dates[]` 查詢，約 1～2 頁）；整季重抓在 ET 週一、`--full`、或有「過去仍非 final」時觸發（約 1,300～1,400 場／每頁 100＝約 14 頁，**頁數為估計**）。間隔 12.5 秒。無 429 的最壞情況約 16 次×12.5 秒＝約 3.5 分鐘；每次 429 睡 60×n 秒（連續 6 次才放棄，單一請求最多睡 900 秒後 raise）。若每頁各遇一次 429＝多約 16 分鐘，總計約 20 分鐘；單頁連續 429 到放棄約 15 分鐘後整個 ingest 失敗。因此 `public_daily` `timeout-minutes: 45`（14 頁各遇一次 429 仍在內；pip、測試、predict 另算約 5 分鐘）。
- Cloudflare 文件（2026-12-16 讀取）：Direct Upload＋CI 官方範例用 `cloudflare/wrangler-action@v4`、`pages deploy <dir> --project-name=…`，token 權限 Account › Cloudflare Pages › Edit：https://developers.cloudflare.com/pages/how-to/use-direct-upload-with-continuous-integration/ 。npm `wrangler@latest` 為 4.174.0，`engines.node >= 22.19.0`。Direct Upload 專案不能轉 Git 整合；Wrangler 上限 20,000 檔、單檔 25 MiB；production branch 建立時決定、儀表板不能改（要 API PATCH），`--branch` 不符會變 preview（https://developers.cloudflare.com/pages/get-started/direct-upload/ ）。免費版自訂網域 100 個（https://developers.cloudflare.com/pages/platform/limits/ ；Direct Upload 是否計入每月 500 次 build：未查到）。文件建議新靜態站改用 Workers Static Assets；使用者決定維持 Pages，Pages 未標示棄用。

## 1. 假設（失敗點，交給紅隊）
- A1：D 的 `webui.public.build` 與 C 的 `run_public` 可在 Actions 執行（目前只在本機檔案層級核對，Actions 環境未驗證）。
- A2：`build.py` 只 import `jobs.config`、`jobs.db_utils`、`jobs.teams`（已核對 import）；push 路徑清單據此，測試鎖清單。
- A3：排程延遲 3～4 小時（CLAUDE.md 觀察值）適用新 workflow；沒有保證，也可能整次略過。
- A4：Actions 分鐘數對 public repo 不限（未再查證）；Cloudflare 每日部署次數上限未查到。
- A5：`predict.allcorrectlearn.com` 目前無 DNS 紀錄、無擋 Cloudflare 的 CAA（使用者未登入核對，§5 步驟 0 檢查）。

## 2. 公開每日／每週流程（獨立 workflow，不改 `daily_nba.yml`）
理由：`daily_nba` 的 job 層 env 會把全部 secret 給每一步；ESPN 步驟失敗會使後續 step 預設被跳過；`daily-nba` 串行佇列與 90 分鐘上限會拖住公開流程；ESPN 流程日後可能停掉（設計 §9.3）；公開側失敗也不應讓 ESPN 的 `jobs.quality` 紅燈混淆。代價只是多一次 runner 啟動。`tests/test_public_pipeline_workflows.py` 鎖：`daily_nba.yml`、`site.yml` 不得出現 `BALLDONTLIE`／`run_public`／`site_public`。

**`public_daily.yml`**（name `public_daily`；**無 `pull_request*` 觸發**，測試鎖定；觸發只有 `schedule`、`workflow_dispatch`）
- `20 7 * * *`（主跑）：NBA 最晚一場約 05:30（EDT）～06:30（EST）UTC 結束，留約 1 小時給 bdl 標 `Final`。名目台北 15:20；延遲 3～4 小時則落在 10:20～11:20 UTC＝台北 18:20～19:20。這一跑負責結算昨日、預測 ET 今明兩天（C §4）。
- `20 12 * * *`（補跑，原 15:20 提前）：延遲 3～4 小時落在 15:20～16:20 UTC。最早的週末午場約 12:00 ET＝16:00 UTC（EDT）／17:00 UTC（EST）：EST 季節來得及；EDT 季節最壞延遲仍可能略晚於最早一場——**不補救**：已開賽的比賽不是 `is_target`、不寫入，view 也要求 `predicted_at < tipoff_utc`，所以晚了只是少一筆賽前預測，不會寫出偽賽前預測（戰績涵蓋率誠實反映）。主跑已涵蓋當天與明天，補跑主要接住改期、開賽時間變動與主跑被略過。冪等（C 的 UNIQUE＋`ON CONFLICT DO NOTHING`）。
- `40 12 * * 1`（keepalive 專用，週一）：仿 `daily_nba.yml`。`run` job 設 `if: ${{ github.event.schedule != '40 12 * * 1' }}`（含手動觸發＝`schedule` 為空，照樣執行）；`keepalive` job（`permissions: actions: write`）設 `if: ${{ github.event.schedule == '40 12 * * 1' }}`，用 `gh api -X PUT repos/…/actions/workflows/public_daily.yml/enable`。「重新啟用能重置 60 天計時」**未驗證**（同 CLAUDE.md）。`public_weekly` 啟用排程後同樣自帶 keepalive。**此外**因 `site_public` 的 push 與公開資料都不算 repo 活動，約 50 天人工跑 `gh workflow list` 確認三個新 workflow 仍 active（寫進交接文件）。
- 單一 job `run`：checkout → Python 3.11 → `pip install -r requirements.txt` → 公開測試子集（`tests/test_bdl_isolation.py tests/test_sc_predict.py tests/test_public_*.py`）→ `python -u -m jobs.run_public`（此步才有 `BALLDONTLIE_API_KEY`、`DATABASE_URL`）。`timeout-minutes: 45`（§0 估算）。`permissions: contents: read`。
- concurrency `group: public-pipeline`、`cancel-in-progress: false`；**手動觸發也在同一 group**（`public_weekly`、`site_public` 的 build 也用它，§3）。注意 GitHub 的 group 只保留一個 pending：新 pending 會取代舊 pending，所以「手動 dispatch 排隊時被後來的排程取代」可能發生；接受，因冪等且下一跑會補上（弱點段記錄）。
- **模型 `none`**：`run_public` 照常 ingest＋settle，predict 不寫列、結束碼 0；`site_public` 照常建置（D 的 `none` 模式只顯示賽程與比分）。模型模式由站的 `bdl_model_registry` active 列／`bdl_v_model_mode` 讀出，**workflow 不傳任何模型變數**。

**`public_weekly.yml`**（name `public_weekly`；無 `pull_request*`；**第一版只有 `workflow_dispatch`，沒有 `schedule`**）
- 輸入 `activate`（boolean，預設 false）。步驟：`g1b_check`（讀 ESPN／fs1，寫 `bdl_gate_checks`）→ `train_sc --model auto`（`if: ${{ !cancelled() }}`，`g1b_check` 失敗時 `train_sc` 因 fail closed 不升級）；`--activate` 只在 `inputs.activate == true` 或事件為 `schedule` 時附加。
- 之後要加 cron（建議 `30 16 * * 1`，晚於 ESPN 週一 12:00 重訓含 4 小時延遲）是**獨立的同意項目**（§8 第 8、9 項）；加 cron 的 commit 本身就是同意紀錄，測試鎖「cron 存在時必須同時有 keepalive」。
- `g1b_check` 讀 ESPN：使用者已接受為公開／研究隔離的例外（記入交接文件）；它不使用 `BALLDONTLIE_API_KEY`。
- 同一 concurrency group；`timeout-minutes: 30`（`g1b_check` 與 `train_sc` 執行時間未量測，**未驗證**，首次手動跑後依實測調整）。
- `backtest_bdl`、`sc_confirm`、`sc_power` 不排程（一次性、需同意）。
- 依賴 C 後續：`train_sc --model auto`（§0）。

## 3. `site_public.yml`（新檔；不改 `site.yml`；**部署不是 CI**）
**觸發**：`workflow_run`（`workflows: ["public_daily", "public_weekly"]`，`types: [completed]`，成功失敗都建置，首頁有資料更新時間）；`workflow_dispatch`（`target`：choice `main`／`preview`，預設 `preview`；`deploy`：boolean，預設 true）；`push` 到 `main`，路徑 `webui/public/**`、`jobs/teams.py`、`jobs/config.py`、`jobs/db_utils.py`、`requirements.txt`、`.github/workflows/site_public.yml`、`tests/test_public_*.py`、`tests/test_site_public_workflow.py`。不設 `pull_request*`、不設自己的 `schedule`。`workflow_run`／`push` 一律部署到 production 分支 `main`。
**頂層** `permissions: contents: read`；全檔無 `write`、無 `id-token`。**不用 workflow 層 concurrency**，改 job 層：`build` 用 `public-pipeline`（與資料流程互斥，建置期間不會讀到寫到一半的資料；`cancel-in-progress: false`），`deploy` 用 `pages-public`。
**job `build`**（15 分鐘）：checkout（不指定 `ref`）→ Python 3.11 → `pip install -r requirements.txt`＋`pytest==9.1.1` → 公開測試子集（**完整 pytest 交給 `ci.yml`**，§4）→ 步驟 `Build public site`（**唯一**掛 DB secret：`DATABASE_URL: ${{ secrets.DATABASE_URL }}`；指令 `python -m webui.public.build --out site_public --meta-out build_meta.json`）→ 步驟 `Read data age`（無 secret；把 `build_meta.json` 的 `data_age_hours` 寫入 `GITHUB_OUTPUT`，成為 job output）→ `upload-artifact`（`site-public`，`retention-days: 1`，`if-no-files-found: error`）。
- **一致快照（階段 D 後續小改，`webui/public/build.py`）**：`connect_readonly()` 改為 `conn.set_session(isolation_level="REPEATABLE READ", readonly=True)`（等同 `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY`），須在第一條查詢前設定；整個 build 在同一快照內，首頁、各比賽頁、方法頁不會因中途資料更新而互相矛盾。兩層保障：快照（連線層）＋build 用 `public-pipeline` 互斥（排程層）。測試用 fake conn 斷言該設定與 `--meta-out` 內容。
- 唯讀 role（**選用，需同意**，§8 第 3 項）：只 SELECT 5 個 `bdl_*` 物件，產生 `PUBLIC_SITE_DATABASE_URL` 後把此步 secret 名稱與測試一併改。Supabase pooler 的使用者名稱格式未驗證。現階段沿用 `DATABASE_URL`（讀寫權限進入 build 步驟，與 `site.yml` 現況同）。
**job `deploy`**（`needs: build`；10 分鐘；**不 checkout、不接觸 DB secret**）：
- `if: ${{ github.event_name != 'workflow_dispatch' || inputs.deploy }}`（逐字，測試鎖定）：只有手動且 `deploy=false` 才跳過；排程、`workflow_run`、`push` 一律部署。
- `download-artifact` → 步驟 `Verify artifact`（`test -f site_public/_headers`、`robots.txt`、`sitemap.xml`、`404.html`，缺任一就失敗；`upload-artifact@v4` 預設不含「點開頭」的隱藏檔，`_headers` 底線開頭不受影響，**但日後若要放 `.well-known/` 會被丟掉**，此步驟順便防呆）→ `setup-node`（Node 22）→ 步驟 `Deploy to Cloudflare Pages`（**唯一**掛 `CLOUDFLARE_API_TOKEN`、`CLOUDFLARE_ACCOUNT_ID`）：`cloudflare/wrangler-action@<完整 40 碼 SHA> # v4.x.y`（實作時查最新 v4 並核對 SHA）、`wranglerVersion: "4.174.0"`（實作時重查，用已測試的精確版本，不用 `latest`）、`command: pages deploy site_public --project-name=allcorrectlearn-predict --branch=$TARGET_BRANCH --commit-dirty=true`（`TARGET_BRANCH` 由 choice 輸入經 `env` 傳入，不內插進 shell）；不傳 `gitHubToken`，所以不需要 `deployments: write`；`WRANGLER_SEND_METRICS: "false"`。備援：`npx --yes wrangler@4.174.0 pages deploy …`。
- **殘留風險（承認）**：action 會在 runtime 用 npm 安裝 wrangler，**版本 pin 不鎖 transitive 依賴**，這些程式能讀到該步的 token。緩解：deploy job 不 checkout、不含其他 secret、token 權限只有 Pages:Edit；可選升級＝repo 內放 `package.json`＋lockfile 並用 `npm ci`（不預設，需使用者同意新增檔案）。
**job `freshness`**（`needs: build`，與 `deploy` 並行，不擋部署；無 secret）：`data_age_hours > 36` 就失敗。**選「建置照常部署＋獨立紅燈」而非「讓 build 失敗」的理由**：build 失敗會連帶擋掉程式修正、結果更新，等於資料已過期時網站又不能更新；而過期的站已經在線上，紅燈（Actions 通知）的目的是警報，不是阻擋。36 小時＝兩次主跑都沒更新（`bdl_games` 的 `max(fetched_at)`）；因為首頁已顯示資料更新時間，使用者也看得到。階段 D 後續小改：`build.py` 增加 `--meta-out`（寫 `data_age_hours`、頁數、indexable 數；不含秘密）。
- 同樣的後續小改：`build.py` 輸出 `_headers`（`https://:project.pages.dev/*` 與 `https://:version.:project.pages.dev/*` 加 `X-Robots-Tag: noindex`，https://developers.cloudflare.com/pages/configuration/headers/ ）；D 的「無外部 URL」測試要容許。

**鎖定測試 `tests/test_site_public_workflow.py`（純文字，不 import yaml，仿 `test_site_workflow.py:17-26`）**
- `secrets.` 只能出現在兩個指定步驟：`DATABASE_URL` 僅 `Build public site`、`CLOUDFLARE_*` 僅 `Deploy to Cloudflare Pages`；`build` job 內無 `CLOUDFLARE`，`deploy` job 內無 `DATABASE_URL`；全檔無 `BALLDONTLIE`、`SUPABASE_`、`ODDS_API_KEY`、`daily_nba`。
- 無 `ref:`／`head_sha`、無 `pull_request`／`pull_request_target`、無自己的 `schedule`；`: write` 0 次、無 `id-token`、頂層 `contents: read`。
- `workflow_run` 清單恰為兩個名稱；`workflow_dispatch` 含 `target`、`deploy`；push 路徑逐項；`deploy` 的 `if:` 逐字等於上列字串、`needs: build`；`freshness` 存在且無 `needs: deploy`、閾值 `36`。
- job 層 concurrency：`build` 為 `public-pipeline`、`deploy` 為 `pages-public`、皆 `cancel-in-progress: false`，且無 workflow 層 concurrency。
- `wrangler-action@` 後接 40 碼十六進位；`wranglerVersion` 為精確 `\d+\.\d+\.\d+`；其他 `uses:` 皆 `@vN`；部署指令含固定 `--project-name=`、`--branch=`、目錄 `site_public`；build 指令逐字；`Verify artifact` 檢查 `_headers`；timeouts；Python 3.11；pytest 不在 `requirements.txt`。
- `tests/test_public_pipeline_workflows.py`：`BALLDONTLIE_API_KEY` 僅在 `public_daily.yml` 的 `run_public` 步驟；`public_daily`／`public_weekly` 無任何 `pull_request*`；兩者與 `site_public` 的 build 同用 `public-pipeline`；`public_weekly` 無 `vars.PUBLIC_MODEL`（全 repo grep 為 0）；`public_weekly` 無 `schedule` 時才允許無 keepalive。

## 4. `ci.yml`（新檔，**必須先於停用 `site.yml`**）
- 觸發 `push`（所有分支）＋`pull_request`，**無 path filter**；`permissions: contents: read`；全檔無 `secrets.`（fork PR 也安全）；Python 3.11、`pip install -r requirements.txt`＋`pytest==9.1.1`、`python -m pytest tests -q`、`timeout-minutes: 15`；concurrency 依 ref、`cancel-in-progress: true`（這是 CI，不是部署）。需要 DB 的測試自動 skip（無 DB）。
- 測試 `tests/test_ci_workflow.py`：無 `secrets.`、無 `paths`、含 `pull_request` 與 `push`、指令為完整 pytest。
- 上線順序：`ci.yml` 在 `main` 上成功一次，才可停用 `site.yml`（§7）。

## 5. Cloudflare 設定（使用者自己做；我不登入、不代做）
0. 備份 DNS：`allcorrectlearn.com` › **DNS** › **Records** › **Import and Export** › **Export DNS records**。確認沒有 `predict` 既有紀錄、無擋 Cloudflare 的 CAA（Cloudflare 文件：需允許 letsencrypt.org、pki.goog、ssl.com）。
1. 建專案：本機 `npx wrangler login` → `npx wrangler pages project create allcorrectlearn-predict --production-branch=main`（旗標：https://developers.cloudflare.com/workers/wrangler/commands/pages/ ；名稱被占用就換並同步改 workflow 與測試）。儀表板替代：**Workers & Pages** › **Create application** › **Drag and drop your files**；此路徑無法指定 production branch，首次部署後到 **Deployments** 確認標示 Production。
2. API token（https://developers.cloudflare.com/fundamentals/api/get-started/create-token/ ）：Manage account › **Account API tokens** › **Create token** › **Start from scratch** → 名稱 `gh-actions-pages-deploy` → **Start with an Account policy** › Include › 只選這個帳號 → 權限 **Account › Cloudflare Pages › Edit**（只此一項）→ TTL 1 年 → 不設 IP 過濾（runner IP 不固定）→ **Create token** 立即複製。**限制：Pages:Edit 是帳號層級，無法限定單一專案，等於能改這個帳號的所有 Pages 專案**（此帳號若另有 Pages 專案要先知悉）。**輪替**：到期前 30 天提醒；流程＝建新 token → 更新 GitHub secret → 手動跑一次 `site_public`（`target=preview`）確認 → 在 Cloudflare 刪舊 token；懷疑外洩立即刪除。
3. Account ID：**Workers & Pages** 頁 Account Details › 複製（https://developers.cloudflare.com/fundamentals/account/find-account-and-zone-ids/ ）。
4. GitHub secrets（需同意；使用者自己貼，我不經手）：repo **Settings › Secrets and variables › Actions**：`CLOUDFLARE_API_TOKEN`、`CLOUDFLARE_ACCOUNT_ID`、`BALLDONTLIE_API_KEY`（`DATABASE_URL` 已有）。不設任何 repo variable。
5. 自訂網域（https://developers.cloudflare.com/pages/configuration/custom-domains/ ）：先完成**第一次成功部署**；專案 › **Custom domains** › **Set up a custom domain** › `predict.allcorrectlearn.com` › Continue → Cloudflare 在同一 zone 自動新增 `predict` CNAME → `allcorrectlearn-predict.pages.dev` 並自動簽 HTTPS。**不要手動先加 CNAME**（會 522）。
6. 確認沒動到根 A 與 `mail.`：再 Export 一次，與步驟 0 diff，只應多一筆 `predict` CNAME。根 A（43.206.46.233，DNS only）與 `mail.` 逐字不變。
7. HTTP→HTTPS：新 CNAME 預設 Proxied；zone 的「Always Use HTTPS」是否已開未知，驗證 `curl -I http://…`；沒開就加只比對 host `predict.allcorrectlearn.com` 的 Redirect Rule，不改全站設定（需同意）。

## 6. GA4 與 Search Console
- **GA4**：`webui/public/site.py` 常數 `GA_MEASUREMENT_ID = ""`，空字串＝完全不輸出追蹤碼。非空時 `seo.head()` 在 `<head>` 輸出官方 gtag 兩段（`googletagmanager.com/gtag/js?id=…` 與 `config`），ID 先驗 `^G-[A-Z0-9]{6,12}$`，不合就 raise。使用者在 GA 後台建資源與資料串流、提供 Measurement ID（公開資訊）後才填。後台設定由使用者做：資料保留期、關 Google signals、不啟用廣告個人化。安裝文件 https://developers.google.com/tag-platform/gtagjs/install （未逐頁核對）。D 的「無外部 URL／無 `<script src`」煙霧測試參數化：ID 空＝零腳本；非空＝恰一個 gtag 腳本、外部網域只有 `googletagmanager.com`。
- **隱私權頁**內容由 `GA_MEASUREMENT_ID` 決定（空：D 骨架「不使用追蹤」；非空：GA4 條文），測試鎖「ID 非空卻寫不使用追蹤」會失敗。條文含：蒐集項目、cookie（`_ga`、`_ga_*`）、第三方（Google）、停用方式、保留期、聯絡方式、更新日期；Google 對 IP 的處理說法與台灣個資法告知／同意要求**未驗證**，定稿前請使用者確認。
- **Search Console**（https://support.google.com/webmasters/answer/9008080 ）：**URL-prefix** 資源 `https://predict.allcorrectlearn.com/`，用 **HTML 標籤**驗證：`site.py` 常數 `GSC_VERIFICATION_TOKEN = ""`（空＝不輸出 `<meta name="google-site-verification">`；非空時驗格式並只輸出於 `<head>`，不動 DNS）。取得驗證碼後我才改常數並走一次互審＋push，再回 Search Console 按驗證。**Sitemaps** 頁填 `sitemap.xml` 送出（單檔上限 50,000 URL／50 MB；送出只是提示：https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap ）。
- 本階段不放廣告，不改「不商業化」規則（階段 F）。

## 7. 舊 GitHub Pages 站：改放轉址頁（取代原「取消發布」）
**期間**：新舊兩站**並行發布**（`site.yml` 每次 `daily_nba` 完成仍會更新舊站），直到下列條件成立。**條件**：新站連續 7 天 `public_daily`＋`site_public`（含 `freshness`）皆成功；§9 全過；Search Console 已收 sitemap 且無錯誤；`ci.yml` 在 `main` 成功過。
**順序**
1. `ci.yml` 已綠（§4）。
2. `gh workflow disable site.yml`（需同意）；否則之後 `daily_nba` 完成又會覆蓋轉址頁。
3. 新增 `old_site_redirect.yml`（只有 `workflow_dispatch`；`pages: write`＋`id-token: write` 僅在 deploy job；環境 `github-pages`；不接 secret、不連 DB）：產生兩個靜態檔後以 `actions/upload-pages-artifact`／`deploy-pages` 發布——`index.html` 與 `404.html`，內容只有中性說明「本站已搬到 https://predict.allcorrectlearn.com/」、一個連結、`<meta http-equiv="refresh" content="0; url=https://predict.allcorrectlearn.com/">` 與指向新站的 `canonical`；**不含任何 ESPN 字樣與舊資料**。`404.html` 讓舊站任何深層網址也導向新站首頁。測試 `tests/test_old_site_redirect_workflow.py`：無 secrets、含 refresh 目標與 canonical、不含 `ESPN`。
4. 使用者核可後手動觸發一次；用 `curl -sI` 驗證舊首頁與一個舊深層網址的內容。
**會壞／限制**：GitHub Pages 對深層路徑回的是 **404 狀態碼**加 `404.html` 內容，瀏覽器會跳轉，但搜尋引擎看到 404、不會當 301（Pages 無法做 301，**不保證保留權重**）；舊站的資料頁與書籤全部失去內容；`site.yml` 附帶的「過期提示」警報（CLAUDE.md）消失，以 Actions 紅燈與 Streamlit 取代，需告知使用者；搜尋引擎快取不會立刻消失。Streamlit 研究 app 不受影響。
**回滾**：停用 `old_site_redirect.yml`（或不再觸發）→ `gh workflow enable site.yml` → 手動 dispatch `site.yml` 重新發布舊內容。刪除 `site.yml`、`tests/test_site_workflow.py`、`webui/build_site.py` 另案、另行核准（Streamlit 仍用 `webui/render.py`、`queries.py`，不可刪）；`CLAUDE.md` 第 33 行屆時更新。

## 8. 需要使用者同意的動作（逐項；沒有同意就不做）
1. GitHub secrets：新增 `CLOUDFLARE_API_TOKEN`、`CLOUDFLARE_ACCOUNT_ID`、`BALLDONTLIE_API_KEY`（使用者自己貼）。
2. 新增 workflow 與測試：`site_public.yml`、`public_daily.yml`、`public_weekly.yml`、`ci.yml`、（日後）`old_site_redirect.yml`；不改 `site.yml`／`daily_nba.yml`。
3. **選用**：在正式 Supabase 建唯讀 Postgres role（SELECT only、5 個 `bdl_*` 物件），逐字貼 SQL 給使用者核可，並新增 `PUBLIC_SITE_DATABASE_URL`。
4. `git push`；`schedule`／`workflow_run` 只在預設分支生效，要上線須合併到 `main`（我不 merge，除非使用者說）。push 到 `main` 會立刻觸發 `ci.yml`、`site_public`（push 路徑）與舊 `site.yml`（`webui/**`）。
5. 手動 `workflow_dispatch`：`site_public`（先 `target=preview`，再 `main`）；首次 `public_daily`（寫 `bdl_games`、`bdl_predictions`、UPDATE 結算欄位）。
6. 啟用 `public_daily` 排程（含 keepalive cron）。
7. `public_weekly` 手動跑 `g1b_check`（INSERT `bdl_gate_checks`）與 `train_sc --model auto`（INSERT `bdl_model_registry`，未啟用）；`g1b_check` 讀 ESPN 的隔離例外已獲接受，仍逐次確認寫 DB。
8. **`train_sc --activate`（寫入／切換 registry）獨立同意**：預設 `activate=false`；啟用須在確認段完成後，每次手動勾選或另行同意。
9. 為 `public_weekly` 加 cron（含 `--activate` 的自動週跑）：獨立同意。
10. Cloudflare 端操作、Search Console 驗證、GA 資源建立、可能的 Redirect Rule：由使用者本人做。
11. `site.yml` 停用與舊站轉址頁發布（§7）。
12. 填入 `GA_MEASUREMENT_ID`／`GSC_VERIFICATION_TOKEN` 並上線；隱私權頁最終條文。

## 9. 第一次部署後驗證清單（我不連網；使用者或獲准後執行，輸出貼回）
先對 preview（`https://preview.allcorrectlearn-predict.pages.dev/`）全跑，再對正式網域 `H=https://predict.allcorrectlearn.com`：
1. `curl -sI $H/`：200、`text/html`；`curl -sI http://predict.allcorrectlearn.com/`：301／308 到 https（否則 §5 步驟 7）。
2. `curl -s $H/robots.txt`：恰為 `User-agent: *`、`Allow: /`、`Sitemap: $H/sitemap.xml`，無 Disallow。
3. `curl -s $H/sitemap.xml`：全部 `<loc>` 以 `$H/` 開頭、結尾斜線、小寫；逐一 `curl -sI` 皆 200；數量等於建置輸出（`build_meta.json`）的 indexable 數。
4. `curl -s -o /dev/null -w "%{http_code}" $H/no-such-page/`：**404**（非 200 軟 404）；內文為自訂 404、連結皆以 `/` 開頭。
5. canonical host：首頁與抽樣 5 頁（比賽頁、隊頁、方法頁各至少 1）的 canonical 皆為 `https://predict.allcorrectlearn.com/…`。
6. **`*.pages.dev` 的 X-Robots-Tag**：`curl -sI https://allcorrectlearn-predict.pages.dev/` 與 `curl -sI https://preview.allcorrectlearn-predict.pages.dev/` 皆含 `x-robots-tag: noindex`；**正式網域不得出現** noindex 標頭；`curl -s -o /dev/null -w "%{http_code}" $H/_headers` 應為 404（`_headers` 被 Cloudflare 解析而不是當檔案公開）。並確認 `_headers` 在 `upload-artifact`→`download-artifact` 後仍在（`Verify artifact` 步驟綠燈即證明）。
7. **全站無 ESPN**：建置輸出 `grep -ril espn site_public/` 為空；線上對 sitemap 所有 URL＋`/404.html`＋`/robots.txt`＋`/sitemap.xml`＋兩個 `*.pages.dev` 首頁逐一 `curl -s | grep -ci espn` 皆 0；同時 grep 禁用詞表。
8. HTTPS：`curl -vI $H/` 看憑證簽發者與有效期；頁面無 `http://` 資源（canonical／OG／sitemap 的絕對網址除外）。
9. Footer 非官方聲明全句、警語四句、`lang="zh-Hant"` 抽樣存在；首頁有台北時間的資料更新時間；比賽頁 JSON-LD 可解析。
10. DNS：再 Export 與備份 diff；`dig +short allcorrectlearn.com` 仍為 43.206.46.233；`mail.` 紀錄不變；主站與寄信各測一次。
11. Pages **Deployments**：最新部署標示 Production、Branch=`main`；若為 Preview，用 API 修 production branch。
12. 自動化：下一次 `public_daily` 結束後 `site_public` 自動接手；`freshness` 綠燈；記錄實際開跑時間以校正 §2 的 cron；清掉測試用 preview 部署。
13. 回滾（網站本身）：Pages › Deployments › 前一個部署 › Rollback（**未實測**）；舊站回滾見 §7。

## 10. 弱點與最壞情況
- `workflow_run` 只在預設分支檔案生效、最多連鎖 3 層；`public_daily` 若因 60 天不活躍被停用，整條自動化無聲停擺——`freshness` 只在 `site_public` 有跑時才會報警，**workflow 完全不跑時沒有警報**（靠首頁時間戳與人工 `gh workflow list`）。
- concurrency 只保留一個 pending：排程與手動可能互相取代；`build` 與資料流程共用 group，build 期間（約數分鐘）會延後下一次資料流程。
- 排程延遲可能超過 4 小時或整次略過；EDT 季節補跑可能晚於最早的週末午場，該場無賽前預測（誠實反映在涵蓋率）。
- production branch 不符會「部署成功但沒上線」；靠 §9 第 11 項抓。
- 帳號層級 Pages:Edit token 外洩的影響範圍是整個帳號的 Pages；wrangler transitive 依賴未鎖（§3 殘留風險）；wrangler／wrangler-action 版本與 Node 需求會變，pin 也會過期。
- 唯讀 role（若建）在 Supabase pooler 下的可用性、view 以擁有者權限執行是否足夠：未驗證。
- Direct Upload 是否計入每月 500 次 build 額度未查到；每天部署約 3～4 次，尚無實證。
- 轉址頁對搜尋引擎是 404＋meta refresh，不保證保留權重；新站收錄全靠 Search Console 與新內容。
- 兩站並行期間，`daily_nba` 完成會觸發舊 `site.yml`，push 到 `webui/**` 也會觸發舊站建置。
- 本機不是 git repo、Actions 環境未跑過：所有 workflow 均為**未驗證**，只有文字層級測試保護。C 後續（`train_sc --model auto`）與 D 後續（`--meta-out`、`_headers`、REPEATABLE READ）尚未實作，E 的測試依賴它們。

## 11. 只有使用者能回答的開放問題
- Q-E1：是否建立唯讀 Postgres role（選用，需同意）？
- Q-E2：Cloudflare 帳號是否另有其他 Pages 專案（影響 token 風險）？專案名稱 `allcorrectlearn-predict` 可否？
- Q-E3：轉址頁的文字（中性一句話即可）是否同意？
- Q-E4：GA Measurement ID、Search Console 驗證碼何時提供；隱私權頁個資法條文由誰確認？
- Q-E5：`freshness` 紅燈閾值 36 小時、`public_daily` 45 分鐘上限是否接受？
- Q-E6：是否同意 C 後續新增 `train_sc --model auto`、D 後續新增 `--meta-out`／`_headers`／REPEATABLE READ（均為小改，各自走互審）？
