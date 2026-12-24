"""The streak run game (/run/ and /en/ten-in-a-row/): the page is built, its script is played from start to end in Node
(skipped when Node is missing), the record survives reloads, two tabs and broken data, and the daily table still fits."""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.test_public_outlook import NOW, season, view
from webui.public import build, en_guess as E, guess as G, outlook, pages, run_page as R, seo, site

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node is not installed")
ROOT = Path(__file__).resolve().parents[1]
PLAYER = ROOT / "tests" / "run_page_player.js"
HAN = re.compile(r"[㐀-鿿　-〿＀-￯]")


def script(html: str) -> str:
    return re.search(r'<script id="run-js">(.*?)</script>', html, re.S).group(1)


def node(*args: str) -> object:
    out = subprocess.run([NODE, *args], capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=ROOT)
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="module")
def play(tmp_path_factory):
    files = {}
    for lang, page in (("zh", R.run_page()), ("en", R.en_run_page())):
        files[lang] = tmp_path_factory.mktemp("run") / f"{lang}.js"
        files[lang].write_text(script(page.body), encoding="utf-8")
    return lambda lang, *args: node(str(PLAYER), str(files[lang]), *args)


@pytest.fixture(scope="module")
def built():
    with pytest.MonkeyPatch.context() as m:
        for name in ("N_SIMS", "TREND_SIMS", "SWING_SIMS"):    # the odds do not matter here, only that every page is built
            m.setattr(outlook, name, 60)
        m.setattr(E, "EPOCH", NOW.date().replace(day=1))
        m.setattr(G, "EPOCH", NOW.date().replace(day=1))
        yield {p.path: p for p in pages.build_pages(view(season()))}


# ---- the pages

def test_both_pages_are_built_with_their_own_sharing_image(built):
    for path, image in ((R.RUN_PATH, "og-run.png"), (R.EN_RUN_PATH, "og-run-en.png")):
        page = built[path]
        assert page.indexable and page.lastmod == R.UPDATED and len(page.body) < 250_000
        assert f'og:image" content="{site.SITE_URL}/static/{image}"' in seo.head(page)
        assert image in build.STATIC_FILES and (build.STATIC_DIR / image).stat().st_size < 150_000
        assert page.url in seo.sitemap_xml(list(built.values()))


def test_every_way_into_the_game(built):
    assert f'href="{R.RUN_PATH}"' in built["/"].body and f'href="{R.RUN_PATH}"' in built["/guess/"].body
    en = built["/en/"].body
    assert en.count(R.EN_RUN_PATH) >= 2                                    # the card and the end panel
    assert en.index(f'href="{R.EN_RUN_PATH}"') < en.index("<h2>Practice")  # above the fold on a phone
    assert R.NAME in built["/privacy/"].body
    assert R.EN_NAME in built["/en/about/"].body


def test_disclaimer_and_source_stay_on_both_pages(built, tmp_path):
    build.write_site(list(built.values()), tmp_path)
    zh = (tmp_path / "run/index.html").read_text(encoding="utf-8")
    en = (tmp_path / "en/ten-in-a-row/index.html").read_text(encoding="utf-8")
    assert site.FOOTER_DISCLAIMER in zh
    assert re.search(r"not (?:affiliated|an official)[^.]*NBA", en, re.I)
    for h in (zh, en):
        assert "https://en.wikipedia.org/wiki/All-NBA_Team" in h and "CC BY-SA 4.0" in h
        assert not re.search(r"<img|nba\.com|cdn\.", h.split('<div id="app">')[1].split("</main>")[0])


def test_nothing_is_loaded_from_elsewhere():
    for page in (R.run_page(), R.en_run_page()):
        assert set(re.findall(r"https?://[^\"\\<]+", page.body)) == {page.url, "https://en.wikipedia.org/wiki/All-NBA_Team"}
        assert not re.search(r"fetch\(|XMLHttp|import\(|<iframe|<link|@import|url\(", page.body)


def test_titles_do_not_use_a_player_to_sell_the_game():
    names = {c["n"].split()[-1] for c in json.loads(R._read("data.json"))["C"]}
    for page in (R.run_page(), R.en_run_page()):
        words = set(re.findall(r"[A-Za-z']+", page.title + " " + page.description))
        assert not words & {n for n in names if len(n) > 3}, words & names


def test_the_public_repo_only_has_the_finished_cards():
    d = json.loads(R._read("data.json"))
    assert set(d) == {"T", "C", "O", "A", "F"} and len(d["C"]) > 300 and len(d["O"]) > 300
    assert len({(c["n"], c["t"], c["d"]) for c in d["C"]}) == len(d["C"])


