"""English pages (/en/ and below): the daily game "Five Clues" with practice, the streak run game (run_page.py), remaining schedule strength, playoff odds,
about and privacy. Own shell (menu, footer) in English; data and engine are shared with the Chinese pages."""
from __future__ import annotations

import datetime as dt
import json
from typing import Dict, List, Optional

from webui.public import en_guess as E, seo, site
from webui.public.en_guess import CONF, md, nickname
from webui.public.guess import TEAMS, TRIES, Puzzle
from webui.public.home_tip import home_tip
from webui.public.hardest import BIG, Rest, STRONG, has_hardest, signed
from webui.public.model import View
from webui.public.outlook import N_SIMS, Outlook
from webui.public.render import CSS, badge_html
from webui.public.run_page import EN_NAME as RUN, EN_RUN_PATH, RUN_PATH, en_run_page
from webui.public.similar_page import similar_page
from webui.public.standings import data_date
from webui.public.stats import ET
from webui.public.team_meta import TEAM_META

BRAND = site.EN_NAME
GAME, STRENGTH, ODDS, ABOUT, MORE = "/en/", "/en/schedule-strength/", "/en/playoff-odds/", "/en/about/", "/en/more.json"
NAV = [(GAME, "Daily game"), (EN_RUN_PATH, RUN), (STRENGTH, "Schedule strength"), (ODDS, "Playoff odds"), (ABOUT, "About")]
SAME_IN_CHINESE = {GAME: "/guess/", EN_RUN_PATH: RUN_PATH, STRENGTH: "/hardest/", ODDS: "/playoffs/"}
AHEAD = 2


# ---------------------------------------------------------------- shell
def document(head_html: str, page: seo.Page, paths: frozenset) -> str:
    nav = "".join(f'<li><a href="{p}"{" aria-current=" + chr(34) + "page" + chr(34) if p == page.path else ""}>{t}</a></li>' for p, t in NAV if p in paths)
    brand = f'<span class="mark" aria-hidden="true"></span><span class="bn">{BRAND}</span>'
    stamp = f'<p>Data updated {md(page.updated_at.astimezone(ET).date())}, US Eastern</p>' if page.updated_at else ""
    year = f'<p class="ft-copy">© <span class="n">{page.now_utc.astimezone(ET).year}</span> {BRAND}</p>' if page.now_utc else ""
    zh = SAME_IN_CHINESE.get(page.path, "/")
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n' + head_html + f"\n<style>{CSS}</style>\n</head>\n<body>\n"
        '<a class="skip" href="#main">Skip to content</a>\n'
        f'<header class="top"><div class="wrap"><a class="brand" href="{GAME}">{brand}</a><nav aria-label="Main menu"><ul>{nav}</ul></nav></div></header>\n'
        f'<main id="main"><div class="wrap">\n{page.body}\n</div></main>\n'
        f'<footer class="site-foot"><div class="wrap"><div class="ft-hero"><a class="ft-brand" href="{GAME}">{brand}</a>'
        '<p class="ft-promise">One NBA team a day, five clues</p></div><div class="ft-grid">'
        f'<nav class="ft-col" aria-label="Pages"><p class="fh">Pages</p><ul>{nav}</ul></nav>'
        f'<nav class="ft-col" aria-label="Language"><p class="fh">Language</p><ul><li><a href="{zh if zh in paths else "/"}" lang="zh-Hant" hreflang="zh-Hant-TW">中文版</a></li></ul></nav>'
        f'<div class="ft-col"><p class="fh">Data</p><p>Scores and schedules from balldontlie</p>{stamp}</div></div>'
        '<div class="ft-legal"><p>Not affiliated with, sponsored by or endorsed by the NBA or any team. '
        f'Estimates come from past scores and can be wrong.</p>{year}</div></div></footer>\n</body>\n</html>\n')


# ---------------------------------------------------------------- game
def _code(t: str, n: int) -> int:
    return (TEAMS.index(t) * 7 + n) % 30


def _note(p: Puzzle) -> str:
    return f"Clues use {p.season} regular-season games through {md(p.until)}."


