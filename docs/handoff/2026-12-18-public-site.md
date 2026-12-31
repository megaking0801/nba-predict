# 公開站「NBA勝負預報」交接（2026-12-18）

**網址**：https://predict.allcorrectlearn.com （Cloudflare Pages 專案 `allcorrectlearn-predict`，production branch `main`）。
**資料**：只用 balldontlie（免費方案），不用 ESPN、盤口、傷兵。使用者明確要求：要花錢的都不要。
**程式最後 commit**：`005fc32`（已 push）。資料 repo 無變更（最後 `e1bbd0b`）。

## 1. 目前上線的頁面
| 路徑 | 模組 | 說明 |
|---|---|---|
| `/` | `pages.py` + `home_watch.py` | 最上面是「今天最值得看」的一場（兩隊贏了／輸了各剩多少季後賽機率；沒有影響時只說「勝率最接近」；選不出比賽時用場數標題）；下面是今日預測、昨日對答案、小連結列。半夜過後網頁還沒重建時，「今天／明天」與日期由 `day_words.py` 的小程式在打開時改正（`/schedule/` 也用） |
| `/game/<id>-<away>-<home>/` | `pages.py` + `blurb.py` | 左：賽前預測卡；右：賽後結果＋賽前短評（大數字＋一句話）；短評講過的事實不再出現在「賽前背景」 |
| `/daily/`、`/daily/YYYY-MM-DD/` | `daily.py` | 台北日期分組；沒有開賽時間的比賽不列入 |
| `/standings/` | `standings.py` | 東西區戰績、勝差、近 10 場、連勝敗、主客場、Elo；同勝率依 NBA 官方破同分規則排（`seeding.py`） |
| `/schedule/`、`/team/<abbr>/schedule/` | `schedule.py` + `schedule_page.py` | 全部台灣時間。總表列未來 7 天；球隊頁整季，寬螢幕月曆、手機清單（使用者選的）。有公開預測的場次用同一個數字，其他用目前 Elo 估（回測 61～130 天後猜對 63.4%，0～2 天 63.7%；說 70% 以上時略偏自信）。資料裡沒有 30 隊賽程時整組不產生 |
| `/streaks/` | `streaks.py` + `streaks_page.py` | 30 隊目前幾連勝、本季與各季最長、史上單季紀錄（`ALL_TIME`，來源維基百科；自己的資料更長時自動取代） |
| `/guess/` | `guess.py` + `guess_page.py` | 每日猜球隊（使用者選 B：一次一條線索）。答案由日期算出，30 天輪完、同隊至少隔 11 天；線索只用兩天前（美東）為止的比賽，同一天每次產生都一樣。頁面帶昨天、今天、後兩天的題目，換日不必重新部署；超過兩天沒部署會顯示「還沒準備好」。作答只存 localStorage。季初每隊不到 10 場時改用上一季 |
| `/run/`、`/en/ten-in-a-row/` | `run_page.py` + `streak_run/` | 「連勝闖關」與英文版 Ten in a Row（2026-12-25 上線）。不用 DB：牌、對手、每日題目表都是固定檔案，規則與畫面是同一份 JS，兩種語言只換文字檔。有自己的分享圖 `og-run.png`、`og-run-en.png`。英文頁跟著 `/en/` 一起出現或消失 |
| `/en/games-like-82-0/` | `similar_page.py` | 六個 NBA 選秀遊戲的比較（2026-12-26 上線）。純文字頁，沿用關於頁的版面。別人的遊戲只寫官網看得到的事，`CHECKED` 是查看日期；改日期之前要重看每個官網。不在選單，入口在英文遊戲頁的說明最後一行 |
| 四個遊戲頁的 `app.webmanifest` | `home_tip.py` + `seo.manifest` | 讓手機把遊戲放到主畫面。`Page.app` 有名稱的頁才產生；提示在一局結束後才出現，遊戲用 `homeTip(元素)` 叫它。圖示 `static/icon-*.png` 是站上的琥珀色圓環 |
| `/`（入口區塊） | `home_more.py` | 使用者選 A：猜球隊大卡加最多兩則話題，再加一張「連勝闖關」入口卡，放在比賽列表前。連勝不到 3 場、沒有明顯被高估的球隊時，該則不出現；入口卡一直都在 |
| `/hardest/` | `hardest.py` | 使用者選 A：剩餘賽程難度長條排名。中等球隊打各隊剩餘賽程，比一般多贏或少贏幾場。任一隊剩不到 5 場就整頁消失。入口：賽程頁、球隊賽程頁、頁尾、首頁底部 |
| `/en/`、`/en/schedule-strength/`、`/en/playoff-odds/`、`/en/about/` | `en_guess.py`（題目）+ `en_pages.py`（頁面、英文選單與頁尾） | 英文版 Five Clues（同一個網站，不另開）。與 `/guess/` 共用 `guess.Facts` 與換題規則，但答案順序、編號（`en_guess.EPOCH`，美東 2026-12-23 為第 1 題）與換題時間（美東半夜）都不同。「再玩一題」讀 `/en/more.json`（過去完整球季每隊一題，不含 2019-20）。`Page.lang="en"` 決定外殼，`Page.files` 是額外輸出的檔案，`pair_up` 互加 hreflang。沒有遊戲就沒有任何英文頁；賽程難度與季後賽機率頁資料不足時消失 |
| `/overrated/` | `overrated.py` | 實際勝場對照得失分該有的勝場（指數 14）。30 隊都滿 10 場才產生。頁面上的 10 季回測數字寫死在 `EVIDENCE`，算法和標準誤寫在同一處註解 |
| `/play-in/` | `play_in_page.py` + `seeding.py` | 「如果例行賽今天結束」的附加賽對戰、賽制、台灣日期、破同分規則。每隊打滿 10 場前只有規則；`outlook` 為 None（例行賽結束）後改為確定對戰，打完的場次標晉級／淘汰。選單沒有，入口在首頁、排行、季後賽頁與頁尾。**每季要在 `DATES` 加新日期**（nba.com/news/key-dates），沒加就不顯示日期 |
| `/record/` | `record_page.py` | 本季猜中場數（與首頁同一規則 `stats.record`）、每月、勝率分組實際猜中率（<20 場只列場數）、回測摘要；沒有模型或沒有已計分預測時不產生 |
| `/playoffs/` | `playoffs.py` + `playoffs_page.py` | 只看不點的預估對戰樹、最近一個比賽日變動最多的球隊、東西區表；例行賽打完或附加賽開打後不產生 |
| `/team/<abbr>/` | `pages.py` + `team_outlook.py` | 「進得了季後賽嗎」：答案、機率、分區階梯與晉級線、下一場的影響；沒有季後賽機率時退回舊標題 |
| `/methodology/`、`/about/`、`/privacy/`、`/contact/` | `pages.py` | |

