# Throwaway playable concept: build a season from five real team seasons. Not part of the site.
# scripts/run.sh scripts.game_prototypes.make_build  -> data_local/game_prototypes/build-a.html, phone-build.html
import datetime as dt,sys,json,statistics as st
from pathlib import Path
from webui.public import build
from webui.public.guess import TEAMS, Facts
from webui.public.render import CSS, badge_html, team_name
from webui.public.standings import counts
con=build.connect_readonly(); v=build.load_view(build.make_run(con), dt.datetime.now(dt.timezone.utc)); con.close()
rows={}
for s in sorted({g.season for g in v.all_final if g.season<v.current_season}):
    days=[g.game_date_et for g in v.all_final if counts(g,s)]
    if len(days)<1000: continue
    f=Facts(v,max(days)+dt.timedelta(days=2),s)
    lg=st.mean(f.mean(t,0) for t in TEAMS)
    for t in TEAMS:
        c=[a>b for a,b in f.scores(t) if abs(a-b)<=5]; h,a=f.rows[t].home,f.rows[t].away
        rows[(t,s)]=[f.mean(t,0)-lg,lg-f.mean(t,1),h[0]/sum(h),a[0]/sum(a),sum(c)/len(c),h,a,(sum(c),len(c)-sum(c)),f.mean(t,0),f.mean(t,1)]
n=len(rows); z=[]
for i in range(5):
    x=[r[i] for r in rows.values()]; z.append((st.mean(x),st.pstdev(x)))
out={}
for (t,s),r in rows.items():
    zs=[round((r[i]-z[i][0])/z[i][1],2) for i in range(5)]
    rk=[1+sum(o[i]>r[i] for o in rows.values()) for i in range(5)]
    lab=[f"場均得 {r[8]:.1f} 分",f"場均失 {r[9]:.1f} 分",f"主場 {r[5][0]} 勝 {r[5][1]} 敗",f"客場 {r[6][0]} 勝 {r[6][1]} 敗",f"五分差以內 {r[7][0]} 勝 {r[7][1]} 敗"]
    out.setdefault(t,{})[s]=[zs,rk,lab]
import random; random.seed(3)
K=10
from statistics import NormalDist
P=lambda m: NormalDist().cdf(K*m/12)
def best(ts):
    from itertools import permutations
    top=[[max(out[t][s][0][i] for s in out[t]) for i in range(5)] for t in ts]
    return max(sum(top[k][p[k]] for k in range(5))/5 for p in permutations(range(5)))
B=[best(random.sample(TEAMS,5)) for _ in range(400)]; R=[]
for _ in range(2000):
    ts=random.sample(TEAMS,5); R.append(sum(random.choice(list(out[t].values()))[0][i] for i,t in enumerate(ts))/5)
q=lambda x:[round(82*P(sorted(x)[int(len(x)*k)])) for k in (.05,.25,.5,.75,.95)]
print(n,"team seasons; random picks wins 5/25/50/75/95%:",q(R),"best possible per draw:",q(B))
for i,nm in enumerate(("off","def","home","away","close")): print(nm,sorted(((o[1][i],t,s,o[2][i]) for t in out for s,o in out[t].items()))[:3])
d=Path(__file__).parent; out_dir=Path('data_local/game_prototypes'); out_dir.mkdir(parents=True,exist_ok=True); D=json.dumps(dict(R=out,N={t:team_name(t) for t in TEAMS},B={t:badge_html(t) for t in TEAMS}),ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
page=lambda: f'''<!doctype html><html lang="zh-Hant-TW"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>拼一季 樣品</title><style>{CSS}{open(d/'build.css',encoding='utf-8').read()}</style>
<main id="main"><div class="wrap"><div class="gs bd"><h1>拼出最強的一季</h1><p class="bk-l">轉出 5 支球隊。每隊挑一個球季，拿走它的一項本事，再打滿 82 場。</p><ol id="slots" class="sl"></ol><div id="stage"></div></div></div></main><script>var D={D},K={K};{open(d/'build.js',encoding='utf-8').read()}</script></html>'''
(out_dir/'build-a.html').write_text(page(),encoding='utf-8')
(out_dir/'phone-build.html').write_text('<!doctype html><meta charset="utf-8"><title>手機版：拼一季</title><style>body{margin:0;padding:16px;background:#2a2d33;display:flex;gap:20px}iframe{width:390px;height:900px;border:0}</style><iframe src="build-a.html"></iframe>',encoding='utf-8')
print(len(D)//1024,"KB")
