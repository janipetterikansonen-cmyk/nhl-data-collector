import csv,io,zipfile,requests,time,json,hashlib
from xg60_official import regulation_totals
from xg60_validate import validate_game
ids=[2026020431,2026020432,2026020435,2026020437,2026020438,2026020439,2026020440,2026020445,2026020447,2026020449,2026020450,2026020451,2026020452,2026020458,2026020459,2026020462,2026020490,2026020491,2026020502,2026020519,2026020517,2026020529,2026020530,2026020527,2026020528,2026020533,2026020531]
def get(url):
    for i in range(4):
        r=requests.get(url,timeout=90,headers={"User-Agent":"Mozilla/5.0"})
        if r.status_code!=429:
            r.raise_for_status();return r.content
        time.sleep(60)
    raise RuntimeError("Rate limited")
raw=get("https://peter-tanner.com/moneypuck/downloads/shots_2026.zip")
z=zipfile.ZipFile(io.BytesIO(raw))
rows={g:[] for g in ids}
with z.open(next(n for n in z.namelist() if n.endswith(".csv"))) as f:
    for r in csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")):
        g=int(r["game_id"]);g=g if g>=1000000000 else g+2026*1000000
        if g in rows: rows[g].append(r)
report={"source_sha256":hashlib.sha256(raw).hexdigest(),"games":[]}
for g in ids:
    time.sleep(3)
    b=get(f"https://api-web.nhle.com/v1/gamecenter/{g}/play-by-play")
    t,goals,sog=regulation_totals(json.loads(b),g)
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
    report["games"].append(item)
    print(json.dumps(item),flush=True)
    with open("xg60-live.json","w") as f:json.dump(report,f,indent=2)

print(json.dumps({"total":len(report["games"]),"accepted":sum(g["status"]=="accepted" for g in report["games"]),"source_sha256":report["source_sha256"]}),flush=True)

print(json.dumps({"equal_attempt_counts":sum(all(d["mp"]==d["nhl"] for d in g["attempt_deltas"]) for g in report["games"]),"rejected_equal_attempt_counts":sum(g["status"]=="rejected" and all(d["mp"]==d["nhl"] for d in g["attempt_deltas"]) for g in report["games"])}),flush=True)
