"""The ?stats=off switch and the game events, run in Node with a stub browser (skipped when Node is missing)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

from tests.test_public_outlook import NOW, season, view
from webui.public import en_guess as E, en_pages, guess as G, guess_page, pages, seo, site
from webui.public.render import CSS

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node is not installed")
GA = "G-TEST123456"
NOW_MS = int(NOW.timestamp() * 1000)

# a page just big enough for the head snippet and the two game scripts
BROWSER = r"""
const R=Date;class D extends R{constructor(...a){a.length?super(...a):super(__NOW__)}static now(){return __NOW__}}globalThis.Date=D;
const store=__STORE__,blocked=__BLOCKED__;
globalThis.localStorage={getItem(k){if(blocked)throw 1;return k in store?store[k]:null},setItem(k,v){if(blocked)throw 1;store[k]=String(v)},removeItem(k){if(blocked)throw 1;delete store[k]}};
const added=[],els={};
function el(){return {style:{},dataset:{},hidden:false,disabled:false,set textContent(s){this._t=String(s);this.innerHTML=this._t},get textContent(){return this._t||""},
innerHTML:"",appendChild(){},setAttribute(){},getAttribute(){return ""},scrollIntoView(){},focus(){},remove(){},querySelector(){return el()}}}
const teams=__CODES__.map(c=>{const b=el();b.dataset.t=c;return b});
globalThis.window=globalThis;globalThis.location={search:__SEARCH__,href:"https://x.test/guess/"+__SEARCH__+"#a",reload(){}};
const bar=[],heard={};globalThis.history={replaceState(a,b,u){bar.push(u)}};globalThis.addEventListener=(n,f)=>{heard[n]=f};
globalThis.document={documentElement:{lang:__LANG__},hidden:false,createElement:el,addEventListener(n,f){if(n==="DOMContentLoaded")f()},
head:{appendChild(e){added.push(e.src)}},body:{appendChild(e){added.push("note:"+e.textContent)}},
getElementById(i){return els[i]||(els[i]=el())},querySelector(){return el()},querySelectorAll(){return teams}};
Object.defineProperty(globalThis,"navigator",{value:{clipboard:{writeText:()=>Promise.resolve()}}});
globalThis.matchMedia=()=>({matches:false});
const later=setTimeout;globalThis.setTimeout=(f,ms)=>later(f,ms).unref();      // the 8 s note must not keep Node waiting
const run=s=>(0,eval)(s);
"""


def js(body: str, search: str = "", store: dict | None = None, blocked: bool = False, lang: str = "zh-Hant") -> dict:
    pre = (BROWSER.replace("__NOW__", str(NOW_MS)).replace("__STORE__", json.dumps(store or {}))
           .replace("__BLOCKED__", json.dumps(blocked)).replace("__SEARCH__", json.dumps(search))
           .replace("__LANG__", json.dumps(lang)).replace("__CODES__", json.dumps(G.TEAMS)))
    out = subprocess.run([NODE, "-"], input=pre + body, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def scripts(html: str) -> list:
    return re.findall(r"<script(?: id=\"[\w-]+\")?>(.*?)</script>", html, re.S)


@pytest.fixture
def snippet(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", GA)
    return scripts(seo.ga_snippet())


def head_run(snippet, **kw) -> dict:
    return js(f"{json.dumps(snippet)}.forEach(run);console.log(JSON.stringify({{added,store,gtag:typeof window.gtag,"
              "sent:(window.dataLayer||[]).length,bar}))", **kw)


def loaded(r) -> bool:
    return any("googletagmanager.com/gtag/js?id=" + GA in x for x in r["added"])


def notes(r) -> list:
    return [x[5:] for x in r["added"] if x.startswith("note:")]


@needs_node
def test_counted_by_default(snippet):
    r = head_run(snippet)
    assert loaded(r) and r["gtag"] == "function" and r["sent"] == 2 and not notes(r) and r["store"] == {}


@needs_node
def test_off_is_remembered_and_nothing_loads(snippet):
    r = head_run(snippet, search="?stats=off")
    assert not loaded(r) and r["gtag"] == "undefined" and r["sent"] == 0 and len(notes(r)) == 1
    later = head_run(snippet, store=r["store"])
    assert not loaded(later) and later["gtag"] == "undefined" and not notes(later)


@needs_node
def test_on_removes_the_flag(snippet):
    off = head_run(snippet, search="?stats=off")["store"]
    r = head_run(snippet, search="?a=1&stats=on", store=off)
    assert loaded(r) and r["store"] == {} and len(notes(r)) == 1


@needs_node
def test_blocked_storage_counts_as_normal_and_says_so(snippet):
    r = head_run(snippet, search="?stats=off", blocked=True)
    assert loaded(r) and notes(r) == ["這個瀏覽器無法儲存設定，仍會計入統計"]
    assert loaded(head_run(snippet, blocked=True))


@needs_node
def test_the_switch_leaves_the_address_bar(snippet):
    assert head_run(snippet, search="?stats=off")["bar"] == ["/guess/#a"]
    assert head_run(snippet, search="?a=1&stats=on")["bar"] == ["/guess/?a=1#a"]
    assert head_run(snippet, search="?a=1")["bar"] == []


@needs_node
def test_open_tabs_follow_the_switch(snippet):
    r = js(f"{json.dumps(snippet)}.forEach(run);const id='ga-disable-{GA}',seen=[window[id]];"
           "for(const [key,newValue] of [['other','1'],['stats-off','1'],['stats-off',null]]){heard.storage({key,newValue});seen.push(window[id])}"
           "console.log(JSON.stringify(seen.map(x=>!!x)))")
    assert r == [False, False, True, False]


@needs_node
def test_a_page_restored_with_the_back_button_reads_the_switch_again(snippet):
    r = js(f"{json.dumps(snippet)}.forEach(run);const id='ga-disable-{GA}',seen=[];"
           "for(const v of ['1',null]){if(v)store['stats-off']=v;else delete store['stats-off'];heard.pageshow();seen.push(window[id])}"
           "console.log(JSON.stringify(seen))")
    assert r == [True, False]


def test_both_privacy_texts_say_how_to_opt_out(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", GA)
    ps = {p.path: p for p in pages.build_pages(view([]))}
    assert "?stats=off" in ps["/privacy/"].body and "?stats=off" in en_pages.about_page().body
    assert ps["/privacy/"].lastmod.isoformat() == site.PRIVACY_UPDATED


@needs_node
def test_english_pages_confirm_in_english(snippet):
    for search, word in (("?stats=off", "no longer counted"), ("?stats=on", "counted in visit statistics again")):
        said = notes(head_run(snippet, search=search, lang="en"))[0]
        assert word in said and not re.search(r"[\u4e00-\u9fff]", said)


def test_chinese_confirmations_use_no_forbidden_word(monkeypatch):
    monkeypatch.setattr(site, "GA_MEASUREMENT_ID", GA)
    assert not [w for w in site.FORBIDDEN_COPY if w in seo.ga_snippet()]


# ---------------- game events ----------------
@pytest.fixture(scope="module")
def games_html():
    day = NOW.date()
    old = E.EPOCH, G.EPOCH
    E.EPOCH = G.EPOCH = day.replace(day=1)
    try:
        v = view(season())
        return {"zh": guess_page.guess_page(v).body, "en": en_pages.game_page(v).body}
    finally:
        E.EPOCH, G.EPOCH = old


PLAY = """run(%s);
for(const b of teams){if(!els["gs-fin"].hidden)break;if(!b.disabled)b.onclick()}
const share=els["gs-share"];if(share)share.onclick();
console.log(JSON.stringify({sent,store}))"""


def play(html: str, counted: bool = True, **kw) -> dict:
    gtag = "const sent=[];" + ("window.gtag=(...a)=>sent.push(a);" if counted else "")
    return js(gtag + PLAY % json.dumps(scripts(html)[-1]), **kw)


@needs_node
@pytest.mark.parametrize("lang", ["zh", "en"])
def test_both_games_send_the_same_events(games_html, lang):
    sent = play(games_html[lang])["sent"]
    assert [a[:2] for a in sent] == [["event", "game_start"], ["event", "game_end"], ["event", "share_result"]]
    assert all(set(a[2]) == {"mode", "tries"} and a[2]["mode"] == "daily" for a in sent)
    assert sent[0][2]["tries"] == 0 and 1 <= sent[1][2]["tries"] <= 5 and sent[2][2]["tries"] == sent[1][2]["tries"]


@needs_node
@pytest.mark.parametrize("lang", ["zh", "en"])
def test_reopening_a_finished_game_sends_no_start_or_end(games_html, lang):
    again = play(games_html[lang], store=play(games_html[lang])["store"])["sent"]
    assert [a[1] for a in again] == ["share_result"]      # play() presses the share button; nothing else is new


@needs_node
@pytest.mark.parametrize("lang,key", [("zh", "nba-guess"), ("en", "five-clues")])
def test_game_plays_and_saves_the_same_without_analytics(games_html, lang, key):
    off = play(games_html[lang], counted=False)
    assert off["sent"] == [] and off["store"] == play(games_html[lang])["store"]
    saved = json.loads(off["store"][key])
    assert set(saved) >= {"n", "g", "pl", "w"} and saved["pl"] == 1


# ---------------- phone layout (the rules; widths are measured in a real browser) ----------------
def test_phone_rules_fold_unopened_clues_and_widen_english_names():
    phone = CSS[CSS.index(".gs-c{display:flex"):]
    assert ".gs-c li.off{flex:1 1 0" in phone and ".gs-c li.off>div{position:absolute" in phone
    assert "html[lang=en] .gs-p{grid-template-columns:repeat(4,minmax(0,1fr));gap:4px}" in phone
    sizes = [int(x) for x in re.findall(r"font-size:(\d+)px", phone)]
    assert sizes and min(sizes) >= 15