def _picker() -> str:
    out = []
    for zh, conf in CONF.items():
        b = "".join(f'<button type="button" data-t="{t}">{badge_html(t)}<span>{nickname(t)}</span></button>'
                    for t in TEAMS if TEAM_META[t][0] == zh)
        out.append(f'<h2>{conf}</h2><div class="gs-p">{b}</div>')
    return f'<div id="gs-pick">{"".join(out)}</div>'


SCRIPT = r"""<script id="guess-js">(function(){
var P=__PUZZLES__,T=__TEAMS__,N=__TRIES__,KEY="five-clues",$=function(i){return document.getElementById(i)};if(!$("gs"))return;
function clock(){var s=new Date().toLocaleString("sv-SE",{timeZone:"America/New_York"}).split(" "),h=s[1].split(":");return [Date.parse(s[0]+"T00:00:00Z")/864e5,h[0]*60+ +h[1]]}
var today=clock()[0],daily=null,before=null,m={},more=null,X=null,codes=T.map(function(t){return t[0]});
P.forEach(function(x){if(x.d===today)daily=x;if(x.d===today-1)before=x});
document.addEventListener("visibilitychange",function(){if(!document.hidden&&clock()[0]!==today&&!(X&&X.y))location.reload()});
function team(a,n){return T[((a-n)%30+30)%30*13%30]}
function esc(s){var e=document.createElement("i");e.textContent=s;return e.innerHTML}
function hit(name){if(window.gtag)gtag("event",name,{mode:X.y?"practice":"daily",tries:X.g.length})}
try{m=JSON.parse(localStorage.getItem(KEY))||{}}catch(e){}
if(typeof m!=="object"||Array.isArray(m))m={};
if(before)$("gs-last").innerHTML="<h2>Yesterday's answer</h2><p>#"+before.n+": the "+esc(team(before.a,before.n)[1])+'. '+before.t+'</p><ol class="gs-o"><li>'+before.c.join("</li><li>")+"</li></ol>";
else $("gs-last").innerHTML="";
function name(c){return T[codes.indexOf(c)][1]}
function won(){return X.g[X.g.length-1]===X.A[0]}
function over(){return won()||X.g.length>=N}
function save(){if(X.y)return;m.n=X.n;m.g=X.g;try{localStorage.setItem(KEY,JSON.stringify(m))}catch(e){}}
function play(x){$("gs-pick").hidden=false;X=x;$("gs-no").textContent=x.y?"Practice: "+x.y+" season":"#"+x.n;$("gs-note").textContent=x.t;draw()}
function draw(){
var end=over(),k=end?N:X.g.length+1,h="";
for(var i=0;i<N;i++)h+='<li class="'+(i>=k?"off":!end&&i===k-1?"new":"")+'"><span class="n">'+(i+1)+"</span><div>"+(i<k?X.c[i]:"Opens after a wrong guess")+"</div></li>";
$("gs-clues").innerHTML='<ol class="gs-c">'+h+"</ol>";
var run=!X.y&&m.lw>=X.n-1&&m.st>0?m.st:0;
$("gs-say").textContent=end?"":X.g.length?"Not the "+name(X.g[X.g.length-1])+". "+(N-X.g.length)+(N-X.g.length===1?" guess":" guesses")+" left.":(run?"Current streak: "+run+". ":"")+"You have "+N+" guesses.";
$("gs-pick").hidden=end;$("gs-prac").hidden=end;
document.querySelectorAll("#gs-pick button").forEach(function(b){b.disabled=X.g.indexOf(b.dataset.t)>=0});
var f=$("gs-fin");f.hidden=!end;if(window.homeTip)homeTip(end?$("gs-pick"):null);if(!end)return;
var left=1440-clock()[1],wait=(left>=60?Math.floor(left/60)+" h ":"")+left%60+" min";
f.innerHTML="<h2>"+(won()?"Got it in "+X.g.length+". ":"")+(X.y?"It was the "+X.y+" ":won()?"It's the ":"It was the ")+esc(X.A[1])+".</h2><p>"
+(X.y?"Practice does not change your streak.":(won()?"Streak: "+m.st+". ":"")+"Played "+m.pl+", solved "+m.w+". Next team in "+wait+".")+"</p>"
+(X.y?"":'<button type="button" id="gs-share">Share result</button>')+'<button type="button" id="gs-again">Play another</button>'+(X.y&&daily?'<button type="button" id="gs-back">Back to today</button>':"")+'<a href="__RUN__">Play __RUNNAME__</a>';
$("gs-again").onclick=another;if($("gs-back"))$("gs-back").onclick=function(){start()};if($("gs-share"))$("gs-share").onclick=share}
function share(){var b=this,x="Five Clues #"+X.n+" "+(won()?X.g.length:"X")+"/"+N+"\n"+X.g.map(function(g){return g===X.A[0]?"\u{1F7E9}":"\u{1F7E5}"}).join("")+"\n__URL__";
function done(t){b.textContent=t}hit("share_result");
if(navigator.share&&matchMedia("(pointer:coarse)").matches){navigator.share({text:x}).catch(function(){});return}
if(!navigator.clipboard)return done("Copying is not available");navigator.clipboard.writeText(x).then(function(){done("Copied")},function(){done("Could not copy")})}
function another(){var b=this;
function deal(){if(!more.length)return b.textContent="No more puzzles";var i=Math.floor(Math.random()*more.length),x=more.splice(i,1)[0];
play({c:x.c,y:x.y,t:"Clues use the "+x.y+" regular season.",A:team(x.a,x.n),g:[]});show($("gs"))}
if(more)return deal();b.textContent="Loading";
fetch("__MORE__").then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(j){more=j;deal();$("gs-go").textContent="Start practice"}).catch(function(){b.textContent="Could not load. Try again"})}
function show(e){e.scrollIntoView({block:"start"})}
function read(){var c=document.querySelector(".gs-c .new div"),i=c.querySelector("[role=img]"),s=document.createElement("span");s.className="vh";
s.textContent=" New clue: "+c.textContent+(i?": "+i.getAttribute("aria-label"):"");$("gs-say").appendChild(s)}
document.querySelectorAll("#gs-pick button").forEach(function(b){b.onclick=function(){
if(!X)return;if(!X.y&&clock()[0]!==today)return location.reload();
if(over()||X.g.indexOf(b.dataset.t)>=0)return;if(!X.g.length)hit("game_start");X.g.push(b.dataset.t);
if(over()){hit("game_end");if(!X.y){m.pl=(m.pl||0)+1;if(won()){m.w=(m.w||0)+1;m.st=m.lw===X.n-1?(m.st||0)+1:1;m.lw=X.n}else{m.w=m.w||0;m.st=0}}}
save();draw();var f=$("gs-fin");if(over())f.focus({preventScroll:true});else read();show(over()?f:$("gs-clues"))}});
$("gs-go").onclick=another;
function start(){if(!daily){$("gs-no").textContent="";$("gs-clues").innerHTML="";$("gs-pick").hidden=true;$("gs-say").textContent="Today's puzzle is not ready yet. Try practice, or come back later.";$("gs-note").textContent="";return}
play({c:daily.c,n:daily.n,t:daily.t,A:team(daily.a,daily.n),g:m.n===daily.n&&Array.isArray(m.g)?m.g.filter(function(g){return codes.indexOf(g)>=0}).slice(0,N):[]})}
start()})();</script>"""


