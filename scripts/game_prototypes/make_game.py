# Throwaway playable prototypes of three boards for the guess-the-team game, real data. Not part of the site.
# scripts/run.sh scripts.game_prototypes.make_game  -> data_local/game_prototypes/game-{a,b,c}.html, phone-game.html
import datetime as dt,sys,json
sys.stdout.reconfigure(encoding='utf-8')
from pathlib import Path
from webui.public import build, guess as G
from webui.public.guess import TEAMS, Facts, _mix, _km
from webui.public.model import View
from webui.public.playoffs import ratings_now
from webui.public.render import CSS, badge_html, team_name
from webui.public.standings import counts
from webui.public.team_meta import TEAM_META
from webui.public.usmap import CITY_XY, H, US, W, _path
con=build.connect_readonly(); v=build.load_view(build.make_run(con), dt.datetime.now(dt.timezone.utc)); con.close()
LV=[[("line",lambda f,t:"line")],[("history",G.playoff_years),("history",G.season_before),("history",G.titles)],[("look",G.colour),("name",G.name_kind),("place",G.neighbour)],
    [("form",G.last_game),("rival",G.head_to_head)],[("place",G.city),("name",G.first_character)]]
seasons={}
def table(f):
    rank=lambda i,s:{t:f.rank(lambda x:s*f.mean(x,i),t) for t in TEAMS}
    o,d=rank(0,1),rank(1,-1)
    return {t:["".join("1" if a>b else "0" for a,b in f.scores(t)),f.rows[t].w,o[t],d[t]] for t in TEAMS}
def versus(f,t):
    o={}
    for g,(a,b) in zip(f.games[t],f.scores(t)): o.setdefault(G._foe(g,t),[]).append([a,b])
    return o
def puz(f,t,n,label,key):
    return dict(v=versus(f,t),s=key,a=t,l=label,c=list(G.clues(f,t,n,LV))[1:],k=list(G.clues(f,t,n,[[x for x in ks if x[1] is not G.on_the_map] for ks in G.LEVELS])))
f=Facts(v,v.today_tpe if hasattr(v,'today_tpe') else v.today_et,v.current_season); seasons['now']=table(f)
P=[puz(f,'ORL',3,'今天','now')]; T=puz(f,'DEN',4,'明天','now')
for s in ('2025-26','2024-25','2023-24','2022-23','2021-22'):
    g=Facts(v,max(x.game_date_et for x in v.all_final if counts(x,s))+dt.timedelta(days=2),s); seasons[s]=table(g)
    for k,t in enumerate(TEAMS): P.append(puz(g,t,k,s+' 球季',s))
P=P[:1]+sorted(P[1:],key=lambda p:_mix(p['s']+p['a']+'x'))
km={a:{b:round(_km(a,b)) for b in TEAMS} for a in TEAMS}
data=dict(P=P,T=T,S=seasons,N={t:team_name(t) for t in TEAMS},M={t:TEAM_META[t][:2] for t in TEAMS},XY={t:[round(c) for c in CITY_XY[t]] for t in TEAMS},K=km)
pick="".join(f'<h2>{c}</h2><div class="gs-p">'+"".join(f'<button type="button" data-t="{t}">{badge_html(t)}<span>{team_name(t)}</span></button>' for t in TEAMS if TEAM_META[t][0]==c)+'</div>' for c in ("東區","西區"))
badges={t:badge_html(t) for t in TEAMS}
css=CSS+open(Path(__file__).parent/'game.css',encoding='utf-8').read()
js=open(Path(__file__).parent/'game.js',encoding='utf-8').read()
D=json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c"); B=json.dumps(badges).replace("<","\\u003c")
sub={'a':'這條線是一支球隊的球季：贏一場往上，輸一場往下。是哪一隊？','b':'先看一條線索。猜錯，會說差在哪裡，再打開下一條。','c':'先看一條線索。猜錯，會看到答案跟那隊交手的比分。'}
out=Path('data_local/game_prototypes'); out.mkdir(parents=True,exist_ok=True)
for m in 'abc':
    out.joinpath(f'game-{m}.html').write_text(f'''<!doctype html><html lang="zh-Hant-TW"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>遊戲 {m.upper()}</title><style>{css}</style>
<main id="main"><div class="wrap"><div class="gs m-{m}" id="gs"><h1>猜球隊 <span class="nb" id="no"></span></h1><p class="bk-l">{sub[m]}</p>
<div id="board"></div><div id="rows"></div><div id="clue"></div><p id="say" class="gs-l" aria-live="polite"></p><section id="fin" class="gs-f" hidden></section><div id="pick">{pick}</div></div></div></main>
<script>var MODE="{m}",D={D},B={B},MAP={json.dumps([W,H,_path(US)])};{js}</script></html>''',encoding='utf-8')
out.joinpath('phone-game.html').write_text('<!doctype html><meta charset="utf-8"><title>手機版：遊戲 A、B、C</title><style>body{margin:0;padding:16px;background:#2a2d33;display:flex;gap:20px}iframe{width:390px;height:1500px;border:0}</style>'+"".join(f'<iframe src="game-{m}.html"></iframe>' for m in 'abc'),encoding='utf-8')
print(len(P),len(D)//1024,'KB'); print(P[0]['c'],P[0]['k'],T['a'],T['c'][0])
