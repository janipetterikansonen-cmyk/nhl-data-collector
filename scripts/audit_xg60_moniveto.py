import csv,io,zipfile,requests,hashlib,json,math,heapq
from pathlib import Path
from collections import defaultdict
d=json.loads(Path("data/audit/xg60-frozen-window-20261217.json").read_text())
teams=d["teams"]; ids={g for t in teams for g in t["ids"]}
def get(url):
    r=requests.get(url,timeout=180,headers={"User-Agent":"Mozilla/5.0"});r.raise_for_status();return r.content
def norm(t):return {"NJ":"NJD","SJ":"SJS","LA":"LAK","TB":"TBL","MON":"MTL"}.get(t,t)
raw=get("https://moneypuck.com/moneypuck/playerData/careers/gameByGame/all_teams.csv")
a={}
for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
    g=int(r["gameId"])
    if g in ids and r["situation"]=="all" and r["playoffGame"]=="0":
        k=(g,norm(r["team"]));assert k not in a;a[k]=(float(r["xGoalsFor"]),float(r["xGoalsAgainst"]))
b=defaultdict(lambda:[0.,0.]); hashes={"team":hashlib.sha256(raw).hexdigest()}
for year in sorted({int(str(g)[:4]) for g in ids}):
    raw=get(f"https://peter-tanner.com/moneypuck/downloads/shots_{year}.zip");hashes[str(year)]=hashlib.sha256(raw).hexdigest()
    z=zipfile.ZipFile(io.BytesIO(raw))
    with z.open(next(n for n in z.namelist() if n.endswith(".csv"))) as f:
        for r in csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")):
            g=int(r["game_id"]);g=g if g>=1000000000 else g+year*1000000
            p=int(r["period"])
            if g not in ids or p not in (1,2,3,4):continue
            x=float(r["xGoal"]);assert math.isfinite(x) and 0<=x<=1
            v=b[g,norm(r["teamCode"])];v[0]+=x;v[1]+=x if p<=3 else 0
by=defaultdict(dict)
for (g,t),v in b.items():by[g][t]=v
out=[]
for t in teams:
    name=t["team"]; w=t["ids"]; assert len(w)==30
    vals={"B":[],"C":[],"A":[]}
    for g in w:
        assert len(by[g])==2 and name in by[g]
        h=by[g][name];o=next(v for k,v in by[g].items() if k!=name)
        vals["B"].append((h[0],o[0]));vals["C"].append((h[1],o[1]))
        if (g,name) in a:vals["A"].append(a[g,name])
    row={"team":name,"A_missing":30-len(vals["A"])}
    for k,v in vals.items():row[k]=[sum(x[i] for x in v)/30 for i in (0,1)] if len(v)==30 else None
    row["C_archive_delta"]=[row["C"][0]-t["xGF60"],row["C"][1]-t["xGA60"]]
    out.append(row)
def probs(lh,la):
    p=[math.exp(-lh)];q=[math.exp(-la)]
    for i in range(1,41):p.append(p[-1]*lh/i);q.append(q[-1]*la/i)
    m=[(p[i]*q[j],i,j) for i in range(41) for j in range(41)]
    return {"draw":sum(v for v,i,j in m if i==j),"home":sum(v for v,i,j in m if i>j),"away":sum(v for v,i,j in m if i<j),"over55":sum(v for v,i,j in m if i+j>=6),"margin":[sum(v for v,i,j in m if min(abs(i-j),4)==k) for k in range(5)],"top":max(m)[1:],"top16":sum(v for v,i,j in heapq.nlargest(16,m)),"ranked":heapq.nlargest(64,m)}
pairs=[]
for h in out:
    for a in out:
        if h is a:continue
        row={"home":h["team"],"away":a["team"]}
        for k in ("A","B","C"):
            if h[k] is None or a[k] is None:continue
            lh=(h[k][0]+a[k][1])/2*1.00869;la=(a[k][0]+h[k][1])/2*.88508978
            row[k]={"lh":lh,"la":la,**probs(lh,la)}
        pairs.append(row)
summary={}
for k in ("A","B","C"):
    subset=[p for p in pairs if "A" in p] if k=="A" else pairs
    summary[k]={"n":len(subset),**{m:sum(p[k][m] for p in subset)/len(subset) for m in ("lh","la","draw","home","away","over55","top16")} } if subset else {"n":0}
common=[p for p in pairs if "A" in p]
summary["common"]={k:{m:sum(p[k][m] for p in common)/len(common) for m in ("lh","la","draw","over55")} for k in ("A","B","C")} if common else {}
summary["BC_top_changed"]=sum(p["B"]["top"]!=p["C"]["top"] for p in pairs)
summary["BC_margin"]={k:[sum(p[k]["margin"][i] for p in pairs)/len(pairs) for i in range(5)] for k in ("B","C")}
summary["max_C_archive_delta"]=max(abs(v) for t in out for v in t["C_archive_delta"])
summary["hashes"]=hashes
Path("xg60-model-comparison.json").write_text(json.dumps({"summary":summary,"teams":out,"pairs":pairs,"scope":"Raw independent Poisson sensitivity, not market adjusted or outcome validation"},indent=2))
print(json.dumps(summary),flush=True)

# Deterministic disjoint two-game synthetic coupons, same fixture order for B/C.
# Top 64 marginal outcomes suffice for top 64 joint outcomes.
ordered=sorted(pairs,key=lambda p:(p["home"],p["away"]))
coupons=[]
for i,p in enumerate(ordered):
    q=next(ordered[(i+j)%len(ordered)] for j in range(1,len(ordered)) if len({p["home"],p["away"],ordered[(i+j)%len(ordered)]["home"],ordered[(i+j)%len(ordered)]["away"]})==4)
    r={}
    for k in ("B","C"):
        r[k]=heapq.nlargest(64,((v*w,(a,b,c,d)) for v,a,b in p[k]["ranked"] for w,c,d in q[k]["ranked"]))
    item={}
    for n in (16,32,64):
        x=dict((score,v) for v,score in r["B"][:n]);y=dict((score,v) for v,score in r["C"][:n])
        item[str(n)]={"B_mass":sum(x.values()),"C_mass":sum(y.values()),"overlap":len(x.keys()&y.keys())}
    coupons.append(item)
summary2={str(n):{k:sum(c[str(n)][k] for c in coupons)/len(coupons) for k in ("B_mass","C_mass","overlap")} for n in (16,32,64)}
report={"n":len(coupons),"summary":summary2,"scope":"Synthetic two-game coupons, deterministic cyclic pairing, model-implied mass not realized accuracy; overlapping coupons not independent.","hashes":hashes}
Path("xg60-moniveto-comparison.json").write_text(json.dumps(report,indent=2))
print(json.dumps({"moniveto":report}),flush=True)
