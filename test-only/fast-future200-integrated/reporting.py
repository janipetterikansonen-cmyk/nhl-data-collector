"""Frozen group and milestone reports. TEST_ONLY, no live adapter."""
import datetime as dt, math, statistics
from collections import defaultdict
from engine import MODELS, require, canonical, sha, when, score, joint_top, bootstrap, STUDY
from ledger import identity, regulation_totals

BINS = (0,.10,.15,.20,.25,.30,1)
CAP = 200

def checked_locks(locks):
    require(len(locks)<=CAP,"200 cap")
    out={}
    for l in locks:
        require(l["scope"]=="TEST_ONLY", "scope")
        f=l["fixture"]; i=identity(f)[0]
        require(i not in out,"duplicate lock")
        require(dt.date.fromisoformat(f["date"]).isoformat()==f["date"],"date")
        require(when(l["confirmed_at"])<=when(f["earliest_start"])-dt.timedelta(minutes=60),"late confirmation")
        require(when(f["earliest_start"])<=when(f["start"]),"earliest")
        p=l["prediction"]
        require(set(p)==set(MODELS) and l["prediction_sha256"]==sha(canonical(p)),"prediction digest")
        # Check numerical structure; the integrated envelope independently reproduces predictions.
        for m in MODELS:
            h,a=p[m]["lh"],p[m]["la"]
            require(0<h<=20 and 0<a<=20 and all(0<x<1 for x in p[m]["p"]) and abs(sum(p[m]["p"])-1)<3e-14,"prediction domain")
            require(len(p[m]["top64"])==64,"top64 count")
        out[i]=l
    return out

def freeze_day(locks, date, cutoff, first_official_start):
    """Call before earliest scheduled game on the NHL date, not after results.
    Locks confirmed after cutoff are never retroactively added to groups."""
    ix=checked_locks(locks); c=when(cutoff)
    require(c<=when(first_official_start)-dt.timedelta(minutes=60),"daily plan too late")
    day=[l for l in ix.values() if l["fixture"]["date"]==date]
    require(all(when(l["fixture"]["start"])>=when(first_official_start) for l in day),"wrong first official start")
    eligible=sorted([l for l in day if when(l["confirmed_at"])<=c],key=lambda l:(when(l["fixture"]["start"]),l["fixture"]["id"]))
    ids=[l["fixture"]["id"] for l in eligible]
    proof={str(l["fixture"]["id"]):sha(canonical(l)) for l in eligible}
    g={}
    for n in (2,3,4):
        groups=[ids[j:j+n] for j in range(0,len(ids)-n+1,n)]
        g[str(n)]={"groups":groups,"unused":ids[len(groups)*n:]}
    p={"scope":"TEST_ONLY","study":STUDY,"date":date,"cutoff":cutoff,"first_official_start":first_official_start,"ids":ids,"lock_sha256":proof,"groups":g}
    return dict(p,plan_sha256=sha(canonical(p)))

