# 階段 D 實作計畫（r2）：公開靜態站 `webui/public/`

日期：2026-12-16（台北）。狀態：計畫，待主線／支線互審。不寫程式、不寫 DB、不 commit、不 push。
依據：設計 `docs/superpowers/specs/2026-12-16-public-site-balldontlie-design.md` §2、§4.3、§5、§6 D、§9；階段 C 計畫 r2 `docs/superpowers/plans/2026-12-16-stage-c-margin-sc.md`（表／view／欄位名以它為準）。
r2 納入紅隊審查（13 項）與使用者 2026-12-16 決定：站名「NBA勝負預報」、paper 只在方法頁揭露、確認段失敗時站要能處理「Elo-only」與「無模型」。

## 0. 現況與已核對的事實
- 隔離對象：`webui/render.py`（`esc` :43、`DISCLAIMER_HTML` :251、隊色、`static_page` :825；它 import `normalize_espn_abbr` :15）、`webui/queries.py`（import `jobs.model`、讀 `games_v2`）、`webui/build_site.py`（`connect_readonly` :201、404 的 JS 推 `/repo/` :139-146）。公開站都不 import、不沿用。
- `jobs/ingest_bdl.py:32,67`：寫入 `bdl_games` 前一律 `require_abbr`，所以 `home_abbr/away_abbr` 已是標準三碼（`jobs/bdl_schema.py` 另有 FK 到 `public.teams`）。公開站讀出後仍 `require_abbr` 一次，未知縮寫 raise，不默默跳過。
- `bdl_games` 欄位見 `jobs/bdl_schema.py`（含 `is_cup_final`、`score_suspect`、`tipoff_utc` 可為 NULL）。`BDL_CURRENT_SEASON=2026`（起始年）。
- 階段 C 提供（公開站可讀的**全部**非 `bdl_games` 物件）：
  - `bdl_v_live_record`：每場開賽前最後一筆有效預測；欄位 `bdl_id, prediction_id, model_name, model_version, predicted_at, pred_day_et, tipoff_utc, game_date_et, home_abbr, away_abbr, pred_margin, sigma, p_home_win, eligible, is_paper, game_status, home_score, away_score, margin, home_won_now, correct_now`（結果由 `bdl_games.margin` 讀時推導）。**無 `is_cup_final`、無 `score_suspect`**，要自己 JOIN `bdl_games`。
  - `bdl_backtest(run_id, bdl_id, segment('dev_period'|'untouched'), model_name, pred_margin, sigma, p_home_win, margin, built_at)`；`bdl_backtest_coverage(run_id, segment, model_name, n_final, n_eligible, n_predicted)`。
  - `bdl_model_registry`：欄位「同 `model_registry_v2` 加 `config_hash`、`gates JSONB`」，PK (`model_name`,`model_version`)，同名只有一個 `is_active`。**確切欄名 C 計畫未列**，我只依賴 `model_name, model_version, is_active, config_hash`，其餘（`trained_at` 等）待 C 實作後核對。
  - 模型名：`margin_sc`（sc1）、`margin_elo`（退路）。確認段決策 `margin_sc | margin_elo | none`。
- **C 沒有提供 Elo 序列**，也沒有「今日預測」專用 view（今明預測直接在 `bdl_v_live_record`，因預測先於開賽寫入）。
- 本機不是 git repo；`.gitignore` 現有 `site/`、`site.tmp/`、`site.old/`，沒有 `site_public/`。

