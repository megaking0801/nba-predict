"""The streak run game: /run/ (Chinese) and /en/ten-in-a-row/ (English). Pick five stars, then beat ten real NBA teams.

Needs no DB: cards and opponents are the fixed file streak_run/data.json (made by scripts/streak_run/make_data.py), the
rules are streak_run/engine.js and goals.js, the wording text_zh.js and text_en.js. Everything is inlined into the page, so
a cached page can never meet a newer script. Records stay in the visitor's browser and are shared by both languages."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from webui.public import seo, site
from webui.public.home_tip import home_tip
from webui.public.render import breadcrumb

RUN_PATH, EN_RUN_PATH, SIMILAR_PATH = "/run/", "/en/ten-in-a-row/", "/en/games-like-82-0/"
NAME, EN_NAME = "連勝闖關", "Ten in a Row"
UPDATED = dt.date(2026, 12, 25)          # sitemap date; change it with the rules or the cards
SRC = Path(__file__).resolve().parent / "streak_run"


def _read(name: str) -> str:
    return (SRC / name).read_text(encoding="utf-8")


def _json(name: str) -> str:
    return _read(name).strip().replace("<", "\\u003c")


def _game(lang: str, url: str, fallback: str) -> str:
    code = "\n".join([_read(f"text_{lang}.js").replace("__URL__", url), _read("engine.js"), _read("goals.js"), _read("ui.js")])
    return (f'<style>{_read("run.css")}</style><div id="app">{fallback}</div>{home_tip(lang)}'
            f'<script id="run-js">var D={_json("data.json")},V={_json("daily.json")};\n{code}</script>')


def run_page() -> seo.Page:
    crumbs = [("首頁", "/"), (NAME, None)]
    body = (breadcrumb(*crumbs)
            + _game("zh", site.SITE_URL + RUN_PATH,
                    f"<h1>{NAME}</h1><p>組一支球星隊，連贏 10 支真實的 NBA 球隊。</p><noscript><p>這個遊戲要開啟 JavaScript 才能玩。</p></noscript>")
            + "<h2>怎麼玩</h2><p>先選一個王牌，再挑四個隊友，每次三選一。牌上的兩個數字是進攻和防守。同一隊、同一個年代的球員會互相加強。</p>"
            "<p>接著連打 10 關，對手是真實的 NBA 球隊，越後面越強。前 9 關從兩個對手選一個，打贏可以換一個人進來；最後一關是頂級強隊，沒得選。比分接近時，由你決定誰投最後一球。</p>"
            "<p>前 3 關輸了，每關可以免費重打一次。另外整趟有一次重賽的機會，都用完再輸就結束。</p>"
            "<p>每日挑戰在你當地的半夜 12 點換題，每個人碰到的牌和對手都一樣。當天的成績看第一次：第一場開打就開始算，之後可以重玩，但不會改掉它。</p>"
            "<p>紀錄和收藏只存在你的瀏覽器，換手機或清除瀏覽資料就會重算。</p>")
    return seo.Page(RUN_PATH, f"連勝闖關：選五個 NBA 球星，連贏 10 支真實球隊｜{site.SITE_NAME}",
                    "免費 NBA 小遊戲：從各年代的球星選五個人，連打 10 支真實的 NBA 球隊，看你能贏幾場。每天有一題大家都一樣的每日挑戰，不用註冊。",
                    body, lastmod=UPDATED, crumbs=crumbs, image="/static/og-run.png", app=NAME)


def en_run_page() -> seo.Page:
    body = (_game("en", site.SITE_URL + EN_RUN_PATH,
                  f"<h1>{EN_NAME}</h1><p>Build a team of NBA stars and beat 10 real teams in a row.</p><noscript><p>The game needs JavaScript.</p></noscript>")
            + "<h2>How to play</h2><p>Ten in a Row is an all-time NBA draft game that runs in your browser. Pick a star, then four teammates, one of three cards each time. The two numbers on a card are offense and defense. "
            "Players from the same team and decade make each other better.</p>"
            "<p>Then play 10 rounds against real NBA teams, each one tougher. In the first 9 rounds you choose one of two opponents, and after a win you may swap one player. In round 10 you face a powerhouse, with no choice of opponent. "
            "In a close game you decide who takes the last shot.</p>"
            "<p>Each of the first 3 rounds has one free replay after a loss. You also have one rematch for the whole run. After that, a loss ends it.</p>"
            "<p>The daily challenge changes at midnight your time, with the same cards and opponents for everyone. Your first try is the one that counts: "
            "it starts with the first tip-off. You can play it again, but that does not change the result.</p>"
            "<p>Your record and collection stay in your browser. Clearing your browsing data deletes them.</p>"
            f'<p>Want to try others? See <a href="{SIMILAR_PATH}">games like 82-0</a>.</p>')
    return seo.Page(EN_RUN_PATH, f"NBA Draft Game: Pick 5 Stars, Beat 10 Real Teams | {EN_NAME}",
                    "Free all-time NBA draft game: pick five stars from any era, then try to beat 10 real NBA teams in a row. "
                    "New daily challenge, the same for everyone. No sign-up.",
                    body, lastmod=UPDATED, lang="en", crumbs=[(site.EN_NAME, "/en/"), (EN_NAME, None)],
                    image="/static/og-run-en.png", app=EN_NAME)