# ---- playing it

BROKEN = re.compile(r"undefined|NaN|\[object|null<|>null|function ?\(|Infinity")


@needs_node
@pytest.mark.parametrize("lang", ["zh", "en"])
def test_whole_runs_in_every_mode(play, lang):
    r = play(lang, "screens")
    assert {"draft", "route", "prize", "lost", "crunch", "end"} <= set(r["seen"])
    assert not BROKEN.search(r["html"]), BROKEN.search(r["html"])
    text = re.sub(r"<[^>]+>", " ", r["html"]) + " ".join(re.findall(r'aria-label="([^"]*)"', r["html"]))
    copied = "\n".join(r["copied"])
    if lang == "en":
        assert not HAN.search(text) and not HAN.search(copied), HAN.search(text)
    else:
        assert HAN.search(text)
        for word in site.FORBIDDEN_COPY:
            assert word not in text + copied, word
        assert "·" not in text and "→" not in text
    url = site.SITE_URL + (R.RUN_PATH if lang == "zh" else R.EN_RUN_PATH)
    assert r["copied"] and all(c.endswith("\n" + url) for c in r["copied"])
    # every run is one start and one end; copying adds one more event, with what was copied
    names = [e[0] for e in r["events"]]
    assert names.count("run_start") == names.count("run_end") == len(r["ends"]) + 2 and names.count("run_share") == len(r["copied"])
    assert {e[1]["mode"] for e in r["events"]} == {"normal", "daily", "expert"}
    assert all(set(e[1]) == ({"mode"} if e[0] == "run_start" else {"mode", "wins"}) for e in r["events"])
    assert [e[1]["wins"] for e in r["events"] if e[0] == "run_end"][:6] == r["ends"][:6]


@needs_node
@pytest.mark.parametrize("day", ["2026-12-25", "2027-02-28", "2028-02-29"])
def test_daily_same_choices_same_games(play, day):
    zh, en = play("zh", "daily", day), play("en", "daily", day)
    assert zh["same"] and en["same"]                                   # other luck and a full collection change nothing
    assert (zh["wins"], zh["games"]) == (en["wins"], en["games"])      # nor does the language
    assert zh["day"] == {"last": day, "first": zh["wins"], "best": zh["wins"], "days": 1, "row": 1}


@needs_node
def test_daily_counts_from_the_first_tip_off(play):
    r = play("zh", "reload")
    assert r["before"] == {}                                            # looking at the cards is free
    assert r["tip"] == {"last": "2026-12-25", "first": 0, "best": 0, "days": 1, "row": 1}
    assert r["two"]["first"] == 2 and "第一次 2 連勝" in r["button"]
    assert r["again"] == {**r["two"], "best": max(2, r["wins"])}        # a second run after a reload is not a first run
    assert "：2 連勝" in r["copied"] and r["copied"].count("🟧") == 2
    assert r["next"]["row"] == 2 and r["next"]["first"] == r["nextWins"]


@needs_node
def test_two_tabs_and_an_old_date(play):
    r = play("en", "tabs")
    assert r["kept"] and r["best"] == r["bWins"]
    assert r["today"]["last"] == "2026-12-26" and r["today"]["row"] == 2
    assert r["aWins"] >= 1 and r["after"] == r["today"]                 # yesterday's run, finished after midnight


@needs_node
def test_broken_or_forbidden_storage(play):
    bad = ["", "{", "null", "5", "[]", '{"best":"x","duo":{"a":1},"got":[1,null,"a","a"],"day":{"last":"abc"}}',
           '{"best":[99,-3],"day":{"last":"2026-12-25","first":"7","best":44,"row":-1}}']
    *saved, blocked = play("zh", "stored", json.dumps(bad))
    assert blocked == "played" and len(saved) == len(bad)
    for r in saved:
        assert set(r) == {"best", "hard", "duo", "got", "did", "day"} and 0 <= min(r["best"]) and max(r["best"]) <= 10
        assert all(isinstance(x, str) for x in r["got"] + r["duo"] + r["did"]) and len(set(r["got"])) == len(r["got"])
    assert saved[5]["day"] == {} and saved[6]["day"] == {"last": "2026-12-25", "first": 0, "best": 10, "days": 1, "row": 1}


