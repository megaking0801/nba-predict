(function(){var $=function(i){return document.getElementById(i)},N=5,X,g,run=0,pi=0,TS=Object.keys(D.N);
function S(){return D.S[X.s]}
function lvl(w){var y=0,o=[0];for(var i=0;i<w.length;i++){y+=w[i]==="1"?1:-1;o.push(y)}return o}
function chart(list,opt){var nw=innerWidth<600,W=nw?360:640,H=opt.h||(nw?240:230),ls=list.map(function(l){return lvl(l.w)}),n=Math.max.apply(0,ls.map(function(l){return l.length-1})),
m=Math.max.apply(0,[6].concat(ls.map(function(l){return Math.max.apply(0,l.map(Math.abs))}))),R=list.length>1?(nw?78:92):18;
function x(i){return 18+(W-18-R)*i/n}function y(k){return H/2-k*(H/2-20)/m}
var s='<svg class="ln" viewBox="0 0 '+W+" "+H+'" role="img" aria-label="球季走勢"><line class="z" x1="0" x2="'+W+'" y1="'+H/2+'" y2="'+H/2+'"/><text x="12" y="'+(H-12)+'">輸多</text><text x="12" y="22">贏多</text>';
var used=[];list.forEach(function(l,k){var p=ls[k].map(function(v,i){return (i?"L":"M")+x(i).toFixed(1)+" "+y(v).toFixed(1)}).join("");
s+='<path class="'+(l.q?"q":"g"+(l.last?" last":""))+'" d="'+p+'"/>';if(l.name){var ty=y(ls[k][ls[k].length-1])+5;while(used.some(function(u){return Math.abs(u-ty)<18}))ty+=9;used.push(ty);s+='<text class="'+(l.q?"q-t":"")+'" x="'+(x(ls[k].length-1)+7).toFixed(0)+'" y="'+ty.toFixed(0)+'">'+l.name+"</text>"}});
return s+"</svg>"}
function why(t){var s=S(),a=X.a,m=D.M[t],q=D.M[a],p=m[1]===q[1]?"同一個分組（"+m[1]+"）":m[0]===q[0]?"同在"+m[0]+"，不同分組":"不在"+m[0],w=s[a][1]-s[t][1];
return p+"。答案的勝場"+(w?(Math.abs(w)<=2?"多一點點|少一點點":"更多|更少").split("|")[w>0?0:1]:"一樣多")}
function met(t){var l=X.v[t];if(!l)return"答案這季還沒跟"+D.N[t]+"打過";var w=l.filter(function(x){return x[0]>x[1]}).length;return"答案對"+D.N[t]+" "+w+" 勝 "+(l.length-w)+" 敗："+l.map(function(x){return x[0]+"-"+x[1]}).join("、")}
function draw(){var end=g[g.length-1]===X.a||g.length>=N,win=g[g.length-1]===X.a,s=S(),h="";
$("no").textContent=X.l;
if(MODE==="a"){var L=g.filter(function(t){return t!==X.a}).map(function(t,i,z){return{w:s[t][0],name:D.N[t],last:i===z.length-1}});L.push({w:s[X.a][0],q:1,name:end?D.N[X.a]:L.length?"答案":""});$("board").innerHTML=chart(L,{})}
h='<ol class="rw">';g.forEach(function(t){h+='<li><span class="tm">'+B[t]+D.N[t]+'</span><p>'+(t===X.a?"答對":(MODE==="c"?met(t)+"。":"")+(MODE==="c"?(D.M[t][0]===D.M[X.a][0]?"同在"+D.M[t][0]:"不在"+D.M[t][0]):why(t)))+"</p></li>"});
$("rows").innerHTML=g.length?h+"</ol>":"";
var cl=MODE==="a"?X.c:X.k,k=MODE==="a"?g.length:g.length+1;if(end)k=cl.length;h="";for(var i=0;i<Math.min(k,cl.length);i++)h+='<li class="'+(!end&&i===Math.min(k,cl.length)-1?"new":"")+'"><span class="n">'+(i+(MODE==="a"?2:1))+"</span><div>"+cl[i]+"</div></li>";
$("clue").innerHTML=h?'<ol class="gs-c">'+h+"</ol>":"";
$("say").textContent=end?"":"還可以猜 "+(N-g.length)+" 次。";
$("pick").hidden=end;document.querySelectorAll("#pick button").forEach(function(b){b.disabled=g.indexOf(b.dataset.t)>=0});
var f=$("fin");f.hidden=!end;if(!end)return;
h="<h2>"+(win?"猜對了，第 "+g.length+" 次。":"")+"答案是"+D.N[X.a]+"。</h2>";
if(!pi){var ds=[1,4,9,7,3];if(win)ds[g.length-1]++;var mx=Math.max.apply(0,ds);h+='<p>連續答對 3 天（示意）</p><div class="ds">'+ds.map(function(d,i){return'<div'+(win&&i===g.length-1?' class="me"':"")+"><span>"+(i+1)+'</span><b style="width:'+d/mx*100+'%">'+d+"</b></div>"}).join("")+"</div>";
var sv=X;X=D.T;h+=MODE==="a"?"<h3>明天的線，先想一天</h3>"+chart([{w:S()[X.a][0],q:1}],{h:170}):"<h3>明天的第一條線索</h3><p>"+X.k[0]+"</p>";X=sv}
else h+="<p>練習連對 "+(win?++run:(run=0))+" 題。</p>";
h+='<button type="button" id="again">'+(pi?"下一題":"玩過去的球季")+"</button>";f.innerHTML=h;$("again").onclick=function(){pi++;open(D.P[pi%D.P.length]);scrollTo(0,0)}}
function open(p){X=p;g=[];draw()}
document.querySelectorAll("#pick button").forEach(function(b){b.onclick=function(){if(g.length>=N||g.indexOf(X.a)>=0)return;g.push(b.dataset.t);draw();var e=$("fin").hidden?$("board").innerHTML?$("board"):$("gs"):$("gs");scrollTo({top:e.getBoundingClientRect().top+scrollY-12})}});
open(D.P[0])})();