## 1. 假設（失敗點，交給紅隊）
- A1：`bdl_v_live_record`／`bdl_backtest*` 欄位如上；C 實作期間改名 → 只改 `queries.py` 內的 SQL 字面（見 §2），並由欄位契約測試（§7）紅燈提醒。
- A2：`bdl_backtest` 是否含 `margin_elo` 列（Elo-only 基準）C 計畫未說明。**若同一 `run_id` 沒有 `margin_elo` 列，方法頁的 Elo-only 基準列顯示「本次回測未提供」，不自己湊數**；請 C 的 `backtest_bdl` 順便寫入 `margin_elo` 列（開放問題 Q-1）。
- A3：`eligible=FALSE` 的預測：站上顯示賽程與「賽季初樣本不足，不提供預測」，不顯示機率、不計入戰績。（C 只給 `eligible` 欄，語意為 `games_played_min` 門檻；以 C 實作為準。）
- A4：預測只在今明兩個 ET 日產生（C §4），因此「有賽前預測的比賽頁」天然是逐日增加的小批量。
- A5：`tipoff_utc` NULL 的比賽：不進 `bdl_v_live_record`（C 規則），所以無比賽頁、不進首頁預測區；首頁賽程區以「時間未定」列出。
- A6：Elo 走勢自算（見 §3.7）；其常數與 `ScoreFeatureBuilder` 的 `elo_diff` 必須一致，靠對拍測試鎖。

## 2. 套件結構與資料介面
```
webui/public/{__init__,site,model,queries,elo,render,seo,pages,build}.py
```
- `site.py`：`SITE_NAME = "NBA勝負預報"`（**單一常數**，標題、OG site_name、footer、JSON-LD 都引用它，測試以改常數驗證全站跟著變）、`SITE_URL = "https://predict.allcorrectlearn.com"`、文案常數。
- `queries.py`：**唯一含 SQL 的檔案**。每條 SQL 是**完整字串字面**（可用三引號，不得 f-string、`%` 格式化、`.format`、字串相加；參數只走 `%s` 綁定值）。表／view 名因此可被靜態掃描逐一解析，且全部必須以 `bdl_` 開頭，白名單：`bdl_games`、`bdl_v_live_record`、`bdl_backtest`、`bdl_backtest_coverage`、`bdl_model_registry`。欄名要改就是改 SQL 字面；函式簽名與回傳 dataclass（`model.py`）不變，所以 pages/render 不受影響。
- 函式：`model_mode(run) -> "sc"|"elo"|"none"`（由 `bdl_model_registry` 的 active 列 `model_name`；無 active 列＝`none`）、`schedule_window(run, et_from, et_to)`、`live_record(run, model_name, et_from, et_to)`、`live_coverage(run, model_name, et_from, et_to)`、`game_pages_rows(run, season)`、`game_detail(run, bdl_id)`、`h2h_season(run, season, a, b)`、`team_last_n(run, abbr, n=10)`、`team_season_record(run, abbr, season)`、`all_final_for_elo(run)`、`backtest_run(run, model_name)`、`backtest_rows(run, run_id)`、`backtest_coverage(run, run_id)`、`data_updated_at(run)`（`max(fetched_at)`）。
- `render.py`：自有 `esc()`（`html.escape(str(x), quote=True)`；不 import `webui.render`，避免連帶載入隊色與 ESPN 縮寫函式）。隊名只用 `from jobs.teams import TEAM_NAME_CH, require_abbr`。
- `build.py`：自寫 `connect_readonly()`（`set_session(readonly=True)` + `statement_timeout`）；底層連線函式實作時確認來源（`build_site.py` 的 `db_connect` 在哪個模組；若在乾淨的模組可 import，否則自寫）。不 import `webui.build_site`。

