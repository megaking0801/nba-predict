"""Site-wide constants and copy. SITE_NAME is the single source for title / OG / footer / JSON-LD."""
from __future__ import annotations

SITE_NAME = "NBA勝負預報"
SITE_URL = "https://predict.allcorrectlearn.com"
LOCALE = "zh_TW"

FOOTER_DISCLAIMER = "本站非 NBA 或任何球隊的官方網站，與其無隸屬、贊助或背書關係；比賽資料來自 balldontlie。"

WARN_NOT_ADVICE = "本站只做數據預測，不構成任何金錢建議"
WARN_GUESS = "模型能猜勝負，但沒有比市場更準"
WARN_HIT_RATE = "猜中率高，不等於能獲利"
WARN_NOT_SURE = "沒有穩贏的比賽"
WARNINGS = [WARN_NOT_ADVICE, WARN_GUESS, WARN_HIT_RATE, WARN_NOT_SURE]

NO_MARKET = "不參考市場價格"
NO_INJURY = "模型不考慮傷兵"

ALLOWED_PHRASES = WARNINGS + [FOOTER_DISCLAIMER, NO_MARKET, NO_INJURY]
FORBIDDEN_COPY = ["過盤", "看好", "把握", "信心", "賠率", "運彩", "下注", "投注", "讓分",
                  "大小分", "盤口"]
# The research-source name is not listed here: tests scan every generated file and source file for it.

# a fixed table: never depend on the process locale
WEEKDAYS_ZH = ["一", "二", "三", "四", "五", "六", "日"]

MIN_SAMPLE_FOR_RATE = 20     # record block shows no percentage below this many scored games
RECORD_DAYS = 30

PRIVACY_UPDATED = "2026-12-17"

# Third-party snippets. Empty string = nothing is emitted anywhere (head, privacy page).
# GA_MEASUREMENT_ID: GA4 id such as "G-XXXXXXXXXX" (public information). Filled in only after the
#   user supplies it and the privacy text has been confirmed (plan stage E, section 6).
# GSC_VERIFICATION_TOKEN: the `content` of Search Console's HTML-tag verification meta.
GA_MEASUREMENT_ID = "G-L0D695DMGC"
GSC_VERIFICATION_TOKEN = "n8qJ7ZPKeo4g77TgjrHC9frSC2AC0A-GJ1ARCj1rSws"
