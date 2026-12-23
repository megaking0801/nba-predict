(function(){var $=function(i){return document.getElementById(i)},SL=["進攻","防守","主場","客場","關鍵戰"],T=Object.keys(D.N),draw,slots,turn,swap,season,mine=0,plays=0;
function rnd(n){return Math.floor(Math.random()*n)}
function deal(){var p=T.slice(),o=[];while(o.length<6)o.push(p.splice(rnd(p.length),1)[0]);return o}
function start(){draw=deal();slots=[null,null,null,null,null];turn=0;swap=1;season=null;render()}
function grade(r){return r<=10?"頂級":r<=50?"很強":r<=120?"不錯":r<=210?"普通":"很弱"}
function render(){$("slots").innerHTML=SL.map(function(s,i){var g=slots[i];
if(g){var d=D.R[g[0]][g[1]];return'<li><button class="got" disabled>'+D.B[g[0]]+"<span>"+s+"</span><small>"+grade(d[1][i])+"</small></button></li>"}
return'<li><button data-i="'+i+'"'+(season?' class="on"':" disabled")+">"+s+"<small>"+(season?"放這裡":"空")+"</small></button></li>"}).join("");
document.querySelectorAll("#slots .on").forEach(function(b){b.onclick=function(){var i=+b.dataset.i;slots[i]=[draw[turn],season];turn++;season=null;if(turn<5){render();told(i)}else play()}});
if(turn>=5)return;var t=draw[turn];
$("stage").innerHTML='<div class="sp">'+D.B[t]+"<div><p>第 "+(turn+1)+" 隊，共 5 隊</p><b>"+D.N[t]+"</b></div>"+(swap?'<button id="sw">換一隊（剩 1 次）</button>':"")+'</div><div class="yr">'+Object.keys(D.R[t]).map(function(y){return'<button data-y="'+y+'" aria-pressed="'+(y===season)+'">'+y+"</button>"}).join("")+'</div><p class="hint" id="hint">'+(season?"選好 "+season+"，現在點上面，要拿它的哪一項？":"哪一季的"+D.N[t]+"最強？先挑球季。")+"</p>";
if($("sw"))$("sw").onclick=function(){draw[turn]=draw[5];swap=0;season=null;render()};
document.querySelectorAll(".yr button").forEach(function(b){b.onclick=function(){season=b.dataset.y;render()}})}
function told(i){var g=slots[i],d=D.R[g[0]][g[1]];var p=document.createElement("p");p.className="hint";p.innerHTML="剛才："+g[1]+" "+D.N[g[0]]+"，"+d[2][i]+"，"+Object.keys(D.R).length*10+" 季中第 "+d[1][i]+"。";$("stage").appendChild(p)}
function cdf(x){var t=1/(1+.2316419*Math.abs(x)),d=.3989423*Math.exp(-x*x/2),p=d*t*(.3193815+t*(-.3565638+t*(1.781478+t*(-1.821256+t*1.330274))));return x>0?1-p:p}
function prob(m){return cdf(K*m/12)}
function best(){var ts=slots.map(function(g){return g[0]}),b=[-9];(function go(k,used,sum,pick){if(k===5){if(sum>b[0])b=[sum,pick.slice()];return}
for(var i=0;i<5;i++)if(!(used>>i&1)){var top=null;for(var y in D.R[ts[k]]){var z=D.R[ts[k]][y][0][i];if(!top||z>top[0])top=[z,y]}pick[i]=[ts[k],top[1]];go(k+1,used|1<<i,sum+top[0],pick);pick[i]=null}})(0,0,0,[]);return b}
function play(){plays++;var m=0;slots.forEach(function(g,i){m+=D.R[g[0]][g[1]][0][i]/5});var p=prob(m),w=0,y=0,L=[0];for(var i=0;i<82;i++){var r=Math.random()<p;w+=r;y+=r?1:-1;L.push(y)}
render();var b=best(),bw=Math.round(82*prob(b[0]/5));
$("stage").innerHTML='<div class="res"><p class="big"><span id="w">0</span> 勝 <span id="l">0</span> 敗</p><svg class="ln" viewBox="0 0 640 220"><line class="z" x1="0" x2="640" y1="190" y2="190"/><path class="q" id="ln"/></svg><div id="aft" hidden></div></div>';
var k=0,hi=Math.max.apply(0,L.concat(12)),lo=Math.min.apply(0,L.concat(-6)),Y=function(v){return 16+(hi-v)*188/(hi-lo)};["y1","y2"].forEach(function(a){document.querySelector(".ln .z").setAttribute(a,Y(0))});function show(k){var u=0,s="";for(var i=0;i<=k;i++){s+=(i?"L":"M")+(14+612*i/82).toFixed(1)+" "+Y(L[i]).toFixed(1);if(i&&L[i]>L[i-1])u++}$("ln").setAttribute("d",s);$("w").textContent=u;$("l").textContent=k-u}
function end(){show(82);var up=w>mine&&plays>1;mine=Math.max(mine,w);$("aft").hidden=false;$("aft").innerHTML="<p>"+(w>=73?"追平或超過 73 勝的史上最佳紀錄。":w>=60?"爭冠等級。":w>=42?"進得了季後賽。":"這季就算了。")+(up?"你的新高。":"你的最高：" +mine+" 勝。")+'</p><button id="ag">再拼一次</button><h2>你拿了什麼</h2><table>'+slots.map(function(g,i){var d=D.R[g[0]][g[1]];return"<tr><th>"+SL[i]+"</th><td>"+g[1]+" "+D.N[g[0]]+"</td><td>"+d[2][i]+"</td><td>第 "+d[1][i]+"</td></tr>"}).join("")+"</table><h2>這 5 隊最好能拼出約 "+bw+" 勝</h2><table>"+b[1].map(function(g,i){var d=D.R[g[0]][g[1]];return"<tr><th>"+SL[i]+"</th><td>"+g[1]+" "+D.N[g[0]]+"</td><td>"+d[2][i]+"</td><td>第 "+d[1][i]+"</td></tr>"}).join("")+"</table>";$("ag").onclick=function(){start();scrollTo(0,0)}}
if(matchMedia("(prefers-reduced-motion:reduce)").matches)return end();(function tick(){k++;show(k);k<82?setTimeout(tick,k>70?70:32):end()})()}
start()})();