## 3. 查詢語意（易錯處）
1. **時區（先定義）**：`now_utc`（可由 `--now` 注入）→ `today_et = now_utc.astimezone(America/New_York).date()`。**資料窗一律用 ET 日期**：首頁賽程與預測區 = `game_date_et ∈ {today_et, today_et+1}`（與 C 的預測範圍一致）；近 30 天戰績 = `game_date_et ∈ [today_et−29, today_et]`。**顯示一律台北時間**（`tipoff_utc` → `Asia/Taipei`，固定中文星期表，不依賴 locale）；首頁依台北日期分組顯示，頁面註明「以美東比賽日劃分」。ET 日期不出現在 UI（戰績窗口說明除外）。
2. **近 30 天戰績（首頁）**：
   - 分母 N = `bdl_games` 窗內 `status='final' AND NOT score_suspect AND NOT is_cup_final` 的場數；M = 其中在 `bdl_v_live_record`（JOIN `bdl_games` 排除 Cup／suspect）且 `model_name = 當前 active`、`eligible`、`correct_now IS NOT NULL` 的場數。文案：「近 30 天 N 場完賽，其中 M 場有賽前預測」，對錯數「對 a 場、錯 b 場」。**M < 20 時不顯示百分比**，只顯示 a、b 與「樣本少」；M = 0 顯示「尚無可計的賽前預測」；`none` 模式整區隱藏。
   - 不用 `bdl_v_live_coverage`（其分母是否排除 Cup 未知，會與 M 不一致）；N、M 都由同一批 JOIN 自算，並留一個與 coverage view 的對拍測試（只在有 DB 時選跑，列未驗證）。
   - 預測在站上是 paper（C Q5 維持）；**依使用者決定只在方法頁揭露**，首頁、比賽頁不加標籤；但樣本數與涵蓋率必須在首頁戰績旁。
3. **首頁今明預測**：每場顯示台北開賽時間、主客勝率（相加 100%）與預估分差（「主隊 +3.5」）；`eligible=FALSE` 顯示「賽季初樣本不足」；無預測列（含 `none`）只顯示賽程。`live` 顯示「進行中」＋已有比分；`final` 顯示結果。
4. **比賽頁清單（避免薄內容）**：只為「**本季**（`season = BDL_CURRENT_SEASON` 轉字串，自寫轉換，不重用 ESPN 的）且在 `bdl_v_live_record` 有一筆」的比賽產頁；沒有預測的歷史比賽、上一季、季前無預測的比賽都**不產頁**（上一季因為沒有預測所以自然不產，不再為了「檔案數還沒滿」補上）。`none` 模式＝零個比賽頁。比賽頁內容：賽前＝預測＋「模型不考慮傷兵」；賽後＝結果、對／錯（取 `correct_now`；`score_suspect` 顯示「比分待確認」不判對錯）、本季交手（`h2h_season`）、兩隊近 10 場。
5. **隊戰績**：本季 `season_type='regular' AND NOT is_cup_final AND status='final'`；Cup 決賽排除並在表下註明（使用者預設）。
6. **近 10 場**：`status='final'` 依 (`game_date_et`,`bdl_id`) 降冪；`score_suspect` 比分顯示「待確認」。
7. **Elo 走勢**：`elo.py` 以 `all_final_for_elo`（全歷史 final，依 (`game_date_et`,`bdl_id`) 排序，`score_suspect` 的 margin 視為 None 與 `ScoreFeatureBuilder` 一致）自算，常數取 `jobs/config.py` 既有 Elo 參數，純函式約 20 行，**不 import `jobs.features`**；若階段 B 的 builder 已能純算（無 ESPN 依賴）改為 import 它，實作時再定。對拍測試：同一批假資料，與 `ScoreFeatureBuilder` 的 `elo_diff` 一致。頁面標明「Elo 由本站以 bdl 比分自行計算」。
8. **方法頁**（依 `model_mode`）：
   - `sc`：說明用 6 個比分特徵（Elo 差、休息、背靠背、四天三賽、出賽數）；不用傷兵、**不使用盤口**、球員數據。
   - `elo`：寫明「目前使用的是只依 Elo 差的簡化模型（原定模型未通過驗證）」，不寫 sc1 的特徵；此為確認段失敗退路，措辭要誠實、不美化。
   - `none`：「模型目前未啟用，本站暫時只提供賽程與比分」；不顯示回測表。
   - 回測表（`sc`／`elo`）：`run_id` 取該 `model_name` 的最新（`bdl_backtest` 內 `built_at` 最大者）；`bdl_backtest` JOIN `bdl_games` 取日期範圍並排除 `score_suspect`、`is_cup_final`；分兩表：「開發期回測 2015-16～2024-25（特徵與 `ridge_alpha` 在此決定）」＝`dev_period`；「未參與開發期間」＝`untouched`。每表：n、猜中勝隊率、Brier、MAE（由 `pred_margin/p_home_win/margin` 在建置時重算）；基準「永遠猜主隊」由**同一批 `bdl_id`** 的 `margin>0` 重算；「只用 Elo」見 A2。涵蓋率取 `bdl_backtest_coverage`：eligible／final、predicted／final，分母來自 DB。
   - **空窗揭露（必寫）**：`untouched` 段只到其最大比賽日（≈`SC_CONFIRM_THROUGH`＝2026-12-15，由 DB 的 segment 最大日期讀出，不寫死）；此日之後到「第一筆即時預測」（`min(predicted_at)` of 該模型）之間的比賽**沒有任何數字**。文案寫出兩個日期。
   - paper 揭露只放這頁：「目前預測以紙上紀錄（paper）累積，尚未用於任何實際操作」；回測只含 eligible 場次（涵蓋率表旁寫明）。百分比只放表內，不進 title／description。
   - 「不使用盤口」「模型不考慮傷兵」「模型會猜勝負，但不比盤口準」屬明文例外（§4 `ALLOWED_PHRASES`）。

