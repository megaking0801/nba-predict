"""Keeping a game on the home screen of a phone: icons, manifests and the hint after a finished game; plus the comparison page."""
from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess

import pytest

from tests.test_public_run import built                      # noqa: F401  (fixture: every page of a synthetic season)
from webui.public import build, home_tip as H, run_page as R, seo, similar_page as S, site

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node is not installed")
APPS = {"/run/": "連勝闖關", "/guess/": "猜球隊", "/en/": "Five Clues", "/en/ten-in-a-row/": "Ten in a Row"}
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"
ANDROID = "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 Chrome/130.0 Mobile Safari/537.36"

BROWSER = r"""
const at=__AT__,store=at.store,log=[];
globalThis.window=globalThis;
globalThis.localStorage={getItem(k){if(at.blocked)throw 1;return k in store?store[k]:null},setItem(k,v){if(at.blocked)throw 1;store[k]=v}};
Object.defineProperty(globalThis,"navigator",{value:{userAgent:at.ua,maxTouchPoints:5,standalone:at.standalone}});
globalThis.matchMedia=q=>({matches:q.includes("coarse")?at.touch:at.installed});
globalThis.document={createElement(){const b={};return {b,innerHTML:"",querySelector(){return b},remove(){log.push("gone")}}}};
let shown=null;const place={parentNode:{insertBefore(e){shown=e;log.push("shown")}}};
"""


def tip(lang="zh", then="", **at) -> dict:
    at = {"ua": ANDROID, "touch": True, "installed": False, "standalone": False, "blocked": False, "store": {}} | at
    script = re.search(r"<script[^>]*>(.*)</script>", H.home_tip(lang), re.S)[1]
    code = (BROWSER.replace("__AT__", json.dumps(at)) + script + ";homeTip(place);" + then
            + ";console.log(JSON.stringify({html:shown&&shown.innerHTML,log,store}))")
    out = subprocess.run([NODE, "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_every_game_can_be_kept_on_the_home_screen(built, tmp_path):                    # noqa: F811
    build.write_site(list(built.values()), tmp_path)
    assert {p.path for p in built.values() if p.app} == set(APPS)
    for path, name in APPS.items():
        m = json.loads((tmp_path / path.strip("/") / "app.webmanifest").read_text(encoding="utf-8"))
        assert m["name"] == m["short_name"] == name and m["display"] == "standalone"
        assert m["start_url"].startswith(path + "?utm_source=homescreen") and path.startswith(m["scope"])
        for icon in m["icons"]:
            data = (tmp_path / icon["src"].strip("/")).read_bytes()
            assert data[:4] == b"\x89PNG" and "%dx%d" % struct.unpack(">II", data[16:24]) == icon["sizes"]
        html = (tmp_path / path.strip("/") / "index.html").read_text(encoding="utf-8")
        assert f'<link rel="manifest" href="{path}app.webmanifest">' in html and f'web-app-title" content="{name}"' in html
        assert html.index('id="home-js"') < html.index('id="run-js"' if "run-js" in html else 'id="guess-js"')      # the game calls it
        assert "homeTip(" in html
    home = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'rel="icon"' in home and 'rel="apple-touch-icon"' in home and "webmanifest" not in home and "home-js" not in home


@needs_node
def test_the_hint_fits_the_phone():
    assert H.WORDS["zh"]["ios"] in tip(ua=IPHONE)["html"] and H.WORDS["zh"]["other"] in tip()["html"]
    assert H.WORDS["en"]["ios"] in tip("en", ua=IPHONE)["html"] and H.WORDS["en"]["other"] in tip("en")["html"]
    assert set(H.WORDS["zh"]) == set(H.WORDS["en"])


@needs_node
@pytest.mark.parametrize("at", [{"touch": False}, {"installed": True}, {"standalone": True}, {"store": {H.KEY: "1"}},
                                {"ua": IPHONE + " Line/14.0"}, {"ua": ANDROID + " [FBAN/FB4A;FBAV/480]"}, {"ua": IPHONE + " Instagram 350"}])
def test_the_hint_stays_away_where_it_is_no_use(at):
    assert tip(**at)["log"] == []


@needs_node
def test_a_closed_hint_never_comes_back_and_a_new_game_removes_it():
    r = tip(then="shown.b.onclick();homeTip(place)")
    assert r["log"].count("shown") == 1 and r["log"][-1] == "gone" and r["store"] == {H.KEY: "1"}
    assert tip(then="homeTip(null);homeTip(place)")["log"] == ["shown", "gone", "gone", "shown"]
    assert tip(blocked=True, then="shown.b.onclick();homeTip(place)")["log"].count("shown") == 1          # no storage: closed until the next visit


def test_the_comparison_page_is_honest_about_whose_game_it_is(built):                    # noqa: F811
    page = built[R.SIMILAR_PATH]
    assert page.lang == "en" and page.lastmod == S.CHECKED and page.url in seo.sitemap_xml(list(built.values()))
    assert "We made one of them, Ten in a Row" in page.body and "Ten in a Row (our game)" in page.body
    assert f"{S.CHECKED.day}, {S.CHECKED.year}" in page.body
    assert set(re.findall(r'href="#([\w-]+)"', page.body)) <= set(re.findall(r'id="([\w-]+)"', page.body))
    for name, url, _, _ in S.OTHERS:
        assert f">{name}</h2>" in page.body and f'href="{url}"' in page.body and name in page.description
    assert f"{len(S.OTHERS) + 1} Free" in page.title and len(page.title) <= 70 and len(page.description) <= 160
    assert f'href="{R.SIMILAR_PATH}"' in built[R.EN_RUN_PATH].body                       # the only way in; it is not in the menu
    assert not any(w in page.body for w in site.FORBIDDEN_COPY)


def test_the_english_game_page_says_it_is_a_draft_game():
    page = R.en_run_page()
    assert page.title.startswith("NBA Draft Game") and R.EN_NAME in page.title and len(page.title) <= 70
    assert "draft game" in page.description and len(page.description) <= 160 and "all-time NBA draft game" in page.body
