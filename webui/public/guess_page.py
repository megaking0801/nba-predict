"""Guess-the-team page (/guess/): one team a day, a wrong guess opens the next clue. Static: the page carries the
puzzles of yesterday, today and the next two days, and its script picks the one of the current day in Taiwan, so the
question changes at midnight without a new build. Guesses and the streak stay in the visitor's own browser."""
from __future__ import annotations

import datetime as dt
import json
from typing import List, Optional

from webui.public import guess, seo, site
from webui.public.guess import TEAMS, TRIES, Puzzle
from webui.public.home_tip import home_tip
from webui.public.model import View
from webui.public.render import badge_html, breadcrumb, team_name
from webui.public.run_page import RUN_PATH
from webui.public.stats import taipei
from webui.public.team_meta import TEAM_META

GUESS_PATH = "/guess/"
AHEAD = 2


def _code(p: Puzzle) -> int:
    """The answer, not readable at a glance in the page source (this is a game, not a secret)."""
    return (TEAMS.index(p.answer) * 7 + p.number) % 30


def _note(p: Puzzle) -> str:
    return f"線索用 {p.season} 例行賽，計至 {p.until.month}/{p.until.day}（美東）。"


def _clue_list(p: Puzzle, shown: int) -> str:
    rows = "".join(f'<li class="{"off" if i >= shown else "new" if i == shown - 1 and shown < TRIES else ""}"><span class="n">{i + 1}</span><div>'
                   f'{c if i < shown else "猜錯就打開"}</div></li>' for i, c in enumerate(p.clues))
    return f'<ol class="gs-c">{rows}</ol>'


def _picker() -> str:
    out = []
    for conf in ("東區", "西區"):
        b = "".join(f'<button type="button" data-t="{t}">{badge_html(t)}<span>{team_name(t)}</span></button>'
                    for t in TEAMS if TEAM_META[t][0] == conf)
        out.append(f'<h2>{conf}</h2><div class="gs-p">{b}</div>')
    return f'<div id="gs-pick">{"".join(out)}</div>'


def _last(p: Optional[Puzzle]) -> str:
    """The question before today's, with its answer: readable without the script."""
    if p is None:
        return '<div id="gs-last"></div>'
    items = "".join(f"<li>{c}</li>" for c in p.clues)
    return (f'<div id="gs-last"><h2>上一題的答案</h2><p>第 {p.number} 題（{p.day.month}/{p.day.day}）是'
            f'<a href="/team/{p.answer.lower()}/">{team_name(p.answer)}</a>。{_note(p)}</p><ol class="gs-o">{items}</ol></div>')


SCRIPT = r"""<script id="guess-js">(function(){
var P=__PUZZLES__,T=__TEAMS__,N=__TRIES__,KEY="nba-guess",box=document.getElementById("gs");if(!box)return;
function day(){return Math.floor((Date.now()+288e5)/864e5)}
var today=day(),p=null,before=null,$=function(i){return document.getElementById(i)};
P.forEach(function(x){if(x.d===today)p=x;if(x.d===today-1)before=x});
document.addEventListener("visibilitychange",function(){if(!document.hidden&&day()!==today)location.reload()});
function team(x){return T[((x.a-x.n)%30+30)%30*13%30]}
function go(e,t){e.querySelector("a").href="/team/"+t[0].toLowerCase()+"/"}
function esc(s){var e=document.createElement("i");e.textContent=s;return e.innerHTML}
var L=$("gs-last");
if(before){var b=team(before);L.innerHTML='<h2>上一題的答案</h2><p>第 '+before.n+' 題（'+before.s+'）是<a>'+esc(b[1])+'</a>。'+before.t+'</p><ol class="gs-o"><li>'+before.c.join("</li><li>")+"</li></ol>";go(L,b)}else L.innerHTML="";
if(!p){$("gs-no").textContent="";$("gs-clues").innerHTML="";$("gs-pick").hidden=true;$("gs-say").textContent="今天的題目還沒準備好，請晚點再來。";$("gs-note").textContent="";return}
var A=team(p),m={};
try{m=JSON.parse(localStorage.getItem(KEY))||{}}catch(e){}
if(typeof m!=="object"||Array.isArray(m))m={};
var codes=T.map(function(t){return t[0]}),G=m.n===p.n&&Array.isArray(m.g)?m.g.filter(function(g){return codes.indexOf(g)>=0}).slice(0,N):[];
function name(c){return T[codes.indexOf(c)][1]}
function won(){return G[G.length-1]===A[0]}
function over(){return won()||G.length>=N}
function hit(name){if(window.gtag)gtag("event",name,{mode:"daily",tries:G.length})}
function save(){m.n=p.n;m.g=G;try{localStorage.setItem(KEY,JSON.stringify(m))}catch(e){}}
function draw(){
var end=over(),k=end?N:G.length+1,h="";
for(var i=0;i<N;i++)h+='<li class="'+(i>=k?"off":!end&&i===k-1?"new":"")+'"><span class="n">'+(i+1)+"</span><div>"+(i<k?p.c[i]:"猜錯就打開")+"</div></li>";
$("gs-clues").innerHTML='<ol class="gs-c">'+h+"</ol>";
var run=m.lw>=p.n-1&&m.st>0?m.st:0;
$("gs-say").textContent=end?"":G.length?"不是"+name(G[G.length-1])+"，還有 "+(N-G.length)+" 次機會。":(run?"你已經連續猜中 "+run+" 天。":"")+"有 "+N+" 次機會。";
$("gs-pick").hidden=end;
document.querySelectorAll("#gs-pick button").forEach(function(b){b.disabled=G.indexOf(b.dataset.t)>=0});
var f=$("gs-fin");f.hidden=!end;if(window.homeTip)homeTip(end?$("gs-pick"):null);if(!end)return;
var ms=(today+1)*864e5-(Date.now()+288e5),mins=Math.max(1,Math.ceil(ms/6e4)),left=(mins>=60?Math.floor(mins/60)+" 小時 ":"")+mins%60+" 分";
f.innerHTML="<h2>"+(won()?G.length+" 次猜中，是"+esc(A[1])+"！":"答案是"+esc(A[1]))+"</h2><p>"+(won()?"連續猜中 "+m.st+" 天。":"")+"玩過 "+m.pl+" 題，猜中 "+m.w+" 題。下一題 "+left+"後出。</p>"
+'<button type="button" id="gs-share">複製成績</button><a>看'+esc(A[1])+'的戰績</a><a href="__RUN__">玩連勝闖關</a>';go(f,A);
$("gs-share").onclick=function(){var b=this,x="NBA 猜球隊 第 "+p.n+" 題："+(won()?G.length+"/"+N:"沒猜中")+" "+G.map(function(g){return g===A[0]?"○":"×"}).join("")+"\n__URL__";
function done(t){b.textContent=t}hit("share_result");
if(!navigator.clipboard)return done("這個瀏覽器不能複製");navigator.clipboard.writeText(x).then(function(){done("已複製")},function(){done("複製失敗")})}}
function read(){var c=document.querySelector(".gs-c .new div"),i=c.querySelector("[role=img]"),s=document.createElement("span");s.className="vh";
s.textContent="新線索："+c.textContent+(i?"："+i.getAttribute("aria-label"):"");$("gs-say").appendChild(s)}
$("gs-no").textContent="第 "+p.n+" 題";$("gs-note").textContent=p.t;
document.querySelectorAll("#gs-pick button").forEach(function(b){b.onclick=function(){
if(day()!==today)return location.reload();
if(over()||G.indexOf(b.dataset.t)>=0)return;if(!G.length)hit("game_start");G.push(b.dataset.t);
if(over()){hit("game_end");m.pl=(m.pl||0)+1;if(won()){m.w=(m.w||0)+1;m.st=m.lw===p.n-1?(m.st||0)+1:1;m.lw=p.n}else{m.w=m.w||0;m.st=0}}
save();draw();var f=$("gs-fin");if(over())f.focus({preventScroll:true});else read();
(over()?f:$("gs-clues")).scrollIntoView({block:"start"})}});
draw()})();</script>"""