## 4. 頁面、SEO 與收錄規則
- 路徑（全小寫、結尾斜線）：`/`、`/game/{bdl_id}-{away}-{home}/`、`/team/{abbr}/`、`/methodology/`、`/about/`、`/privacy/`、`/contact/`、`/404.html`、`/robots.txt`、`/sitemap.xml`。`bdl_id` 先 `int()`，abbr 先 `require_abbr` 再小寫。內部連結一律根相對路徑。
- head 由 `seo.head(page)` 單一函式輸出：`<html lang="zh-Hant">`、title、description（≤110 全形字）、canonical、OG（含 `og:locale=zh_TW`、`og:site_name=SITE_NAME`）、viewport。canonical 與 sitemap 皆由同一份 `Page(path, indexable, lastmod)` 清單產生。
- 標題（描述性用 NBA，站名不含）：首頁「今日 NBA 勝率預測｜NBA勝負預報」、比賽頁「{客隊} vs {主隊} 勝率預測｜NBA勝負預報」、隊頁「{隊名} 戰績與近期比分｜NBA勝負預報」。標題與 description 不含百分比、不含「看好」。
- **穩定的收錄規則（取代原本每日翻轉的視窗）**：首頁、30 隊頁、方法／關於／隱私／聯絡頁一律 indexable；比賽頁「**一旦有賽前預測就可收錄，賽後維持收錄**」——因為頁面只為 `bdl_v_live_record` 內的比賽產出，而該 view 的列只增不減，所以不存在 indexable→noindex 的翻轉。沒有預測的比賽不產頁，所以也沒有 noindex 比賽頁。保留 `Page.indexable=False` 與 noindex 輸出機制（404 與日後的手動降級用），測試覆蓋之。**唯一例外**：若日後模型被撤下（`none`），既有比賽頁仍產出（view 不因 active 變動）；是否下架由使用者決定（Q-4）。
- 頁面位元組穩定：**`max(fetched_at)`（「資料更新時間」，台北時間）只放首頁**；其他頁不含任何 build 時間，讓未變動的頁面逐位元相同（利於 Cloudflare 快取與減少無意義部署差異）。
- 不產頁的歷史比賽仍出現在隊頁的「近期比分」列表（無連結，純文字）。
- JSON-LD `SportsEvent`（僅比賽頁，`tipoff_utc` 非 NULL 才有）：`name、startDate、homeTeam、awayTeam、eventStatus`；**無 `location`、`offers`、`image`**；`json.dumps` 後把 `</` 換成 `<\/`；內容必須與頁面可見資訊一致。
- robots.txt：`User-agent: *`、`Allow: /`、`Sitemap: {SITE_URL}/sitemap.xml`；不 Disallow 任何路徑。
- 檔案數：固定頁約 40 + 本季比賽頁至多約 1,300 ＝ 遠低於 Cloudflare Pages 免費上限 20,000 檔（已確認）。
- **文案常數**（`site.py`）：footer 非官方聲明**逐字**「本站非 NBA 或任何球隊的官方網站，與其無隸屬、贊助或背書關係；比賽資料來自 balldontlie。」；四句警語「非投注建議」「模型會猜勝負，但不比盤口準」「命中率高不等於獲利」「不是穩賺明牌」（首頁、方法頁、比賽頁）；`ALLOWED_PHRASES = [四句警語, footer 聲明, "不使用盤口", "模型不考慮傷兵"]`；`FORBIDDEN_COPY = ["過盤","看好","把握","信心","賠率","運彩","下注","投注","讓分","大小分","盤口","ESPN"]`（「NBA」允許，描述性）。不放任何博弈連結；全站內容保持教育／數據說明語氣。
- **AdSense 備註（上廣告前，不在本階段做）**：Google 發布商政策對博弈相關內容有限制（https://support.google.com/publisherpolicies/answer/10437963，**未逐條核對**）。本站預測內容與運彩相鄰，申請前必須先對照該政策、並與設計 §9 第 9、10 項一併由使用者決定；本階段文案維持不談賠率、不鼓勵下注。
- 追蹤碼與廣告：本階段**都不放**。隱私權頁先放**骨架**（站點目前不使用追蹤／廣告 cookie 的現況、聯絡方式、更新日期；GA4／AdSense 完整條文留階段 E）；個資法告知要求未驗證。聯絡頁用「聯絡表單／專用信箱」佔位（不放個人資料；實際位址待使用者提供）。
- 404：`/404.html`，所有連結用絕對路徑 `/`，無 JS。

