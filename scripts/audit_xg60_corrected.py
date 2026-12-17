"""Retrospective chronological B/C comparison, no odds, no production writes."""
import csv,io,zipfile,requests,hashlib,json,math,heapq
from collections import defaultdict
from pathlib import Path
def get(url):
    r=requests.get(url,timeout=180,headers={"User-Agent":"Mozilla/5.0"});r.raise_for_status();return r.content
def norm(t):return {"NJ":"NJD","SJ":"SJS","LA":"LAK","TB":"TBL","MON":"MTL"}.get(t,t)
raw=get("https://moneypuck.com/moneypuck/playerData/careers/gameByGame/all_teams.csv")
hashes={"team":hashlib.sha256(raw).hexdigest()}
games=defaultdict(dict)
for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
    g=int(r["gameId"])
    if str(g)[:4] not in ("2025","2026") or r["situation"]!="all" or r["playoffGame"]!="0":continue
    t=norm(r["team"]);assert t not in games[g]
    games[g][t]=(r["gameDate"],r["home_or_away"])
shots=defaultdict(lambda: [0.,0.,0,set()])
for year in (2025,2026):
    raw=get(f"https://peter-tanner.com/moneypuck/downloads/shots_{year}.zip");hashes[str(year)]=hashlib.sha256(raw).hexdigest()
    z=zipfile.ZipFile(io.BytesIO(raw))
    with z.open(next(n for n in z.namelist() if n.endswith(".csv"))) as f:
        for r in csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")):
            g=int(r["game_id"]);g=g if g>=1000000000 else g+year*1000000
            t=norm(r["teamCode"]);p=int(r["period"])
            if t not in games.get(g,{}) or p not in (1,2,3,4):continue
            x=float(r["xGoal"]);assert math.isfinite(x) and 0<=x<=1
            v=shots[g,t];v[0]+=x;v[1]+=x if p<=3 else 0;v[2]+=int(p<=3 and r["event"]=="GOAL");v[3].add(p)
audit=json.loads(Path("data/audit/xg60-official-results-summary-20261217.json").read_text())
assert hashes==audit["hashes"], "Source snapshot changed; repeat official audit before scoring"
official_scores={r["id"]:r for r in audit["mismatches"]}
history=defaultdict(list);out=[];excluded=defaultdict(int)
def distribution(lh,la,score):
    p=[math.exp(-lh)];q=[math.exp(-la)]
    for i in range(1,41):p.append(p[-1]*lh/i);q.append(q[-1]*la/i)
    m=[(p[i]*q[j],i,j) for i in range(41) for j in range(41)]
    top=heapq.nlargest(64,m);h,a=score
    ll=lh+la-h*math.log(lh)-a*math.log(la)+math.lgamma(h+1)+math.lgamma(a+1)
    probs=[sum(v for v,i,j in m if i>j),sum(v for v,i,j in m if i==j),sum(v for v,i,j in m if i<j)]
    actual=0 if h>a else 1 if h==a else 2
    return {"logloss":ll,"brier":sum((v-(i==actual))**2 for i,v in enumerate(probs)),"draw":probs[1],"top":top,"lh":lh,"la":la}
for g,ts in sorted(games.items(),key=lambda x:(min(v[0] for v in x[1].values()),x[0])):
    if len(ts)!=2 or len({v[0] for v in ts.values()})!=1:excluded["team_metadata"]+=1;continue
    day=next(iter(ts.values()))[0]
    h=next((t for t,v in ts.items() if v[1].upper()=="HOME"),None);a=next((t for t,v in ts.items() if v[1].upper()=="AWAY"),None)
    if not h or not a:excluded["venue"]+=1;continue
    vh=shots.get((g,h));va=shots.get((g,a))
    valid=vh is not None and va is not None and {1,2,3}<=vh[3]|va[3]
    wh=[r for r in history[h] if r[0]<day][-30:];wa=[r for r in history[a] if r[0]<day][-30:]
    if str(g).startswith("2026"):
        if not valid or len(wh)!=30 or len(wa)!=30 or any(r[1] is None for r in wh+wa):excluded["incomplete_window"]+=1
        else:
            score=[vh[2],va[2]]
            if g in official_scores:
                assert score==official_scores[g]["money"]["score"]
                score=official_scores[g]["official"]["score"]
            item={"id":g,"date":day,"home":h,"away":a,"score":score}
            for k,i in (("B",0),("C",1)):
                lh=(sum(r[1][i] for r in wh)+sum(r[2][i] for r in wa))/60*1.00869
                la=(sum(r[1][i] for r in wa)+sum(r[2][i] for r in wh))/60*.88508978
                item[k]=distribution(lh,la,score)
            out.append(item)
    history[h].append((day,vh if valid else None,va if valid else None))
    history[a].append((day,va if valid else None,vh if valid else None))
