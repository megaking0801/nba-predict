"""Site-wide constants and copy. SITE_NAME is the single source for title / OG / footer / JSON-LD."""
from __future__ import annotations

import datetime as dt

SITE_NAME = "NBA勝負預報"
SITE_URL = "https://predict.allcorrectlearn.com"
LOCALE = "zh_TW"
OG_IMAGE = "/static/og.png"
EN_NAME = "Five Clues"              # the English pages (/en/)
EN_OG_IMAGE = "/static/og-en.png"
OG_W, OG_H = 1200, 630
# IndexNow ownership key: public by design, served at /<key>.txt (not a secret). See scripts/indexnow_payload.py.
INDEXNOW_KEY = "98a14c60bc8860f759969aa48349dd6e"

FOOTER_DISCLAIMER = "本站非 NBA 或任何球隊的官方網站，與其無隸屬、贊助或背書關係；比賽資料來自 balldontlie。"

WARN_NOT_ADVICE = "本站內容為數據預測，僅供參考，不構成任何金錢建議"
WARN_HIT_RATE = "預測不保證準確，猜中率高不等於能獲利"
WARNINGS = [WARN_NOT_ADVICE, WARN_HIT_RATE]

ALLOWED_PHRASES = WARNINGS + [FOOTER_DISCLAIMER]
FORBIDDEN_COPY = ["過盤", "看好", "把握", "信心", "賠率", "運彩", "下注", "投注", "讓分",
                  "大小分", "盤口"]
# The research-source name is not listed here: tests scan every generated file and source file for it.

# a fixed table: never depend on the process locale
WEEKDAYS_ZH = ["一", "二", "三", "四", "五", "六", "日"]

MIN_SAMPLE_FOR_RATE = 20     # record block shows no percentage below this many scored games
RECORD_DAYS = 30

PRIVACY_UPDATED = "2026-12-24"
# lastmod for the static pages (about / privacy / contact): their text changes by hand, not per build
STATIC_PAGES_UPDATED = dt.date(2026, 12, 23)
# shown on /contact/; the owner chose to publish this address (2026-12-23)
CONTACT_EMAIL = "king9008010302@gmail.com"

# Third-party snippets. Empty string = nothing is emitted anywhere (head, privacy page).
# GA_MEASUREMENT_ID: GA4 id such as "G-XXXXXXXXXX" (public information). Filled in only after the
#   user supplies it and the privacy text has been confirmed (plan stage E, section 6).
# GSC_VERIFICATION_TOKEN: the `content` of Search Console's HTML-tag verification meta.
# ADSENSE_PUBLISHER_ID: public information, served in /ads.txt.
# ADS_LIVE: False = no ad script anywhere and the privacy page says so. Set to True only after AdSense has approved
#   the site and the owner has chosen the ad layout; set PRIVACY_UPDATED to that day in the same commit.
GA_MEASUREMENT_ID = "G-L0D695DMGC"
ADSENSE_PUBLISHER_ID = "pub-7894988609961216"
ADS_LIVE = False
GSC_VERIFICATION_TOKEN = "n8qJ7ZPKeo4g77TgjrHC9frSC2AC0A-GJ1ARCj1rSws"
