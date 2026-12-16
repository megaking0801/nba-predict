# 階段 B 實作計畫：sc1 特徵、無洩漏測試、bdl 參考值、{pd10, pd30} 判斷

設計：`docs/superpowers/specs/2026-12-16-public-site-balldontlie-design.md` §4.1。日期 2026-12-16。
**全部唯讀**：不寫 DB、不訓練或啟用模型、不改 fs1、不改 `Config`（`CONFIG_HASH` 不變）。
gates 依使用者決定「先看數字再決定」，本階段不寫 gates。

## 1. `jobs/score_features.py`（新）
- `SC1_FEATURES` 共 6 個：`elo_diff`、`rest_diff`、`home_b2b`、`away_b2b`、`three_in_four_diff`、`games_played_min`。
- `PD_FEATURES` 共 2 個：`pd10_diff`、`pd30_diff`。
- **`ScoreFeatureBuilder(FeatureBuilder)`**：直接繼承。`FeatureBuilder.update` 在 `team_stats`、`player_stats` 是空的時，不碰 box score 狀態（`features.py:391-430`），只更新 Elo、日期、出賽數。
  - 這 6 個特徵的算法與 fs1 完全相同，沒有另寫一份。
  - 多出一份 per-team 狀態 `pd`：每場的得失分差，用 `deque(maxlen=WINDOW_LONG)` 存，加上 `prev_final_pd30`。
  - 換季處理照 `TeamState.season_reset`（`features.py:113-117`）：`prev_final_pd30 = shrunk(pd, K_LONG, prev_final_pd30 * W)`，然後清空。
  - 換季的判斷點在 `update` 開頭，比照 `features.py:381-387`。父類別換季前要先處理 pd：做法是 override `update`，在呼叫 `super().update` 之前，若 `season != self.current_season`，先對 pd 做 season_reset。
  - 算法照抄 net_rtg：
    - `pd10 = shrunk(最近 10 場, SHRINK_K_SHORT, 0.0)`
    - `pd30 = shrunk(全部 ≤30 場, SHRINK_K_LONG, prev_final_pd30 × PREV_SEASON_PRIOR_W)`
    - 主隊減客隊。
    - 延長賽照最終比分算（bdl 的最終比分）。
  - `emit()` 回傳 `{**super().emit(...)}` 加上兩個 pd 特徵。表格只取 `SC1_FEATURES + PD_FEATURES`。
  - **`margin is None` 的比賽**（`score_suspect`）：照常 `update`。父類別會跳過 Elo、照常記日期與出賽數；pd 不記。這種比賽不產生訓練列。
- **`load_bdl_bundles(conn, through_date=None)`**：
  - `SELECT ... FROM public.bdl_games WHERE status='final'`，依 `game_date_et, bdl_id` 排序；
  - `game_id = 'bdl:' || bdl_id`；
  - `score_suspect` 的比賽，`margin` 設為 None；
  - `neutral_site=False`（`ELO_NEUTRAL_HCA0=False`，Elo 不用它；泡泡賽由 `context.is_bubble` 處理）；
  - `team_stats={}`、`player_stats=[]`。
- **`build_score_table(bundles, cfg)`**：比照 `build_feature_table`（`features.py:528-553`）：
  - 每場先 `emit` 再 `update`；
  - margin 是 None 的比賽不出列、只 `update`；
  - `eligible` 的熱身規則相同。
  - 欄位：meta（`game_id`、`season`、`season_type`、`date`、主客隊、`is_cup_final`）、`margin`、`eligible`，加上 8 個特徵。
- `BDL_FEATURE_SET = "sc1"`：模組層級常數，不放進 `Config`。

## 2. 測試 `tests/test_score_features.py`
- **無洩漏 golden**：比照 `test_point_in_time_golden`，用只有比分的合成 bundles，跨兩季，含一場 margin=None。檢查：第 i 列特徵 == 只餵 `bundles[:i]` 的 builder `emit` 出的特徵。所有欄位都比，包括 pd。
- **延賽排序**：一場比賽的 `date` 被改到很後面，排序後它的結果不會出現在中間那些比賽的特徵裡。用 `load_bdl_bundles` 的排序（fake 資料）加上 table 驗證。
- **score_suspect**：該場之後 Elo 不變、出賽數 +1、下一場的 `rest_diff` 有算到它、pd 沒記到它。
- **pd 算法**：手算 3 場的 pd10 和 pd30；換季時 prior 的計算。
- **sc1 與 fs1 一致**：同一組只有比分的 bundles，餵 `FeatureBuilder` 與 `ScoreFeatureBuilder`，6 個 SC1 特徵逐列相同（確保沒有另寫一份算法）。

## 3. `jobs/score_ablation.py`（新，唯讀 CLI）→ `docs/handoff/stage-b-sc1.json`
評估段一律是 `FEATURE_SEGMENT` 的 2015-16～2024-25，season_type 只算 regular、playoffs、playin。**2025-26 起的資料不參與評分**。walk-forward 照常用全部歷史訓練：`walk_forward` 只用 fold 之前的資料，評分時再把 2025-26 起的列濾掉。

### (a) 參考值：sc1（bdl）對 fs1（ESPN）
- sc1：`walk_forward(build_score_table(bdl), "ridge", features=SC1_FEATURES)`。
- fs1：`walk_forward(build_feature_table(load_bundles(conn)), "ridge", features=FEATURE_NAMES)`。這是 ESPN 表，屬於研究用途、只讀，不進公開流程。
- 用（美東日期、主隊、客隊）配對。列出：
  - 雙方在評估段的 n、配對到的 n、涵蓋率；
  - 兩邊的 MAE 和猜中勝隊比例；
  - 配對的 ΔMAE 與 99% 區塊 bootstrap 區間（`block_bootstrap_ci`）、各季 Δ。