@needs_node
def test_what_a_loss_offers(play):
    """Rounds 1 to 3: one free replay each, then the one rematch of the run. Every loss says what the chance was."""
    seen = set()
    for losses, ended in play("en", "losses"):
        free, rematch = [k for k, b, *_ in losses if b == "Free replay"], [k for k, b, *_ in losses if b == "Rematch"]
        assert len(set(free)) == len(free) and all(k <= 3 for k in free) and len(rematch) <= 1
        assert ended > 10 or rematch                                    # nobody is out before both were offered
        if ended <= 3:
            assert ended in free
        for _, _, text, shown in losses:                                # the chance is the one on the card that was picked
            assert re.search(rf"win chance was (only )?{shown}", text), (shown, text)
        seen |= set(free)
    assert seen == {1, 2, 3}


@needs_node
def test_with_animations_and_skipping(play):
    """The other tests play with reduced motion. Watching or skipping a game never changes how it ends."""
    (watched, _), (skipped, times), (calm, _) = play("zh", "moving")
    assert watched == skipped == calm and times >= calm


@needs_node
def test_quick_taps(play):
    assert play("en", "taps") == {"players": 1, "album": True, "again": 0, "end": True, "left": [0, 0]}


@needs_node
def test_the_page_plays_like_the_simulated_players(play):
    """The difficulty numbers and the daily table come from scripts/streak_run/players.js; its rules must be the page's."""
    rows = play("zh", "model", "2026-12-25", "40") + play("en", "model", "2028-06-01", "20")
    assert len(rows) == 120 and [r for r in rows if r[2] != r[3]] == [] and len({r[2] for r in rows}) > 5


@needs_node
def test_odds_and_ends(play):
    r = play("en", "odds_and_ends")
    assert r["refused"] == ["Could not copy", ["run_start", "run_end"]]     # nothing was copied, so nothing is counted
    assert r["expert"] == ["?"] * 3 and r["blockedExpert"]                  # no ratings, not even for screen readers
    assert r["hard"] == 1                                                   # another tab does not switch expert mode off
    assert r["header"] == "Best: 10"                                        # a normal run keeps showing the normal best
    assert "does not count" in r["oldButton"] and "does not count" in r["oldEnd"] and r["untouched"]
    assert r["midnight"] == ["Play today's challenge (Dec 26)Same cards and opponents for everyone. Not played yet today", "2026-12-25"]
    first, copied, label = r["second"]
    assert copied == first and f"Your first try: {first}" in label


CHECKS = r"""
const RUN=require("./webui/public/streak_run/engine.js"),G=require("./webui/public/streak_run/goals.js"),fs=require("fs"),dir="./webui/public/streak_run/";
const D=JSON.parse(fs.readFileSync(dir+"data.json")),V=JSON.parse(fs.readFileSync(dir+"daily.json"));RUN.init(D.F);
const L=l=>new Function("D",fs.readFileSync(dir+"text_"+l+".js","utf8")+";return L")(D),zh=L("zh"),en=L("en");
const shape=(x,p)=>typeof x==="function"?[p+"("+x.length+")"]:x&&typeof x==="object"?Object.keys(x).sort().flatMap(k=>shape(x[k],p+"."+k)):[p];
const ids=a=>[...new Set(a)].sort();
"""


@needs_node
def test_both_languages_have_every_text():
    r = node("-e", CHECKS + """console.log(JSON.stringify({zh:shape(zh,""),en:shape(en,""),tasks:ids(G.TASKS.map(t=>t[0])),
        task:Object.keys(en.task).sort(),groups:ids(D.F.map(f=>f[0])),combo:Object.keys(en.combo).sort(),
        teams:D.C.map(c=>c.t).concat(Object.values(D.A)).filter(t=>!D.T[t]),members:D.F.filter(f=>f[1].some(n=>!D.C.some(c=>c.n===n&&c.t===f[2]&&c.d===f[3]))).map(f=>f[0])}))""")
    assert r["zh"] == r["en"]
    assert r["tasks"] == r["task"] and r["groups"] == r["combo"]
    assert r["teams"] == [] and r["members"] == []


@needs_node
def test_the_daily_table_belongs_to_these_rules():
    """`made` changes when cards, opponents, luck or play() change a daily challenge. Then run scripts/streak_run/daily_table.js."""
    r = node("-e", """const t=require("./scripts/streak_run/daily_table.js"),V=JSON.parse(require("fs").readFileSync(t.FILE));
        console.log(JSON.stringify({made:V.made,now:t.fingerprint(V),n:V.use.length,days:t.DAYS,from:V.from,last:t.date(t.DAYS-1)}))""")
    assert r["made"] == r["now"], "the daily challenges changed: run node scripts/streak_run/daily_table.js"
    assert r["n"] == 2 * r["days"] and r["from"] == "2026-12-25" and r["last"] == "2028-12-31"