## 5. 視覺（`frontend-design` skill 適用處）
- 只適用於 `webui/public/render.py` 的 CSS 與版型（版面、字級、配色、賽事卡、機率條、戰績卡、表格、導覽、footer）。**寫 CSS 前先呼叫 `frontend-design` skill 定方向**（使用者 2026-10-29 指示：視覺只用該 skill）；本計畫只定硬約束。
- 硬約束：mobile-first（單欄，`min-width` 往上加）；自有中性配色（CSS 變數），淺色預設並支援 `prefers-color-scheme: dark`；不用 ESPN 隊色、logo；球隊只用中文隊名＋縮寫；不用外部字型／CDN／JS；表格窄螢幕可橫捲；對比度 ≥ WCAG AA 4.5:1（淺、深兩組色票都檢查）。
- 機率只呈現主客勝率與預估分差，不做成「推薦」；無讓分線概念。

## 6. Build CLI
`python -m webui.public.build --out site_public [--now ISO]`
1. `connect_readonly()`；2. 組 View；3. 清空並重建 `--out`（拒絕 `/`、家目錄、repo 根、`.` 或不含 `site` 字樣的既有非空目錄）；4. 寫所有頁、sitemap、robots、404；5. 自檢（失敗 exit 非 0）：內部連結目標存在、sitemap URL 皆有檔且無 noindex、canonical 等於自身 URL、沒有重複 URL。
- **`.gitignore` 增列 `site_public/` 與 `site_public.tmp/`**（實作步驟之一，現在還沒有；不改 `site.yml` 與其測試）。
- 不實作 workflow（階段 E）。