- 照實報告，不設通過與否。

### (b) 預先登記的 {pd10, pd30} 判斷（一次）
- base：sc1 的 6 特徵；cand：6 特徵加 2 個 pd 特徵。同一張 bdl 表，同一批比賽。
- 保留規則：
  - mean ΔMAE ≤ −0.02；
  - 99% 區間上界 < 0；
  - 變好的季數占比 ≥ 2/3；
  - **勝率 Brier 差 ≤ 0**：這是取代 cover Brier 的偏離，設計 §4.1 已明寫。勝率是 `p = Φ(mu/sigma)`，sigma 用 `walk_forward` 給的；win 是 margin > 0；
  - 涵蓋率：cand 的 n 不少於 base 的 n。
- 結果寫入 JSON。**不管過或不過，都不再加別的候選。**

### (c) 基準（之後的 gates 討論與方法頁會用到，全部用 bdl）
- 常數基準：只有截距的 ridge。
- Elo-only：只用 `elo_diff`。
- 永遠猜主隊的勝隊命中率。
- sc1（6 特徵，若 (b) 通過則用 8 特徵）的 MAE、勝率 Brier、校準斜率與截距。
- 只報告，不判斷。

## 4. 完成條件
1. `python -m pytest tests -q` 全過，貼出輸出。
2. `scripts/run.sh jobs.score_ablation --out docs/handoff/stage-b-sc1.json` 跑完，貼出摘要。
3. 回報 (a)、(b)、(c) 的數字。下一步（gates 怎麼定、要不要做階段 C）由使用者決定。不 push，除非使用者同意。

## 不做
- 不看 2025-26 以後的評分，那是確認段，留到階段 C 只跑一次。
- 不調整 `ridge_alpha` 或任何超參數。
- 不改 `FEATURE_NAMES`、fs1、`Config`。

## r2 修正（2026-12-16 統計紅隊審查；與上文衝突時以本節為準）
1. **(b) 先問使用者**：「勝率 Brier 差 ≤ 0」取代 cover Brier 的偏離，必須使用者同意才跑。
   - 判斷用新寫的 `decide_sc()`，欄位明確叫 `win_brier_delta`，並有單元測試。不呼叫 `feature_ablation.decide()`，因為它沒有 cover Brier 就判失敗。
   - 參數寫死：`reps=2000`、`seed=0`、`BLOCK_DAYS=14`、`ridge_alpha=CONFIG.RIDGE_ALPHA`。
   - Brier 的區塊 bootstrap 區間只列出來參考，不列入判斷。base 與 cand 各用自己的 sigma。
2. **確認段**：呼叫 `walk_forward` **之前**，sc1 和 fs1 兩張表都截到 `season <= "2024-25"`。2015-25 的預測不受影響（fold 起點固定、擴張視窗）。程式加 assert：送進 `walk_forward` 的表最大 season ≤ `2024-25`。
3. **換季要在 emit 之前**：`ScoreFeatureBuilder.begin_season(season)` 在 `emit` 前呼叫。新季第一場 emit 時，Elo 已經回歸、出賽數與日期已經清空。之後 `super().update` 看到同一季，就不會重複換季。
   - fs1 原本因為有季前賽，這個問題被遮住；bdl 沒有季前賽，開幕戰會讀到上季狀態，所以要改。
   - 「sc1 與 fs1 一致」測試改成：每季的第一場可以不同，其餘逐列相同。
4. **pd 狀態**放進 `TeamState` 的子類別 `ScoreTeamState`：
   - 覆寫 `season_reset`：`if self.gp > 0: prev = shrunk(pd, K_LONG, (prev or 0.0) * W)`，然後清空 pd，再呼叫 `super()`；
   - 覆寫 `team()`，讓它建出這個子類別；
   - pd 在 `update` 裡記錄（只在 margin 不是 None 時）。
5. **(a) 配對**：
   - Δ 用 bdl 的 margin。另外列出 bdl 與 ESPN margin 不一致的場數。
   - 斷言配對鍵不重複。
   - 未配對的比賽兩個方向都列出，並分原因：日期不同、`score_suspect`、ESPN 沒有 box score、eligibility 不同。
   - 依 `games_played_min` 分組（<10、10–29、≥30）列涵蓋率。
6. **(c) 基準**：常數基準用 `walk_forward(kind="const")`，Elo-only 用 `kind="elo"`（`evaluate.py:30-35`），勝率用 `model.margin_to_win_prob`。
7. **測試**：
   - golden 測試用 `game_id` 對齊，因為 margin=None 的比賽不出列；
   - 抽查的列要包含第二季第一場；
   - 延賽測試整條串起來：`parse_game` → 假的 bdl 列 → `load_bdl_bundles` 的排序 → 表格。
8. **命名**：`sc1` 固定是 6 個特徵。(b) 通過的話，8 個特徵叫 `sc2`。
9. **alpha**：開發期數字用 `CONFIG.RIDGE_ALPHA`。正式訓練的 `tune_hyperparams` 可能選出別的 alpha，階段 C 要寫明。
10. **使用者 2026-12-16 同意 (b) 用勝率 Brier 取代 cover Brier**（spec §9 第 6 項）。
