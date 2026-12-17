import csv,io,zipfile,requests,time,json,hashlib
from xg60_official import regulation_totals
from xg60_validate import validate_game
from pathlib import Path
import os
def get(url):
    for i in range(4):
        r=requests.get(url,timeout=90,headers={"User-Agent":"Mozilla/5.0"})
        if r.status_code!=429:
            r.raise_for_status();return r.content
        time.sleep(60)
    raise RuntimeError("Rate limited")
# Freeze source-window membership before auditing; never substitute older games.
from audit_xg30_sources import main as source_windows
source_windows()
window=json.loads(Path("xg30-sources.json").read_text())
prior=json.loads(Path("data/audit/xg60-validation-strata-20261216.json").read_text())
missing=sorted({g for t in window["teams"] for g in t["ids"]}-{r["id"] for r in prior["records"]})
batch=int(os.environ.get("XG60_BATCH","4"))
assert 1<=batch<=4
ids=missing[(batch-1)*100:batch*100]
assert not set(ids)&set(json.loads(Path("data/audit/xg60-batch-1-20261216.json").read_text())["plan"]["ids"]), "Window shifted: overlapping batch"
assert not set(ids)&set(json.loads(Path("data/audit/xg60-batch-2-20261216.json").read_text())["plan"]["ids"]), "Window shifted: overlapping second batch"
assert not set(ids)&set(json.loads(Path("data/audit/xg60-batch-3-20261217.json").read_text())["plan"]["ids"]), "Window shifted: overlapping third batch"
assert len(ids)==77 and len(missing)==377, "Window size changed; reconcile before final batch"
assert not set(ids)&set(json.loads(Path("data/audit/xg60-batch-3-20261217.json").read_text())["plan"]["ids"]), "Window shifted: overlapping third batch"
rows={g:[] for g in ids}
hashes={}
for year in sorted({int(str(g)[:4]) for g in ids}):
    raw=get(f"https://peter-tanner.com/moneypuck/downloads/shots_{year}.zip")
    hashes[str(year)]=hashlib.sha256(raw).hexdigest()
    z=zipfile.ZipFile(io.BytesIO(raw))
    with z.open(next(n for n in z.namelist() if n.endswith(".csv"))) as f:
        for r in csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")):
            g=int(r["game_id"]);g=g if g>=1000000000 else g+year*1000000
            if g in rows: rows[g].append(r)
