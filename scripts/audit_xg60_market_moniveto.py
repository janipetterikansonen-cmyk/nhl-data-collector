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

import sys,subprocess
from datetime import datetime
sys.path.insert(0,str(Path("main-snapshot").resolve()))
from nhl_maaliero22b import expected_goals,matrices
root=Path("main-snapshot/data/maaliero22b")
out=[];excluded={}
factors=(0.8,1.,1.1,1.2,1.3,1.4,1.5)
def calibrate(m,f):
    z=sum(v*(f if i==j else 1.) for (i,j),v in m.items())
    return {(i,j):v*(f if i==j else 1.)/z for (i,j),v in m.items()}

def score_model(m,score):
    h,a=score;actual=0 if h>a else 1 if h==a else 2
    probs=[sum(v for (i,j),v in m.items() if (0 if i>j else 1 if i==j else 2)==k) for k in range(3)]
    return {"logloss":-math.log(m[h,a]),"brier":sum((v-(k==actual))**2 for k,v in enumerate(probs)),"draw":probs[1],"top":heapq.nlargest(64,((v,i,j) for (i,j),v in m.items()))}
for p in sorted((root/"results").glob("*.json")):
    try:
        l=json.loads((root/"locks"/p.name).read_text());r=json.loads(p.read_text())["record"];q=l["record"];g=int(q["nhl_game_id"])
        assert g==int(r["nhl_game_id"]) and r["lock_sha256"]==l["sha256"]
        assert datetime.fromisoformat(q["promotion_utc"])<datetime.fromisoformat(q["official_start_utc"])
        assert not q["staging_only"] and r["official_payload"]["gameState"]=="OFF"
        h,a=q["home"],q["away"];score=[r["home_60"],r["away_60"]]
        odds=[q["odds"][k] for k in ("153:153","153:154","153:155")]
        def history(t,ids,k):
            assert 20<=len(ids)<=30 and len(set(ids))==len(ids)
            rows=[]
            for gid in map(int,ids):
                assert gid<g and t in games[gid] and games[gid][t][0]<q["history_cutoff_exclusive"].replace("-","")
                other=next(x for x in games[gid] if x!=t)
                v,w=shots[gid,t],shots[gid,other]
                assert {1,2,3}<=v[3]|w[3] and v[3] and w[3]
                rows.append((v[k],w[k]))
            return rows
        item={"id":g,"date":r["official_payload"]["gameDate"],"score":score}
        base,_=matrices(q["lambda_home"],q["lambda_away"],odds,n=40)
        assert max(abs(v-q["base"][i][j]) for (i,j),v in base.items())<1e-10
        item["A"]=score_model(base,score)
        item["cal"]={"A":{str(f):score_model(calibrate(base,f),score) for f in factors}}
        for k,i in (("B",0),("C",1)):
            lh,la=expected_goals(history(h,q["home_history"],i),history(a,q["away_history"],i))
            m,_=matrices(lh,la,odds,n=40);item[k]=score_model(m,score)
            item["cal"][k]={str(f):score_model(calibrate(m,f),score) for f in factors}
        out.append(item)
    except (AssertionError,KeyError,ValueError,StopIteration,FileNotFoundError) as e:
        excluded[p.stem]=str(e) or type(e).__name__
assert out
summary={"n":len(out),"excluded":excluded,"hashes":hashes,"main_commit":subprocess.check_output(["git","-C","main-snapshot","rev-parse","HEAD"],text=True).strip(),"actual_draw":sum(r["score"][0]==r["score"][1] for r in out)/len(out)}
for k in ("A","B","C"):
    summary[k]={m:sum(r[k][m] for r in out)/len(out) for m in ("logloss","brier","draw")}
    summary[k]["top1"]=sum(tuple(r["score"])==tuple(r[k]["top"][0][1:]) for r in out)
summary["factors"]={str(f):{k:{**{m:sum(r["cal"][k][str(f)][m] for r in out)/len(out) for m in ("logloss","brier","draw")},"top1":sum(tuple(r["score"])==tuple(r["cal"][k][str(f)]["top"][0][1:]) for r in out)} for k in ("A","B","C")} for f in factors}
summary["scope"]="Retrospective B/C using revised shots and locked history IDs and odds; archived results not independently reapproved; A matrix parity checked; no production writes."
assert len(out)==64 and not excluded
byday=defaultdict(list)
for r in out:byday[r["date"]].append(r)
summary["moniveto"]={}
for size in (2,3,4):
    groups=[v[i:i+size] for _,v in sorted(byday.items()) for i in range(0,len(v)-size+1,size)]
    result={"coupons":len(groups),"unpaired":len(out)-size*len(groups),"models":{}}
    for k in ("A","B","C"):
        result["models"][k]={}
        for f in factors:
            counts={str(n):{"hits":0,"mass":0.} for n in (16,32,64)}
            for group in groups:
                top=[(1.,())]
                for r in group:
                    top=heapq.nlargest(64,((p*v,seq+((i,j),)) for p,seq in top for v,i,j in r["cal"][k][str(f)]["top"]))
                actual=tuple(tuple(r["score"]) for r in group)
                for n in (16,32,64):
                    counts[str(n)]["hits"]+=int(any(seq==actual for _,seq in top[:n]))
                    counts[str(n)]["mass"]+=sum(p for p,_ in top[:n])
            for v in counts.values():v["mass"]/=max(1,len(groups))
            result["models"][k][str(f)]=counts
    summary["moniveto"][str(size)]=result
Path("xg60-market-moniveto.json").write_text(json.dumps({"summary":summary,"games":out},indent=2))
print(json.dumps({"market_moniveto":summary}),flush=True)