assert len(out)==audit["n"] and set(official_scores)<= {r["id"] for r in out}
summary={"n":len(out),"excluded":dict(excluded),"actual_draw":sum(r["score"][0]==r["score"][1] for r in out)/len(out),"hashes":hashes}
for k in ("B","C"):
    summary[k]={m:sum(r[k][m] for r in out)/len(out) for m in ("logloss","brier","draw","lh","la")}
    summary[k]["top1"]=sum(tuple(r["score"])==tuple(r[k]["top"][0][1:]) for r in out)/len(out)
summary["paired_logloss_C_minus_B"]=summary["C"]["logloss"]-summary["B"]["logloss"]
Path("xg60-historical-test.json").write_text(json.dumps({"summary":summary,"games":out,"limitations":"Retrospective revised MoneyPuck source; outcomes from regulation shot goals, not independently NHL verified; not a prospective test."},indent=2))
print(json.dumps(summary),flush=True)

# Nonoverlapping chronological pairs within each date; no outcome-based selection.
byday=defaultdict(list)
for r in out:byday[r["date"]].append(r)
coupons=[]
for day,rs in sorted(byday.items()):
    rs=sorted(rs,key=lambda r:r["id"])
    for i in range(0,len(rs)-1,2):
        a,b=rs[i:i+2]
        actual=tuple(a["score"]+b["score"])
        item={"ids":[a["id"],b["id"]],"date":day}
        for k in ("B","C"):
            top=heapq.nlargest(64,((v*w,(h,j,x,y)) for v,h,j in a[k]["top"] for w,x,y in b[k]["top"]))
            item[k]={str(n):any(score==actual for _,score in top[:n]) for n in (16,32,64)}
        coupons.append(item)
def paired(xs,ys):
    b=sum(x and not y for x,y in zip(xs,ys));c=sum(y and not x for x,y in zip(xs,ys));n=b+c
    return {"B_hits":sum(xs),"C_hits":sum(ys),"B_only":b,"C_only":c,"both":sum(x and y for x,y in zip(xs,ys)),"exact_mcnemar_p":min(1,2*sum(math.comb(n,i) for i in range(min(b,c)+1))/2**n) if n else 1}
result={"games":len(out),"coupons":len(coupons),"unpaired_games":len(out)-2*len(coupons),"top1":paired([tuple(r["score"])==tuple(r["B"]["top"][0][1:]) for r in out],[tuple(r["score"])==tuple(r["C"]["top"][0][1:]) for r in out]),"coverage":{str(n):paired([r["B"][str(n)] for r in coupons],[r["C"][str(n)] for r in coupons]) for n in (16,32,64)},"hashes":hashes,"scope":"Retrospective same-day disjoint game pairs; nominal paired p-values assume independent pairs, not adjusted for repeated teams or multiple tests."}
Path("xg60-historical-moniveto.json").write_text(json.dumps({"summary":result,"coupons":coupons},indent=2))
print(json.dumps({"historical_moniveto":result}),flush=True)

# Iterative top-k product: retain 64 partial rows at every stage.
multi={}
for size in (3,4):
    records=[]
    for day,rs in sorted(byday.items()):
        rs=sorted(rs,key=lambda r:r["id"])
        for i in range(0,len(rs)-size+1,size):
            group=rs[i:i+size]
            actual=tuple(v for r in group for v in r["score"])
            item={"ids":[r["id"] for r in group],"date":day}
            for k in ("B","C"):
                top=[(1.,())]
                for r in group:
                    top=heapq.nlargest(64,((v*w,score+(h,a)) for v,score in top for w,h,a in r[k]["top"]))
                item[k]={str(n):any(score==actual for _,score in top[:n]) for n in (16,32,64)}
                item[k]["mass"]={str(n):sum(v for v,_ in top[:n]) for n in (16,32,64)}
            records.append(item)
    multi[str(size)]={"coupons":len(records),"unpaired_games":len(out)-size*len(records),"coverage":{str(n):paired([r["B"][str(n)] for r in records],[r["C"][str(n)] for r in records]) for n in (16,32,64)},"mass":{str(n):{k:sum(r[k]["mass"][str(n)] for r in records)/len(records) for k in ("B","C")} for n in (16,32,64)}}
report={"games":len(out),"multi":multi,"hashes":hashes,"scope":"Same-day disjoint groups within each size; groups overlap across sizes; retrospective, nominal p-values only."}
Path("xg60-historical-multi.json").write_text(json.dumps(report,indent=2))
print(json.dumps({"historical_multi":report}),flush=True)

print(json.dumps({"corrected_official_scores":sorted(official_scores),"n":len(out),"scope":"Official score corrections only; xG history unchanged pending shot audit"}),flush=True)