## 7. 測試計畫（新檔；不動 `tests/test_streamlit_golden.py`、`tests/test_site_workflow.py`）
`tests/test_public_isolation.py`
- AST 掃 `webui/public/**/*.py`：不得 import `webui.render|queries|build_site`、`streamlit`、`jobs.features`、`jobs.ingest_espn`、`jobs.schema`；`from jobs.teams import` 只准 `TEAM_NAME_CH`、`require_abbr`。**同時掃 `ast.Attribute` 鏈與 `ast.Name`**：解析成點狀名稱後，任何以 `webui.render`/`jobs.features` 開頭、或結尾為 `normalize_espn_abbr`、`DISCLAIMER_HTML`、`static_page` 的存取都失敗（涵蓋 `import jobs.teams` 後 `jobs.teams.normalize_espn_abbr`）；`__import__`、`importlib`、`eval`、`exec` 禁用。
- SQL 白名單：`queries.py` 內所有傳給 `run(...)` 的第一個參數必須是 `ast.Constant` 字串（有 `JoinedStr`、`BinOp`、`.format` → 失敗）；以 regex 抽出每個 `FROM|JOIN` 後的識別字，皆以 `bdl_` 開頭且 ⊆ 白名單五個；含 `INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE` 即失敗。
- 原始碼（含註解）不得出現 `espn`（不分大小寫）、`games_v2`、`model_registry_v2`、`v_app_board`。
- `build.py` 以 fake conn 驗證 `set_session(readonly=True)`、整個 build 只用該連線。
- 欄位契約測試：對 `jobs/bdl_schema.py` 的 DDL 文字檢查 `queries.py` 用到的 view／表欄位都存在（C 實作後生效；C 未落地前標 skip 並註明）。
`tests/test_public_render.py`（fake `Run`，資料在 `tests/public_fakes.py`，不借用 ESPN 形狀的 `tests/fakes.py`）
- 全站輸出不含「ESPN」；移除 `ALLOWED_PHRASES` 後不含 `FORBIDDEN_COPY`（含「盤口」）；方法頁含「不使用盤口」且僅此例外；每頁含 footer 聲明全句、`lang="zh-Hant"`、title、description、canonical、og:*；改 `SITE_NAME` 常數後全站標題同步變。
- **逸出**：所有 DB 字串欄（`status_raw`、`model_name`、`model_version`、registry 欄位）塞 `<script>alert(1)</script>"'&`，輸出無未逸出內容（含 JSON-LD）；非 30 隊縮寫 → build raise。
- **URL 一致**：sitemap URL 集合＝所有 indexable 頁 canonical 集合；皆 https、小寫、結尾斜線、無重複；sitemap URL 均有檔案；`/game/{id}-{away}-{home}/` 與 DB 一致。
- **robots.txt**（內容逐行、Sitemap 行指向正確網址、無 Disallow）、**根目錄 404.html**（存在、連結皆以 `/` 開頭、無 `<script>`）、結尾斜線（每個內部連結與 canonical 皆以 `/` 結尾，檔案落在 `.../index.html`）。
- **收錄規則**：只有「在 `bdl_v_live_record` 有列的本季比賽」產頁；同一場在賽前與賽後兩次 build 的 `indexable` 皆為 True、頁面皆存在；無預測的歷史比賽與上一季不產頁；`none` 模式 → 零個比賽頁、首頁只含賽程；只有今明預測存在時頁面數＝預期。
- **時區**：造 `tipoff_utc = 2026-12-17T00:30Z`（ET 12/16 19:30、台北 12/17 08:30）：顯示台北 12/17 08:30、資料窗按 ET 12/16 歸屬；`now` 為台北 12/17 07:30（UTC 12/16 23:30，ET 12/16）與台北 12/17 08:30 兩個時間，`today_et` 與首頁分組各自正確；ET 與台北日期相差的案例（跨午夜）至少 3 組；`tipoff_utc=None` 不當掉、歸「時間未定」。
- **戰績誠實**：M<20 不出現百分比字元「%」於戰績區；M=0、N>0 顯示「尚無可計的賽前預測」；N、M 與對 a／錯 b 的字樣齊全；排除 Cup 決賽與 `score_suspect`；`eligible=FALSE` 不計入 M。
- **方法頁**：`sc`／`elo`／`none` 三種模式各自措辭（`elo` 不含 sc1 特徵字樣；`none` 無回測表）；兩表分開、含涵蓋率與兩基準；空窗兩個日期出現；paper 揭露只出現在方法頁（其他頁無「paper」「紙上」字樣）；title／description 無「%」。
- **空 DB**：所有表空 → build 成功、無 `nan|None|NaN` 字樣；僅 `bdl_games` → 賽程與比分正常、方法頁「模型尚未啟用」。
- **頁面位元組穩定**：兩次 build 只改 `max(fetched_at)`，只有首頁位元組改變。
- JSON-LD：`json.loads` 可解析、無 `location`／`offers`、startDate 與頁面時間同一時刻；`tipoff_utc` NULL 不輸出。
- **視覺煙霧測試**：CSS 含 `prefers-color-scheme: dark`；淺、深兩組色票的主文字／背景、連結／背景對比 ≥ 4.5；無外部 URL（`http` 僅出現在 canonical/OG/JSON-LD/sitemap）；無 `<script src`。
`tests/test_public_build_cli.py`：`--out` 安全檢查、自檢失敗時 exit 非 0、`.gitignore` 含 `site_public/`。