@needs_node
def test_every_daily_puzzle_is_sound():
    r = node("-e", CHECKS + """const seen={},bad=[];
        for(let i=0;i<V.use.length/2;i++){const day=new Date(Date.parse(V.from)+i*864e5).toISOString().slice(0,10),p=RUN.daily(D.C,D.O,day,RUN.version(V,day)),id=c=>c.n+c.t+c.d;
        const key=JSON.stringify([p.draft.map(o=>o.map(id)),p.ladder.map(l=>l.map(o=>o.s+o.t))]);
        if(seen[key])bad.push(day+" repeats "+seen[key]);seen[key]=day;
        const had={},offer=list=>{list.forEach(o=>{if(o.length!==3||new Set(o.map(c=>c.n)).size!==3||o.some(c=>had[c.n]))bad.push(day+" offers somebody twice")});list.flat().forEach(c=>had[c.n]=1)};
        p.draft.forEach(o=>offer([o]));p.after.forEach(offer);if(p.draft.length!==5||p.after.length!==9)bad.push(day+" length");
        p.draft.forEach((o,j)=>{if(!o.every(c=>c.q.includes(RUN.SLOTS[j])))bad.push(day+" slot "+j)});
        const f=p.ladder.flat().map(o=>o.s+o.t);if(f.length!==19||new Set(f).size!==19)bad.push(day+" opponents")}
        console.log(JSON.stringify({bad,out:[RUN.version(V,"2026-12-24"),RUN.version(V,"2029-01-01")]}))""")
    assert r["bad"] == [] and r["out"] == [0, 0]


@needs_node
def test_merging_two_records():
    r = node("-e", CHECKS + """const day=(l,f,b,d,r)=>({last:l,first:f,best:b,days:d,row:r}),rec=(o)=>G.clean(o),m=(a,b)=>G.merge(rec(a),rec(b));
        const a={best:[3,0],got:["x"],duo:["d"],did:["w3"],day:day("2027-01-02",4,4,2,2)},b={best:[2,5],hard:1,got:["y","x"],day:day("2027-01-01",9,9,1,1)};
        console.log(JSON.stringify([m(a,b),m(b,a),m(a,{day:day("2027-01-02",1,6,2,2)}),m(a,{}),G.before("2027-01-01"),G.before("2028-03-01"),G.counts(rec(a).day,"2027-01-01"),G.counts(rec(a).day,"2027-01-03"),
        G.score(rec(a).day,"2027-01-01",10,true),G.row(rec(a).day,"2027-01-03"),G.row(rec(a).day,"2027-01-04")]))""")
    ab, ba, same, alone, *rest = r
    newer = {"last": "2027-01-02", "first": 4, "best": 4, "days": 2, "row": 2}
    assert ab["day"] == ba["day"] == newer and ab["best"] == ba["best"] == [3, 5]
    assert set(ab["got"]) == set(ba["got"]) == {"x", "y"} and ab["duo"] == ["d"] and ab["did"] == ["w3"] and [ab["hard"], ba["hard"]] == [0, 1]
    assert same["day"] == {**newer, "best": 6} and alone["day"] == newer
    assert rest == ["2026-12-31", "2028-02-29", False, True, newer, 2, 0]


@needs_node
def test_no_game_ends_in_a_draw_and_the_last_ball_decides():
    r = node("-e", CHECKS + """const rnd=RUN.seeded("t"),n={games:0,close:0,bad:0};
        for(let i=0;i<3000;i++){const five=[];while(five.length<5)five.push(RUN.offer(D.C,five,five.length?"mix":"ace",rnd)[0]);
        const o=D.O[Math.floor(rnd()*D.O.length)],g=RUN.play(five,o,rnd,true);n.games++;if(g.call){n.close++;RUN.settle(g,five[0],0,rnd)}
        if(g.us===g.them||g.win!==(g.us>g.them)||g.a[g.a.length-1]!==g.us||g.b[g.b.length-1]!==g.them||g.pts.some(p=>!(p>=0)))n.bad++;
        const p=RUN.odds(five,o);if(!(p>0&&p<1))n.bad++}console.log(JSON.stringify(n))""")
    assert r["games"] == 3000 and r["bad"] == 0 and 300 < r["close"] < 2000


def test_sitemap_date_is_not_in_the_future():
    assert R.UPDATED <= dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()     # Taiwan is a day ahead of CI every morning