選單：首頁、每日紀錄、賽程、猜球隊、排行、戰績、季後賽、球隊、預測方法（頁面不存在時該項自動隱藏）。

## 2. 排程與部署（GitHub Actions）
- `public_daily.yml`（UTC）：`50 2`、`20 4`、`50 5` 比分更新；`20 7` 主跑（結算昨天、預測 ET 今明兩天）；`20 12` 補跑；`40 12 * * 1` keepalive。
- `public_clock.yml`（2026-12-23 新增；當天第一次執行準時觸發 3 次、全部成功）：每小時排一次，落在前一天 22:00 到當天 09:00 UTC 的那次會等 03:40、04:50、06:35 UTC（一次最多撐 6 小時，等不到的留給下一次；晚到就馬上補跑一次。2027-01-01 放寬，因為 12-27 早到 6 分鐘、12-31 晚到 5 分鐘都整天沒跑），依序觸發 `public_daily.yml` 與 `site_public.yml`，補排程常晚好幾小時的洞。2027-03-14 美國換日光節約時間後要把 TARGETS 提早 1 小時。
- `public_weekly.yml`：G1b 檢查與重新訓練公開站模型。
- `site_public.yml`：上面兩個 workflow 完成後、或 push 到 main 時，跑公開站測試 → `python -m webui.public.build` → 部署到 Cloudflare Pages。建置失敗時線上維持舊版。
- `old_site_redirect.yml`：舊 GitHub Pages 網址轉址。
- secrets：`CLOUDFLARE_API_TOKEN`（Pages Edit，2027-12-17 到期，2027-11 前要換）、`CLOUDFLARE_ACCOUNT_ID`、`BALLDONTLIE_API_KEY`。本機 key 在 `data_local/balldontlie.key`（不印、不 commit）。

## 3. 搜尋引擎
- GA4、Google Search Console 已設定（2026-12 前幾天）。
- Bing Webmaster：2026-12-18 從 Search Console 匯入，sitemap 狀態 Success（當時 63 個網址）。
- sitemap 每個網址都有 lastmod；JSON-LD：WebSite＋Organization（首頁）、SportsEvent（比賽頁）、BreadcrumbList。分享圖 `webui/public/static/og.png`（1200×630）。

## 4. 本機開發
```bash
.venv/bin/python -m pytest tests -q -p no:cacheprovider   # 全套件約 3 分鐘，1,104 passed / 1 skipped（005fc32）
.venv/bin/python scripts/preview_public_site.py            # 假資料預覽 sc / elo / none 三種模式 → data_local/site-public-preview/
/usr/bin/python3 -m py_compile <檔案>                       # CI 是 Python 3.11：f-string 的 {} 裡不能有反斜線
```
跑測試記得 `set -o pipefail`，不然 `| tail` 會蓋掉失敗。

## 5. 不能違反的規則（公開站）
2026-12-25 起，程式、文案與設計規則搬到 `webui/public/CLAUDE.md`；push、觸發 workflow、寫正式 DB 的規則在根目錄的 `CLAUDE.md`。

