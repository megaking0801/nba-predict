"""/en/games-like-82-0/: free NBA draft games side by side, ours marked as ours.

Every fact about another game comes from that game's own site, read on CHECKED. Read the sites again before changing the
date, and write only what a visitor can see there."""
from __future__ import annotations

import datetime as dt

from webui.public import seo, site
from webui.public.run_page import EN_NAME, EN_RUN_PATH, SIMILAR_PATH

CHECKED = dt.date(2026, 12, 25)

# (name, address, what you do, what you get)
OTHERS = [
    ("82-0", "https://www.82-0.com/", "You draft an all-time team, and a simulated 82-game season shows whether it stays unbeaten.",
     "The iPhone app is free, and there is an Android app too. When we opened the site on a computer, it showed only a code to scan for the app, so on a computer you need one of the other games on this page."),
    ("Era Draft", "https://www.airball.gg/games/era-draft", "Each spin lands on a team and a decade, and you take one player from that roster. You fill five starting spots and four bench spots, then pick a coach. You get two respins.",
     "The season is simulated at once, with playoffs if you win half your games. Your first run of the day is scored, and you can practice as often as you like. It is free, with no sign-up."),
    ("Era Ball", "https://www.eraball.com/", "You choose the decade the season is played in, draft players from every era and pick a coach. There is also a draft with a salary cap.",
     "You get a simulated season and playoffs. There are many other ways to play, including head to head. It is free, and a paid option removes the ads."),
    ("SixRings", "https://databallr.com/sixrings", "You pick five player seasons, but how much each one helped his team stays hidden until you have picked him.",
     "Your score comes from advanced stats, so it suits people who like numbers. There are solo and multiplayer versions. It is free, and you can play as a guest."),
    ("Build-A-Bucket", "https://www.build-a-player.com/bucket", "You build one player instead of a team. A wheel picks a team, a second wheel picks one of its players, and you keep one of his ratings until all ten slots are full.",
     "Then your player goes through an 82-game season and the playoffs. It is free."),
]


def _id(name: str) -> str:
    return name.lower().replace(" ", "-")


def _to(name: str) -> str:
    return f'<a href="#{_id(name)}">{name}</a>'


def similar_page() -> seo.Page:
    others = "".join(f'<h2 id="{_id(name)}">{name}</h2><p>{do}</p><p>{get}</p><p><a href="{url}" rel="noopener">Play {name}</a></p>' for name, url, do, get in OTHERS)
    body = ("<h1>Games like 82-0</h1>"
            "<p>In 82-0 you draft an all-time NBA team and see if it can win all 82 games. These free games start from the same idea and play differently. "
            f"We made one of them, {EN_NAME}. The others belong to other people, and nobody paid to be here.</p>"
            "<h2>Which one to play</h2><ul>"
            f"<li>You want to play each game yourself, one opponent at a time: {_to(EN_NAME)}</li>"
            f"<li>You want a full season with a bench and a coach: {_to('Era Draft')} or {_to('Era Ball')}</li>"
            f"<li>You like advanced stats: {_to('SixRings')}</li>"
            f"<li>You want to build one player: {_to('Build-A-Bucket')}</li></ul>"
            f'<h2 id="{_id(EN_NAME)}">{EN_NAME} (our game)</h2>'
            "<p>You pick five stars, each time one of three cards. Then you play 10 real NBA teams, one after another, and each is tougher than the last. "
            "You choose most of your opponents, swap a player after a win, and decide who takes the last shot in a close game.</p>"
            "<p>There is no 82-game season, no bench and no coach. A run ends when you lose with no replay left. Everyone gets the same daily challenge. "
            "It runs in the browser on phones and computers, with no sign-up.</p>"
            f'<p><a href="{EN_RUN_PATH}">Play {EN_NAME}</a></p>'
            + others +
            f'<p class="meta">We checked every game on its own site on {CHECKED:%B} {CHECKED.day}, {CHECKED.year}. Games change, so details may differ when you play.</p>')
    return seo.Page(SIMILAR_PATH, f"Games Like 82-0: 6 Free NBA Draft Games Compared | {site.EN_NAME}",
                    "Six free NBA draft games compared: 82-0, Ten in a Row, Era Draft, Era Ball, SixRings and Build-A-Bucket. What you do in each and which one to pick.",
                    body, lastmod=CHECKED, lang="en", crumbs=[(site.EN_NAME, "/en/"), ("Games like 82-0", None)])