def report(locks, plans, outcomes, *, deadline=False):
    """Outcomes are explicitly recorded in chronological acceptance order.
    Results not present, HOLD or correction are never replaced or regrouped."""
    ix=checked_locks(locks); by_day={}
    for p in plans:
        d=p["date"];require(d not in by_day,"duplicate daily plan")
        require(p==freeze_day(locks,d,p["cutoff"],p["first_official_start"]),"daily plan changed or incomplete")
        by_day[d]=p
    seen={}; rows=[]; previous=None
    for o in outcomes:
        i=o["id"];require(i in ix and i not in seen and o["scope"]=="TEST_ONLY","unknown/duplicate outcome")
        f=ix[i]["fixture"]; t=when(o["accepted_at"])
        require(previous is None or t>=previous,"outcome acceptance order");previous=t
        require(o["lock_sha256"]==sha(canonical(ix[i])),"outcome lock hash")
        require(o["state"] in ("SCORED","HOLD"),"outcome state")
        seen[i]=o
        if o["state"]=="HOLD":
            require(bool(o["reason"]),"HOLD reason");continue
        r=o["result"]
        require(identity(r)==identity(f) and r["state"]=="OFF" and t>when(r["start"]),"result identity/time")
        require(when(r["earliest_start"])<=when(r["start"]) and when(ix[i]["confirmed_at"])<=min(when(r["earliest_start"]),when(f["earliest_start"]))-dt.timedelta(minutes=60),"earlier start invalidates lock")
        require(o["result_sha256"]==sha(canonical(r)),"result hash")
        hg,ag=regulation_totals(r); pred=ix[i]["prediction"]
        rows.append({"id":i,"date":f["date"],"hg":hg,"ag":ag,"prediction":pred,"scores":{m:score(pred[m],hg,ag) for m in MODELS}})
    n=len(rows); reserved=len(ix)
    selected=rows[:100] if n>=100 else rows
    def metrics(subset):
        k=len(subset); days=defaultdict(list)
        for r in subset:days[r["date"]].append(r)
        mm={m:{v:statistics.fmean(r["scores"][m][v] for r in subset) for v in subset[0]["scores"][m]} for m in MODELS} if k else {}
        diff={v:mm[MODELS[0]][v]-mm[MODELS[1]][v] for v in mm[MODELS[0]]} if k else {}
        cal={}
        for m in MODELS:
            a=[]
            for j,(lo,hi) in enumerate(zip(BINS,BINS[1:])):
                b=[r for r in subset if lo<=r["scores"][m]["px"] and (r["scores"][m]["px"]<hi or j==len(BINS)-2 and r["scores"][m]["px"]==hi)]
                a.append({"lo":lo,"hi":hi,"n":len(b),"mean_px":statistics.fmean(r["scores"][m]["px"] for r in b) if b else None,"observed_x":statistics.fmean(r["hg"]==r["ag"] for r in b) if b else None})
            require(sum(z["n"] for z in a)==k,"calibration bins");cal[m]=a
        day_diffs={d:{"n":len(rr),"exact_ll_diff":statistics.fmean(r["scores"][MODELS[0]]["exact_ll"]-r["scores"][MODELS[1]]["exact_ll"] for r in rr)} for d,rr in sorted(days.items())}
        return {"n":k,"days":len(days),"actualX":statistics.fmean(r["hg"]==r["ag"] for r in subset) if k else None,"metrics":mm,"diff":diff,"calibration":cal,"day_diffs":day_diffs}
    def group_report(subset, asof=None):
        rr={r["id"]:r for r in subset}
        relevant_locks={i for i,l in ix.items() if asof is None or when(l["confirmed_at"])<=asof}
        ans={}
        for size in (2,3,4):
            stats={m:{str(n):{"hits":0,"mass_sum":0.0} for n in (16,32,64)} for m in MODELS}
            done=[];incomplete=[];unused=[];assigned=set()
            for d,p in sorted(by_day.items()):
                if asof is not None and when(p["cutoff"])>asof:continue
                g=p["groups"][str(size)];unused+=g["unused"]
                for ids in g["groups"]:
                    assigned.update(ids)
                    if not all(i in rr for i in ids):
                        incomplete.append({"ids":ids,"missing":[i for i in ids if i not in rr]});continue
                    gg=[rr[i] for i in ids];actual=tuple((g["hg"],g["ag"]) for g in gg)
                    done.append(ids)
                    for m in MODELS:
                        top=joint_top(gg,m)
                        for v in (16,32,64):
                            s=stats[m][str(v)];s["hits"]+=int(actual in {x for _,x in top[:v]});s["mass_sum"]+=math.fsum(p for p,_ in top[:v])
            for m in MODELS:
                for s in stats[m].values():s["mean_mass"]=s["mass_sum"]/len(done) if done else None
            ans[str(size)]={"complete":len(done),"incomplete":len(incomplete),"complete_ids":done,"incomplete_groups":incomplete,"unused_locked":unused,"unplanned_locked":sorted(relevant_locks-assigned-set(unused)),"models":stats}
        return ans
    current=metrics(rows);current["groups"]=group_report(rows)
    interim=None
    if n>=100:
        interim=metrics(selected);interim["groups"]=group_report(selected,when(seen[selected[-1]["id"]]["accepted_at"]));interim["ids"]=[r["id"] for r in selected];interim["status"]="INTERIM_DESCRIPTIVE"
    final=None
    if n==200:
        final=dict(current,status="FINAL_200",bootstrap_95=bootstrap(current,final=True) if current["days"]>=20 else None,automatic_winner=False)
    elif deadline:
        final=dict(current,status="INCOMPLETE",bootstrap_95=None,automatic_winner=False)
    return {"scope":"TEST_ONLY","study":STUDY,"real_locks":0,"reserved":reserved,"scored":n,"hold":sum(o["state"]=="HOLD" for o in outcomes),"pending":reserved-len(seen),"stop_new":reserved==CAP,"deadline":deadline,"current":current,"interim":interim,"final":final,"production_approved":False}