report={"planned_ids":ids,"source_sha256":hashes,"games":[],"batch":batch,"window_ids":sorted({g for t in window["teams"] for g in t["ids"]}),"missing_ids":missing}
Path("xg60-live.json").write_text(json.dumps(report,indent=2))
print(json.dumps({"batch":batch,"planned":len(ids),"missing_total":len(missing),"ids":ids}),flush=True)
for g in ids:
    time.sleep(3)
    b=get(f"https://api-web.nhle.com/v1/gamecenter/{g}/play-by-play")
    try:
        t,goals,sog=regulation_totals(json.loads(b),g)
    except ValueError as e:
        print(json.dumps({"excluded_id":g,"reason":str(e)}),flush=True)
        continue
    if not rows[g]:
        print(json.dumps({"excluded_id":g,"reason":"missing MoneyPuck rows"}),flush=True)
        continue
    item={"id":g,"official_sha256":hashlib.sha256(b).hexdigest(),"goals":goals,"sog":sog,"rows":len(rows[g])}
    item["mp_sog"]={team:sum(int(r["period"])<=3 and r["teamCode"]==team and r["event"] in ("SHOT","GOAL") for r in rows[g]) for team in t}
    item["mp_goals"]={team:sum(int(r["period"])<=3 and r["teamCode"]==team and r["event"]=="GOAL" for r in rows[g]) for team in t}
    try:
        item["xg60"]=validate_game(rows[g],t,goals,sog);item["status"]="accepted"
    except ValueError as e:
        item["status"]="rejected";item["reason"]=str(e)
    from collections import Counter
    mp=Counter((r["teamCode"],int(r["period"])) for r in rows[g] if int(r["period"])<=3)
    pbp=json.loads(b)
    names={int(pbp[k]["id"]):pbp[k]["abbrev"] for k in ("homeTeam","awayTeam")}
    nhl=Counter((names[int(e["details"]["eventOwnerTeamId"])],int(e["periodDescriptor"]["number"])) for e in pbp["plays"] if int(e["periodDescriptor"]["number"])<=3 and e["typeDescKey"] in ("goal","shot-on-goal","missed-shot"))
    item["attempt_deltas"]=[{"team":team,"period":p,"mp":mp[team,p],"nhl":nhl[team,p]} for team in t for p in (1,2,3)]
    item["diagnostic_xg"]={team:sum(float(r["xGoal"]) for r in rows[g] if int(r["period"])<=3 and r["teamCode"]==team) for team in t}
    # Conservative exact identity matching; ambiguous groups remain unmatched.
    from collections import defaultdict
    mp_groups=defaultdict(list); nhl_groups=defaultdict(list)
    for r in rows[g]:
        if int(r["period"])<=3:
            key=(r["teamCode"],int(r["period"]),int(float(r["time"]))-1200*(int(r["period"])-1),int(float(r["shooterPlayerId"] or 0)))
            mp_groups[key].append(r)
    for e in pbp["plays"]:
        p=int(e["periodDescriptor"]["number"]); kind=e["typeDescKey"]
        if p>3 or kind not in ("goal","shot-on-goal","missed-shot"): continue
        d=e["details"]; m,sec=map(int,e["timeInPeriod"].split(":"))
        key=(names[int(d["eventOwnerTeamId"])],p,m*60+sec,int(d.get("scoringPlayerId") or d.get("shootingPlayerId") or 0))
        nhl_groups[key].append(e)
    matched=0; type_changes=0; changed_xg=0.; unmatched_xg=0.; mp_unmatched=0; nhl_unmatched=0
    for key in mp_groups.keys()|nhl_groups.keys():
        a=mp_groups[key]; b=nhl_groups[key]
        if key[3]>0 and len(a)==len(b)==1:
            matched+=1
            if {"SHOT":"shot-on-goal","MISS":"missed-shot","GOAL":"goal"}[a[0]["event"]]!=b[0]["typeDescKey"]:
                type_changes+=1;changed_xg+=float(a[0]["xGoal"])
        else:
            mp_unmatched+=len(a);nhl_unmatched+=len(b);unmatched_xg+=sum(float(r["xGoal"]) for r in a)
    item["identity_audit"]={"matched":matched,"type_changes":type_changes,"changed_xg":changed_xg,"mp_unmatched":mp_unmatched,"nhl_unmatched":nhl_unmatched,"unmatched_xg":unmatched_xg}
    # Second pass: only mutually unique candidates within one second.
    left={k:v[0] for k,v in mp_groups.items() if k[3]>0 and len(v)==1 and not nhl_groups.get(k)}
    right={k:v[0] for k,v in nhl_groups.items() if k[3]>0 and len(v)==1 and not mp_groups.get(k)}
    candidates={k:[j for j in right if k[:2]==j[:2] and k[3]==j[3] and abs(k[2]-j[2])<=1] for k in left}
    pairs=[(k,js[0]) for k,js in candidates.items() if len(js)==1 and sum(js[0] in v for v in candidates.values())==1]
    recovered_xg=sum(float(left[k]["xGoal"]) for k,j in pairs)
    item["tolerance_audit"]={"additional_matches":len(pairs),"recovered_xg":recovered_xg,"remaining_mp":mp_unmatched-len(pairs),"remaining_nhl":nhl_unmatched-len(pairs),"remaining_mp_xg":unmatched_xg-recovered_xg,"pairs":[{"team":k[0],"period":k[1],"mp_second":k[2],"nhl_second":j[2],"player":k[3],"xg":float(left[k]["xGoal"])} for k,j in pairs]}
    # Diagnostic only: same team, period, second, but different player IDs.
    used_l={k for k,j in pairs}; used_r={j for k,j in pairs}
    lc={k:r for k,r in left.items() if k not in used_l}
    rc={k:r for k,r in right.items() if k not in used_r}
    pc={k:[j for j in rc if k[:3]==j[:3] and k[3]!=j[3]] for k in lc}
    pp=[(k,js[0]) for k,js in pc.items() if len(js)==1 and sum(js[0] in v for v in pc.values())==1]
    px=sum(float(lc[k]["xGoal"]) for k,j in pp)
    item["player_audit"]={"candidate_pairs":len(pp),"candidate_xg":px,"pairs":[{"team":k[0],"period":k[1],"second":k[2],"mp_player":k[3],"nhl_player":j[3],"xg":float(lc[k]["xGoal"])} for k,j in pp]}
    # Shadow acceptance: all attempts uniquely identified, goals unchanged,
    # only shot/miss classification differences allowed.
    goal_conflicts=sum(1 for k,a in mp_groups.items() if k[3]>0 and len(a)==1 and len(nhl_groups.get(k,[]))==1 and ((a[0]["event"]=="GOAL")!=(nhl_groups[k][0]["typeDescKey"]=="goal")))
    goal_conflicts+=sum(1 for k,j in pairs if ((left[k]["event"]=="GOAL")!=(right[j]["typeDescKey"]=="goal")))
    # Retain all original structural checks apart from SOG classification.
    structural_ok=True
    try:
        validate_game(rows[g],t,goals,item["mp_sog"])
    except ValueError:
        structural_ok=False
    item["shadow_validation"]={"complete_identity":mp_unmatched==nhl_unmatched==len(pairs),"goal_conflicts":goal_conflicts,"eligible":structural_ok and mp_unmatched==nhl_unmatched==len(pairs) and goal_conflicts==0 and all(d["mp"]==d["nhl"] for d in item["attempt_deltas"])}
    report["games"].append(item)
    print(json.dumps(item),flush=True)
    with open("xg60-live.json","w") as f:json.dump(report,f,indent=2)

print(json.dumps({"total":len(report["games"]),"accepted":sum(g["status"]=="accepted" for g in report["games"]),"source_sha256":report["source_sha256"]}),flush=True)

print(json.dumps({"equal_attempt_counts":sum(all(d["mp"]==d["nhl"] for d in g["attempt_deltas"]) for g in report["games"]),"rejected_equal_attempt_counts":sum(g["status"]=="rejected" and all(d["mp"]==d["nhl"] for d in g["attempt_deltas"]) for g in report["games"])}),flush=True)

print(json.dumps({"tolerance_summary":{k:sum(g["tolerance_audit"][k] for g in report["games"]) for k in ("additional_matches","recovered_xg","remaining_mp","remaining_nhl","remaining_mp_xg")}}),flush=True)

print(json.dumps({"player_summary":{k:sum(g["player_audit"][k] for g in report["games"]) for k in ("candidate_pairs","candidate_xg")}}),flush=True)

print(json.dumps({"shadow_summary":{"eligible":[g["id"] for g in report["games"] if g["shadow_validation"]["eligible"]],"previously_rejected_eligible":[g["id"] for g in report["games"] if g["shadow_validation"]["eligible"] and g["status"]=="rejected"],"previously_accepted_ineligible":[g["id"] for g in report["games"] if not g["shadow_validation"]["eligible"] and g["status"]=="accepted"]}}),flush=True)