def _js(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def _script(ps: List[Puzzle]) -> str:
    data = [dict(d=(p.day - dt.date(1970, 1, 1)).days, n=p.number, a=_code(p.answer, p.number), t=_note(p), c=list(p.clues)) for p in ps]
    return (SCRIPT.replace("__PUZZLES__", _js(data)).replace("__TEAMS__", _js([[t, nickname(t)] for t in TEAMS]))
            .replace("__TRIES__", str(TRIES)).replace("__URL__", site.SITE_URL + GAME).replace("__MORE__", MORE).replace("__RUNNAME__", RUN).replace("__RUN__", EN_RUN_PATH))


def _practice_json(v: View) -> str:
    return json.dumps([dict(y=p.season, n=i % 30, a=_code(p.answer, i % 30), c=list(p.clues)) for i, p in enumerate(E.practice(v))],
                      ensure_ascii=False, separators=(",", ":"))


def game_page(v: View) -> Optional[seo.Page]:
    today = v.now_utc.astimezone(ET).date()
    now = E.puzzle(v, today)
    if now is None:
        return None
    before = E.puzzle(v, today - dt.timedelta(days=1))
    ahead = [E.puzzle(v, today + dt.timedelta(days=k)) for k in range(1, AHEAD + 1)]
    clues = "".join(f'<li class="{"new" if i == 0 else "off"}"><span class="n">{i + 1}</span><div>{c if i == 0 else "Opens after a wrong guess"}</div></li>'
                    for i, c in enumerate(now.clues))
    last = ""
    if before is not None:
        last = (f"<h2>Yesterday's answer</h2><p>#{before.number}: the {nickname(before.answer)}. {_note(before)}</p>"
                f'<ol class="gs-o">{"".join(f"<li>{c}</li>" for c in before.clues)}</ol>')
    body = (f'<div class="gs" id="gs"><h1>Guess the NBA team <span class="nb" id="gs-no">#{now.number}</span></h1>'
            '<p class="bk-l">Start with one clue. Every wrong guess opens an easier one.</p>'
            f'<div id="gs-clues"><ol class="gs-c">{clues}</ol></div>'
            f'<p id="gs-say" class="gs-l" aria-live="polite">You have {TRIES} guesses.</p>'
            '<section id="gs-fin" class="gs-f" tabindex="-1" hidden></section>'
            + _picker() + f'<p class="meta" id="gs-note">{_note(now)}</p>'
            + f'<a class="run-in" href="{EN_RUN_PATH}"><b>{RUN}</b><span>Pick five NBA stars and beat 10 real teams in a row</span><em>Play</em></a>'
            + '<section id="gs-prac"><h2>Practice</h2><p>Want more than one a day? Play teams from past seasons, as many as you like.</p>'
            '<button type="button" class="gs-b" id="gs-go">Start practice</button></section>'
            f'<div id="gs-last">{last}</div>'
            "<h2>How to play</h2><p>Like Wordle, there is one puzzle a day and only a few guesses, but the answer is an NBA team, not a word. "
            "Each day has one mystery team out of 30, the same for everyone. There are five clues, from hard to easy: "
            "results, rankings, form, places and names, and the mix changes daily. A new team arrives at midnight US Eastern time. "
            "Your guesses and streak stay in your browser.</p>"
            f'<p class="meta">{BRAND} is not affiliated with Wordle or The New York Times.</p>'
            "<noscript><p>The game needs JavaScript.</p></noscript></div>"
            + home_tip("en") + _script([p for p in [before, now, *ahead] if p is not None]))
    return seo.Page(GAME, f"Guess the NBA Team: A Daily Game Like Wordle | {BRAND}",
                    "Free daily NBA game like Wordle: name the mystery team from five clues built on real results and rankings. "
                    "New team every day, plus practice with past seasons.",
                    body, lastmod=today, lang="en", files={MORE: _practice_json(v)}, app=BRAND)


# ---------------------------------------------------------------- schedule strength
def _own(t: str) -> str:
    n = nickname(t)
    return n + ("'" if n.endswith("s") else "'s")


def strength_page(v: View, rs: List[Rest]) -> Optional[seo.Page]:
    if not has_hardest(rs):
        return None
    hard, easy, season = rs[0], rs[-1], v.current_season
    scale = max(max(abs(r.diff) for r in rs), BIG)

    def row(k: int, r: Rest) -> str:
        cls = ' class="hard"' if r.diff <= -BIG else ' class="easy"' if r.diff >= BIG else ""
        said = f"An average team would win {abs(r.diff):.1f} {'fewer' if r.diff < 0 else 'more'} games than on an average schedule"
        return (f'<li{cls}><span class="n rk">{k}</span><span class="nm">{badge_html(r.abbr)}<b>{nickname(r.abbr)}</b></span>'
                f'<span class="hrd-t" role="img" aria-label="{said}"><i style="{"right" if r.diff < 0 else "left"}:50%;width:{abs(r.diff) / scale * 50:.1f}%"></i></span>'
                f'<b class="n df">{signed(r.diff)}</b><span class="x"><span class="n">{r.home} H, {r.games - r.home} A</span>'
                f'<span class="n">{r.strong} vs top {STRONG}</span><span class="n">{r.back_to_back} B2B</span></span></li>')
    lead = (f"The {nickname(hard.abbr)} have the hardest schedule left, the {nickname(easy.abbr)} the easiest. An average team would win "
            f"{abs(hard.diff):.1f} fewer games on the {_own(hard.abbr)} schedule than on a typical one, and {abs(easy.diff):.1f} more on the {_own(easy.abbr)}."
            if hard.diff <= -BIG or easy.diff >= BIG else "All 30 remaining schedules are about equally hard: the difference is under half a win.")
    close = sum(abs(r.diff) < BIG for r in rs)
    most, least = max(r.back_to_back for r in rs), min(r.back_to_back for r in rs)

    def those(n: int) -> str:
        return ", ".join(nickname(r.abbr) for r in rs if r.back_to_back == n)
    body = ("<h1>Hardest remaining schedules</h1>" f'<p class="bk-l">{lead}</p>'
            f'<p class="meta bk-m">{season} regular season, updated daily, hardest first.</p>'
            '<p class="hrd-k"><span>Fewer wins</span><span>More wins</span></p>'
            f'<ol class="hrd">{"".join(row(k, r) for k, r in enumerate(rs, 1))}</ol>'
            f'<p class="meta">H: home games. A: away games. Top {STRONG}: by our power ratings today. B2B: games on the second night of a back-to-back.</p>'
            f"<h2>How much does it matter?</h2><p>Less than the ranking suggests. {close} of the 30 schedules are within half a win of a typical one.</p>"
            + (f"<h2>Most back-to-backs left</h2><p>Most: {those(most)}, {most}. Fewest: {those(least)}, {least}.</p>" if most != least else "")
            + "<h2>How it works</h2><p>We take a team that is exactly league average and play out each remaining schedule. The chance to win every game comes from the "
              "opponent's current Elo rating and home court. The total is compared with the average of all 30 schedules. "
              "Rankings based only on opponents' winning percentage ignore home court, so the order can differ. Injuries and rest are not included.</p>"
            + _play())
    return seo.Page(STRENGTH, f"NBA Remaining Strength of Schedule {season}: Hardest and Easiest | {BRAND}",
                    f"NBA remaining strength of schedule for {season}, ranked for all 30 teams in wins gained or lost, with home games, top opponents and back-to-backs. Updated daily.",
                    body, lastmod=data_date(v), lang="en", crumbs=[(BRAND, GAME), ("Schedule strength", None)])


def _play() -> str:
    return f'<p><a href="{GAME}">Play today\'s mystery team</a></p>'


# ---------------------------------------------------------------- playoff odds
def _odds(p: float) -> str:
    """Never 0% or 100%: all simulations agreeing does not mean a team has clinched or is eliminated."""
    return "&lt;1%" if p < 0.005 else "&gt;99%" if p >= 0.995 else f"{int(p * 100 + 0.5)}%"


def odds_page(v: View, o: Optional[Outlook]) -> Optional[seo.Page]:
    if o is None:
        return None
    season = v.current_season
    order = sorted(o.now, key=lambda t: (-o.now[t].title, -o.now[t].playoff, -o.now[t].exp_w, t))
    top = o.now[order[0]]
    rows = "".join(f'<tr><th scope="row"><span class="nm">{badge_html(t)}<b>{nickname(t)}</b></span></th><td class="n">{x.wins_now}-{x.losses_now}</td>'
                   f'<td class="n">{x.exp_w:.0f}</td><td class="n">{_odds(x.playoff)}</td><td class="n fi">{_odds(x.finals)}</td><td class="n"><b>{_odds(x.title)}</b></td></tr>'
                   for t in order for x in [o.now[t]])
    body = (f'<h1>NBA playoff odds <span class="nb">{season}</span></h1>'
            f'<p class="bk-l">The {nickname(order[0])} win the title in {round(top.title * N_SIMS):,} of {N_SIMS:,} simulated seasons, more than any other team.</p>'
            '<p class="meta bk-m">Based on scores and the remaining schedule only. Injuries are not included. Updated daily.</p>'
            '<table class="en-o"><thead><tr><th scope="col">Team</th><th scope="col">Record</th><th scope="col">Proj. wins</th><th scope="col">Playoffs</th>'
            f'<th scope="col" class="fi">Finals</th><th scope="col">Title</th></tr></thead><tbody>{rows}</tbody></table>'
            f"<h2>How it works</h2><p>Each team has an Elo rating built from past results. We play the rest of the season, the play-in and the playoffs {N_SIMS:,} times "
            "and count how often each team gets there. Playoffs means the final 16, including teams that come through the play-in. "
            "These are estimates, not betting advice.</p>" + _play())
    return seo.Page(ODDS, f"NBA Playoff Odds {season}: All 30 Teams, Updated Daily | {BRAND}",
                    f"NBA playoff odds for {season}: projected wins and the chance of every team to make the playoffs, reach the Finals and win the title, from {N_SIMS:,} simulations a day.",
                    body, lastmod=data_date(v), lang="en", crumbs=[(BRAND, GAME), ("Playoff odds", None)])


# ---------------------------------------------------------------- about
def about_page() -> seo.Page:
    ads = ("<p>This site shows ads from Google AdSense. Google and its partners may use cookies to choose and measure ads. "
           'You can turn off personalized ads in <a href="https://adssettings.google.com/" rel="noopener">Google Ads Settings</a>.</p>' if site.ADS_LIVE else "")
    stats = ('<p>We use Google Analytics 4 to count visits. It sets cookies (_ga and names starting with _ga_) and records pages viewed, time, device and browser type, '
             'rough location, the game mode, whether a game was started, finished or shared, and the number of guesses or wins. It does not collect your name or email. '
             'To opt out, add ?stats=off to the address of any page here: this browser is then no longer counted. The setting is stored in the browser, so set it again after clearing your browsing data. You can also block cookies or install '
             '<a href="https://tools.google.com/dlpage/gaoptout" rel="noopener">Google\'s opt-out add-on</a>. See the '
             '<a href="https://policies.google.com/privacy" rel="noopener">Google privacy policy</a>.</p>' if site.GA_MEASUREMENT_ID else "")
    body = (f"<h1>About {BRAND}</h1><p>{BRAND} is a free daily game: one mystery NBA team, five clues. The clues are made from real scores and schedules. "
            f'A second game, <a href="{EN_RUN_PATH}">{RUN}</a>, sends a team of stars against 10 real NBA teams. '
            "It is part of a Taiwanese site that publishes NBA win probabilities before every game and keeps the results public.</p>"
            f'<p>It is an independent fan project, not affiliated with the NBA or any team. Scores and schedules come from balldontlie. Questions: see the <a href="/contact/">contact page</a> (in Chinese, with an email address).</p>'
            f'<h2 id="privacy">Privacy</h2><p>No account is needed. Your guesses, streak, game records and the hints you have closed are saved only in your own browser (localStorage); clearing your browsing data deletes them.</p>{stats}{ads}'
            f"<p>Last updated: {site.PRIVACY_UPDATED}.</p>")
    return seo.Page(ABOUT, f"About and Privacy | {BRAND}", f"What {BRAND} is, where its data comes from, and what it stores about visitors.",
                    body, lang="en", lastmod=dt.date.fromisoformat(site.PRIVACY_UPDATED), crumbs=[(BRAND, GAME), ("About", None)])


def en_pages(v: View, outlook: Optional[Outlook], rest: List[Rest]) -> List[seo.Page]:
    game = game_page(v)
    if game is None:                # every English page leads to the game
        return []
    return [p for p in [game, en_run_page(), similar_page(), strength_page(v, rest), odds_page(v, outlook), about_page()] if p is not None]


def pair_up(pages: List[seo.Page]) -> None:
    """Tell search engines which pages are the same page in the other language."""
    by: Dict[str, seo.Page] = {p.path: p for p in pages}
    for en, zh in SAME_IN_CHINESE.items():
        if en in by and zh in by:
            by[en].alternate = by[zh].alternate = (zh, en)