## 6. 季後賽模擬（`webui/public/playoffs.py`）
- 例行賽剩餘場次（狀態不是 final 的都算，含 live/延賽與比分可疑的完賽）＋附加賽（7v8、9v10、敗者對勝者）＋季後賽 2-2-1-1-1，系列賽勝率用精確 DP。
- 評分：`ratings_now(finals, season=)`，新球季開打前會先做跨季回歸。
- 不確定性：每次模擬每隊抽 e ~ N(0, σ²)，σ = σ_full·sqrt(剩餘比例)；剩餘例行賽用 e/2，附加賽與季後賽用 e。σ_full 由 `estimate_sigma_full` 每次建置用過去完整球季（例行賽 ≥500 場）估計，扣掉模擬本身會產生的變動，目前約 78 Elo 分。
- 回測（6 季 × 3 檢查點，留一季）：進季後賽、進分區冠軍賽、進總決賽的 log loss 都比凍結評分好；總冠軍沒有差異（只有 6 個冠軍）。數字存在當時的 job 暫存檔，未進 repo。
- 已知限制（2026-12-23 更正）：原本寫的「預測 15% 的事實際約 28%」重現不出來。實測的問題是球季前段（打完 20% 與 35% 賽程時）進季後賽機率太極端：預測 80% 以上的平均 94.5%，實際約 88%。V + D·剩餘比例等 23 個版本都沒通過採用標準，維持不改，見 `2026-12-23-playoff-calibration-result.md`。種子＝資料日期（`YYYYMMDD`）。
- `outlook.py`（一次建置只算一次，約 50 秒，三種頁面共用）：現在的機率、最近一個比賽日之前的機率、六週走勢（每 3 天一點）、今明兩天每場「贏了／輸了」的機率。最後一項是固定該場結果並以 12 分差更新兩隊 Elo 再模擬，用同一組亂數相減；驗證數字見 `2026-12-23-growth-plan.md`。測試用 `tests/conftest.py` 降低模擬次數，要真實次數的測試加 `full_sims`。
- 2026-12-18 上線後奪冠機率：馬刺 34%、塞爾提克 25%、火箭 8%、尼克 7%、灰狼 7%。

## 7. 待辦
- 聯絡頁信箱：`site.CONTACT_EMAIL`（2026-12-23 使用者指定公開）。
- AdSense（2026-12-23）：帳號已建立，發布商 ID 在 `site.ADSENSE_PUBLISHER_ID`，網站登記為主網域 `allcorrectlearn.com`（申請不收子網域）。2026-12-23 擁有權驗證通過並已送審，狀態「正在接受審查」。
  - 擁有權驗證用 `https://allcorrectlearn.com/ads.txt`（已上線，不要移除），主網域不放廣告碼。
  - 廣告碼與隱私權頁的廣告段落已寫好，由 `site.ADS_LIVE` 一起開關，目前是 False。核准後才打開，同一個 commit 更新 `PRIVACY_UPDATED`；版位的決定見 `CURRENT.md` 第 5 塊，不再做 3 個候選。
- IndexNow 已於 2026-12-23 實作（`scripts/indexnow_payload.py`、`site_public.yml`），已上線。2026-12-22 19:25 UTC 起每次都回 403 `UserForbiddedToAccessSite`（前兩次是 202），驗證檔在線上可讀且內容正確，**原因未確認**。同時修掉一個錯誤：原本把頁尾的資料更新時間也算進雜湊，每次都通報全站 117 頁。若修正後仍 403，下一步是在 Bing Webmaster 改用 XML 檔驗證（目前是從 Search Console 匯入；有一個人回報這樣修好，https://learn.microsoft.com/en-ca/answers/questions/5825616/ ）。季後賽不確定性結構已於 2026-12-23 測過，不改（見 §6）。
- 每天台北 8:00 有一個只存在該 session 的 cron（job a7dbc92d）戳 session，換電腦不會跟著走，也不需要。

## 8. 設計與計畫文件
- 規格：`docs/superpowers/specs/2026-12-18-public-site-search-growth-design.md`
- 計畫：`docs/superpowers/plans/2026-12-18-public-site-search-growth.md`（A、B、C 三階段都已完成並上線）

## 搜尋標題改版（2026-12-24）

- 改版前基準（Search Console，12/16 到 12/21）：數字在資料 repo 的 `notes/2026-12-24-traffic-baseline.md`。曝光最多的查詢是「塞爾提克 戰績」「騎士比分」「灰狼 戰績」，全部落在球隊頁。
- 實際搜尋「塞爾提克 戰績」「騎士比分」：最上面是 Google 自己的比分框，戰績和比分在搜尋頁就看完了。球隊頁標題因此改成「戰績與比分：21 勝 8 敗，進得了季後賽嗎？」，說明文字第一句放季後賽模擬次數。
- 「nba 季後賽 機率」在擁有者登入的瀏覽器裡，`/playoffs/` 排在第一筆一般結果。可能受個人化影響，未用無痕視窗確認。標題保留「季後賽機率」四個字。
- 首頁標題不寫「今日」（`test_home_title_has_no_day_word`）。
- 索引報告（資料到 12/18）：數字在資料 repo 的 `notes/2026-12-24-traffic-baseline.md`。
- IndexNow 到 2026-12-23 19:06 UTC 仍回 403。
