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
            score=[vh[2],va[2]];item={"id":g,"date":day,"home":h,"away":a,"score":score}
            for k,i in (("B",0),("C",1)):
                lh=(sum(r[1][i] for r in wh)+sum(r[2][i] for r in wa))/60*1.00869
                la=(sum(r[1][i] for r in wa)+sum(r[2][i] for r in wh))/60*.88508978
                item[k]=distribution(lh,la,score)
            out.append(item)
    history[h].append((day,vh if valid else None,va if valid else None))
    history[a].append((day,va if valid else None,vh if valid else None))
assert out
summary={"n":len(out),"excluded":dict(excluded),"actual_draw":sum(r["score"][0]==r["score"][1] for r in out)/len(out),"hashes":hashes}
for k in ("B","C"):
    summary[k]={m:sum(r[k][m] for r in out)/len(out) for m in ("logloss","brier","draw","lh","la")}
    summary[k]["top1"]=sum(tuple(r["score"])==tuple(r[k]["top"][0][1:]) for r in out)/len(out)
summary["paired_logloss_C_minus_B"]=summary["C"]["logloss"]-summary["B"]["logloss"]
Path("xg60-historical-test.json").write_text(json.dumps({"summary":summary,"games":out,"limitations":"Retrospective revised MoneyPuck source; outcomes from regulation shot goals, not independently NHL verified; not a prospective test."},indent=2))
print(json.dumps(summary),flush=True)

# Official NHL schedule provides final score and last period type; OT/SO winner has one extra goal.
import time
official={}
for day in sorted({r["date"] for r in out}):
    date=f"{day[:4]}-{day[4:6]}-{day[6:]}"
    if any(x.get("date")==day for x in official.values()):continue
    url=f"https://api-web.nhle.com/v1/schedule/{date}"
    for attempt in range(5):
        response=requests.get(url,timeout=60)
        if response.status_code!=429:break
        time.sleep(60)
    response.raise_for_status()
    payload=response.json()
    for d in payload["gameWeek"]:
        for g in d["games"]:
            if g.get("gameState")!="OFF" or g.get("gameType")!=2:continue
            h=g["homeTeam"];a=g["awayTeam"];hs=h["score"];as_=a["score"]
            p=g.get("gameOutcome",{}).get("lastPeriodType")
            if p not in ("REG","OT","SO"):continue
            if p in ("OT","SO"):
                if abs(hs-as_)!=1:continue
                if hs>as_:hs-=1
                else:as_-=1
            official[g["id"]]={"date":d["date"].replace("-",""),"home":h["abbrev"],"away":a["abbrev"],"score":[hs,as_],"period":p}
    time.sleep(3)
records=[]
for r in out:
    o=official.get(r["id"])
    ok=o is not None and (r["date"],r["home"],r["away"],r["score"])==(o["date"],o["home"],o["away"],o["score"])
    records.append({"id":r["id"],"match":ok,"money":{k:r[k] for k in ("date","home","away","score")},"official":o})
report={"n":len(records),"matched":sum(r["match"] for r in records),"missing":sum(r["official"] is None for r in records),"mismatches":[r for r in records if not r["match"]],"hashes":hashes,"scope":"Official NHL schedule final score adjusted for OT/SO; no independent period-event audit."}
Path("xg60-official-results.json").write_text(json.dumps({"summary":report,"records":records},indent=2))
print(json.dumps({"official_results":report}),flush=True)