def _script(ps: List[Puzzle]) -> str:
    data = [dict(d=(p.day - dt.date(1970, 1, 1)).days, n=p.number, s=f"{p.day.month}/{p.day.day}", a=_code(p), t=_note(p),
                 c=list(p.clues)) for p in ps]
    js = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return (SCRIPT.replace("__PUZZLES__", js(data)).replace("__TEAMS__", js([[t, team_name(t)] for t in TEAMS]))
            .replace("__TRIES__", str(TRIES)).replace("__URL__", site.SITE_URL + GUESS_PATH).replace("__RUN__", RUN_PATH))


def has_guess(v: View) -> bool:
    return guess.puzzle(v, taipei(v.now_utc).date()) is not None


def guess_page(v: View) -> Optional[seo.Page]:
    today = taipei(v.now_utc).date()
    now = guess.puzzle(v, today)
    if now is None:
        return None
    before = guess.puzzle(v, today - dt.timedelta(days=1))
    ahead = [guess.puzzle(v, today + dt.timedelta(days=k)) for k in range(1, AHEAD + 1)]
    crumbs = [("首頁", "/"), ("猜球隊", None)]
    body = (breadcrumb(*crumbs)
            + f'<div class="gs" id="gs"><h1>NBA 猜球隊 <span class="nb" id="gs-no">第 {now.number} 題</span></h1>'
            '<p class="bk-l">先看一條線索就猜。猜錯，打開下一條。</p>'
            f'<div id="gs-clues">{_clue_list(now, 1)}</div>'
            f'<p id="gs-say" class="gs-l" aria-live="polite">有 {TRIES} 次機會。</p>'
            '<section id="gs-fin" class="gs-f" tabindex="-1" hidden></section>'
            + _picker()
            + f'<p class="meta" id="gs-note">{_note(now)}</p>'
            + _last(before)
            + f"<h2>怎麼玩</h2><p>每天台灣時間半夜 12 點換一題，答案是 30 隊裡的一隊。線索有 {TRIES} 條，從難到簡單，每天的種類不一樣。"
            "作答和連續紀錄只存在你的瀏覽器，換手機或清除瀏覽資料就會重算。</p>"
            "<noscript><p>這個遊戲要開啟 JavaScript 才能玩。</p></noscript></div>"
            + home_tip("zh") + _script([p for p in [before, now, *ahead] if p is not None]))
    return seo.Page(GUESS_PATH, f"NBA 猜球隊遊戲：每天一題，5 條線索猜是哪一隊｜{site.SITE_NAME}",
                    "每日 NBA 猜球隊遊戲：從戰績、比分、主場位置、隊名等 5 條線索猜出是哪一隊。每天半夜換題，免費、不用註冊。",
                    body, lastmod=today, crumbs=crumbs, app="猜球隊")