## 8. 假資料預覽 `scripts/preview_public_site.py`
不連 DB；用 `tests/public_fakes.py` 產生：`sc`／`elo`／`none` 三種模式（`--mode`）、有預測／無預測、live／final／延賽／`tipoff_utc` NULL／`score_suspect`／含惡意字串／跨午夜（ET 與台北日期不同）的比賽、30 隊。輸出 `data_local/site-public-preview/`（先清空；拒絕其他路徑）。印檔案數與 indexable 數、`file://` 路徑，供人工目視（桌機＋375 寬）。

## 9. 步驟與驗證順序
1. `site.py`、`model.py` 與文案常數；先寫隔離、render 測試（紅燈）。
2. 呼叫 `frontend-design` skill 定視覺 → `render.py` CSS／元件。
3. `queries.py`（SQL 字面）＋對 fake Run 的單元測試；與 C 計畫／已落地的 `bdl_schema.py` 逐欄核對。
4. `elo.py`（對拍）、`seo.py`、`pages.py`、`build.py`，自檢；`.gitignore`。
5. `scripts/preview_public_site.py`，三種模式各看一次。
6. `python -m pytest tests -q` 全綠（含原有 golden，貼實際輸出）。對真 DB 的 `webui.public.build` 屬唯讀連線，需 C 的表存在並經使用者同意才跑；之前一律標「未驗證」。

## 10. 弱點與風險
- 欄位來自 C 計畫文字而非已落地 DDL；`bdl_model_registry` 欄名、`bdl_backtest` 是否含 Elo 列未確認。
- 只為有預測的比賽產頁 → 早期頁數很少、SEO 流量慢；這是刻意取捨（避免薄內容），不保證收錄。
- 戰績區 M 小時只有勝負場數，使用者可能覺得不吸引人；選擇誠實優先。
- `elo` 模式的校準不受 C 的 gate 保護（C Q-D），站上只能如實說明，無法替它背書。
- 空窗期（確認段截止日到第一筆即時預測）沒有任何績效數字；只能揭露。
- Elo 自算與模型內部 Elo 若參數漂移，隊頁與模型說法矛盾 → 對拍測試鎖。
- SQL 靜態掃描擋不住動態拼接以外的繞法（例如 view 內部再讀別表）；view 本身屬 C 的隔離測試。
- 「描述性使用 NBA」、個資法、AdSense 政策皆未驗證。

## 11. 待使用者／C 計畫確認
- Q-1（給 C）：`backtest_bdl` 能否同 `run_id` 也寫 `margin_elo` 列作 Elo-only 基準？`bdl_model_registry` 的 `trained_at`／`activated_at` 欄名？
- Q-2：當前模型若是 `margin_elo`，首頁預測欄位標題是否要註明「簡化模型」？（預設：只在方法頁寫，但首頁小字連到方法頁。）
- Q-3：聯絡頁的實際聯絡方式（表單服務或專用信箱）。
- Q-4：模型被撤下（`none`）後，既有比賽頁要保留還是下架？（預設保留。）
- Q-5：隱私權頁骨架的措辭由我擬，還是等階段 E 一次寫完。
