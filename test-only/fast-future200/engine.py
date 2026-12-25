"""Research offline engine. No network, production writes, or real enrollment."""
import datetime as dt, hashlib, heapq, json, math, random, statistics
from collections import defaultdict

MHOME, MAWAY = 1.00869, .88508978
MODELS = ("fast_xg30", "goals30")
STUDY = "NHL-FAST-XG30-FUTURE-200-v1"

def require(ok, message):
    if not ok: raise ValueError(message)

def sha(b): return hashlib.sha256(b).hexdigest()
def canonical(x): return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
def when(s):
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    require(t.utcoffset() is not None, "timezone missing")
    return t.astimezone(dt.timezone.utc)

def index_games(games):
    out={}
    for g in games:
        require(type(g["id"]) is int and g["id"] not in out, "duplicate/invalid game")
        require(len(g["teams"])==2 and len({t["team"] for t in g["teams"]})==2, "team identity")
        for t in g["teams"]:
            require(type(t["goals"]) is int and t["goals"]>=0, "goals")
            require(type(t["xg"]) in (int,float) and math.isfinite(t["xg"]) and t["xg"]>=0, "xg")
        out[g["id"]]=g
    return out

def rates(team, ids, games):
    require(len(ids)==len(set(ids))==30, "full 30 distinct required")
    xg,xa,gf,ga=[],[],[],[]
    for i in ids:
        require(i in games, "missing game")
        tt=games[i]["teams"]; own=[t for t in tt if t["team"]==team]
        require(len(own)==1, "wrong team")
        own=own[0]; opp=next(t for t in tt if t["team"]!=team)
        xg.append(own["xg"]); xa.append(opp["xg"]); gf.append(own["goals"]); ga.append(opp["goals"])
    return {"fast_xg30":[statistics.fmean(xg),statistics.fmean(xa)],
            "goals30":[statistics.fmean(gf),statistics.fmean(ga)]}

def poisson(l):
    require(math.isfinite(l) and 0<l<=20, "lambda outside supported range")
    p=[math.exp(-l)]
    # Adaptive support, with at least 31 outcomes and a conservative geometric tail bound.
    while True:
        k=len(p)-1
        tail=p[-1]*l/(k+1)/(1-l/(k+2)) if k+2>l else float("inf")
        if k>=30 and tail<1e-15: break
        p.append(p[-1]*l/(k+1))
    require(abs(sum(p)-1)<2e-14, "mass")
    return p

def predict(home, away):
    result={}
    for m in MODELS:
        h=(home[m][0]+away[m][1])*MHOME/2
        a=(away[m][0]+home[m][1])*MAWAY/2
        hp,ap=poisson(h),poisson(a)
        all_scores=[(hp[i]*ap[j],i,j) for i in range(len(hp)) for j in range(len(ap))]
        probs=[math.fsum(p for p,i,j in all_scores if i>j),math.fsum(p for p,i,j in all_scores if i==j),math.fsum(p for p,i,j in all_scores if i<j)]
        require(all(p>0 for p in probs) and abs(sum(probs)-1)<3e-14, "1X2 mass")
        top=sorted(all_scores,key=lambda z:(-z[0],z[1],z[2]))[:64]
        require(len(top)==64 and all(t[1]<len(hp)-1 and t[2]<len(ap)-1 for t in top), "top64 truncation")
        result[m]={"lh":h,"la":a,"p":probs,"top64":[list(t) for t in top]}
    return result

def score(pred, hg, ag):
    require(type(hg) is int and type(ag) is int and min(hg,ag)>=0,"score")
    h,a=pred["lh"],pred["la"]; p=pred["p"]; o=0 if hg>ag else 1 if hg==ag else 2
    return {"exact_ll":h+a-hg*math.log(h)-ag*math.log(a)+math.lgamma(hg+1)+math.lgamma(ag+1),
            "ll1x2":-math.log(p[o]),"brier1x2":sum((p[i]-(i==o))**2 for i in range(3)),
            "brierX":(p[1]-(o==1))**2,"px":p[1],"top1":int([hg,ag]==pred["top64"][0][1:])}

def joint_top(games, m, n=64):
    ls=[g["prediction"][m]["top64"][:n] for g in games]
    zero=(0,)*len(ls)
    def prob(idx): return math.prod(ls[i][j][0] for i,j in enumerate(idx))
    heap=[(-prob(zero),zero)]; seen={zero}; out=[]
    while heap and len(out)<n:
        p,idx=heapq.heappop(heap)
        out.append((-p,tuple(tuple(ls[i][j][1:]) for i,j in enumerate(idx))))
        for i,j in enumerate(idx):
            if j+1<len(ls[i]):
                nxt=idx[:i]+(j+1,)+idx[i+1:]
                if nxt not in seen:
                    seen.add(nxt);heapq.heappush(heap,(-prob(nxt),nxt))
    require(len(out)==n and len({s for p,s in out})==n, "joint rows")
    return out

