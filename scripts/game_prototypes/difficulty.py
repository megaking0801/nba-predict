# Difficulty of the guess-the-team game for simulated fans (assumptions, not real players): now, with feedback (B), season line (A).
# scripts/run.sh scripts.game_prototypes.difficulty
import datetime as dt,sys,re,random,statistics as st
sys.stdout.reconfigure(encoding="utf-8")
from webui.public import build, en_guess as E
from webui.public.guess import TEAMS, Facts, _km, _hue
from webui.public.team_meta import TEAM_META
con=build.connect_readonly(); v=build.load_view(build.make_run(con), dt.datetime.now(dt.timezone.utc)); con.close()
f=Facts(v,v.today_et,v.current_season)
W={t:f.rows[t].w for t in TEAMS}; L={t:f.rows[t].l for t in TEAMS}
pct={t:W[t]/(W[t]+L[t]) for t in TEAMS}
off={t:f.rank(lambda x:f.mean(x,0),t) for t in TEAMS}; de={t:f.rank(lambda x:-f.mean(x,1),t) for t in TEAMS}
from webui.public.playoffs import ratings_now
r=ratings_now(f.finals,season=f.season); po={t:f.rank(r.get,t) for t in TEAMS}
diff={t:[0] for t in TEAMS}
for t in TEAMS:
    for a,b in f.scores(t): diff[t].append(diff[t][-1]+(1 if a>b else -1))
# what a decent fan can check: conference/division/colour/name exactly; record within 3 games; ranks within 8; niche numbers not at all
def ok(fn,x,t):
    n=fn.__name__
    if n in('colour',): return _hue(x)==_hue(t)
    if n=='name_kind': return E.name_kind(f,x)==E.name_kind(f,t)
    if n in('division','rivals'): return TEAM_META[x][:2]==TEAM_META[t][:2]
    if n in('on_the_map','city','first_letter'): return x==t
    if n in('record','home_record','away_record'): return abs((W[x]-L[x])-(W[t]-L[t]))<=6
    if n=='points_rank': return abs(off[x]-off[t])<=8
    if n=='allowed_rank': return abs(de[x]-de[t])<=8
    if n=='strength_rank': return abs(po[x]-po[t])<=6
    if n=='streak': return E.streak(f,x) is not None and (E.streak(f,x)[:4]==E.streak(f,t)[:4]) and ('winning' in E.streak(f,x))==('winning' in E.streak(f,t))
    if n=='neighbour': return True
    return True
random.seed(7)
LV=[[("line",lambda f,t:"line")]]+[[("h",E.playoff_years),("h",E.season_before),("h",E.titles)],[("l",E.colour),("n",E.name_kind),("p",E.neighbour)],[("f",E.last_game),("r",E.head_to_head)],[("p",E.city),("n",E.first_letter)]]
from webui.public import guess
def fns(t,n,lv):
    return [next(fn for _,fn in ks if fn(f,t)==c) for c,ks in zip(guess.clues(f,t,n,lv),lv)]
def know(fn,x,t,sharp):
    n=fn.__name__
    if n=="<lambda>": return abs(diff[x][-1]-diff[t][-1])<=(5 if sharp else 11)
    if not sharp and n in("points_rank","allowed_rank","strength_rank","streak","home_record","away_record"): return True
    if not sharp and n=="record": return abs(diff[x][-1]-diff[t][-1])<=11
    return ok(fn,x,t)
def said(g,x,t,sharp):
    a,b=TEAM_META[g][0]==TEAM_META[x][0],TEAM_META[g][0]==TEAM_META[t][0]
    if a!=b or (TEAM_META[g][1]==TEAM_META[x][1])!=(TEAM_META[g][1]==TEAM_META[t][1]): return False
    s=lambda z:(z>0)-(z<0)
    return s(W[x]-W[g])==s(W[t]-W[g]) or abs(W[x]-W[g])<(3 if sharp else 6)
def play(lv,fb,sharp,N=20):
    solved=[0]*5; first=[]
    for t in TEAMS:
        for k in range(N):
            c=set(TEAMS); fs=fns(t,k,lv)
            for i in range(5):
                c={x for x in c if know(fs[i],x,t,sharp)}
                if i==1: first.append(len(c))
                g=random.choice(sorted(c))
                if g==t: solved[i]+=1; break
                c.discard(g)
                if fb: c={x for x in c if said(g,x,t,sharp)}
    n=30*N
    return [round(100*s/n) for s in solved],"win",round(100*sum(solved)/n),"left at guess 2:",round(st.mean(first),1)
for sharp in (True,False):
    print("sharp fan" if sharp else "casual fan")
    print("  now       ",*play(E.LEVELS,False,sharp)); print("  B feedback",*play(E.LEVELS,True,sharp)); print("  A line    ",*play(LV,True,sharp))