def evaluate(rows):
    require(len({r["id"] for r in rows})==len(rows)>0,"distinct results")
    days=defaultdict(list)
    for r in sorted(rows,key=lambda x:(when(x["start"]),x["id"])):
        days[r["date"]].append(r)
    metrics={m:{k:statistics.fmean(r["scores"][m][k] for r in rows) for k in rows[0]["scores"][m]} for m in MODELS}
    groups={}
    for size in (2,3,4):
        stats={m:{str(n):{"hits":0,"mass_sum":0.0} for n in (16,32,64)} for m in MODELS}
        assignments=[]
        for d,rr in sorted(days.items()):
            for i in range(0,len(rr)-size+1,size):
                gg=rr[i:i+size];actual=tuple((g["hg"],g["ag"]) for g in gg)
                assignments.append([g["id"] for g in gg])
                for m in MODELS:
                    top=joint_top(gg,m)
                    for n in (16,32,64):
                        v=stats[m][str(n)];v["hits"]+=int(actual in {s for p,s in top[:n]});v["mass_sum"]+=math.fsum(p for p,s in top[:n])
        groups[str(size)]={"n":len(assignments),"matches_used":len(assignments)*size,"unassigned":len(rows)-len(assignments)*size,"ids":assignments,"models":stats}
    diff={k:metrics[MODELS[0]][k]-metrics[MODELS[1]][k] for k in metrics[MODELS[0]]}
    day_diffs={d:{"n":len(rr),"exact_ll_diff":statistics.fmean(r["scores"][MODELS[0]]["exact_ll"]-r["scores"][MODELS[1]]["exact_ll"] for r in rr)} for d,rr in sorted(days.items())}
    return {"n":len(rows),"days":len(days),"actualX":statistics.fmean(r["hg"]==r["ag"] for r in rows),"metrics":metrics,"diff":diff,"groups":groups,"day_diffs":day_diffs}

def bootstrap(summary, *, final=False):
    # Predeclared for final only, at least 20 NHL game-date clusters. No claim in sparse test data.
    require(final and summary["n"]==200 and summary["days"]>=20,"not eligible for confirmatory interval")
    blocks=list(summary["day_diffs"].values());rng=random.Random(20261225); vals=[]
    for _ in range(10000):
        s=rng.choices(blocks,k=len(blocks))
        vals.append(sum(z["n"]*z["exact_ll_diff"] for z in s)/sum(z["n"] for z in s))
    vals.sort()
    return [vals[249],vals[9749]]

def validate_simulated_envelope(fixture, history, windows, receipt, prediction_digest):
    """TEST_ONLY mock boundary; real verification adapter intentionally missing.
    history includes all completed prior games for the clubs according to a mock authoritative schedule.
    No untrusted receipt is accepted as evidence for production."""
    require(receipt.get("scope")=="TEST_ONLY","only simulation")
    require(fixture["gameType"]==2 and fixture["state"]=="FUT","fixture eligibility")
    start=when(fixture["start"]); lock=when(receipt["server_utc"]); published=when(receipt["source_published"])
    require(published<=lock<=start-dt.timedelta(minutes=60),"late/future source")
    require(lock-published<=dt.timedelta(hours=72),"stale source")
    require(receipt["prediction_sha256"]==prediction_digest and len(prediction_digest)==64,"digest mismatch")
    require(receipt["readback_sha256"]==prediction_digest,"readback mismatch")
    require(receipt["source_sha256"]==sha(canonical(history)),"source digest mismatch")
    idx=index_games(history)
    require(fixture["id"] not in idx, "target leaked")
    require(fixture["home"]!=fixture["away"],"same team")
    for team in (fixture["home"],fixture["away"]):
        own=[g for g in history if any(t["team"]==team for t in g["teams"])]
        for g in own:
            require(g["state"]=="OFF" and g["gameType"]==2 and when(g["start"])<when(g["completed"])<=published,"history time/status")
            require(g["event_verified"] is True and g["goals_verified"] is True,"unverified historical event")
        last=sorted(own,key=lambda g:(when(g["start"]),g["id"]))[-30:]
        require(len(last)==30 and windows[team]==[g["id"] for g in last],"not exact latest 30")
    predicted=predict(*(rates(t,windows[t],idx) for t in (fixture["home"],fixture["away"])))
    require(sha(canonical(predicted))==prediction_digest,"prediction not reproducible")
    return predicted

class SimLedger:
    """In-memory only; illustrates stop and hash-chain, not a persistent concurrency-safe ledger."""
    def __init__(self):self.rows=[]
    def add(self,fixture,digest):
        require(len(self.rows)<200,"200 STOP")
        require(fixture["id"] not in {r["id"] for r in self.rows},"duplicate fixture")
        key=(when(fixture["start"]),fixture["id"])
        if self.rows:
            prev=self.rows[-1];require(key>(when(prev["start"]),prev["id"]),"out of order")
        payload={"study":STUDY,"scope":"TEST_ONLY","id":fixture["id"],"start":fixture["start"],"prediction_digest":digest,"previous":self.rows[-1]["hash"] if self.rows else "0"*64}
        self.rows.append(dict(payload,hash=sha(canonical(payload))))
        return len(self.rows)
    def verify(self):
        prev="0"*64
        seen=set()
        for r in self.rows:
            require(r["previous"]==prev and r["id"] not in seen,"chain")
            require(r["hash"]==sha(canonical({k:v for k,v in r.items() if k!="hash"})),"row changed")
            seen.add(r["id"]);prev=r["hash"]
        require(len(seen)<=200,"over cap")
        return len(seen)
