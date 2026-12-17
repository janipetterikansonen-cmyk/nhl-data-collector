"""Frozen official-window comparison; diagnostic only, no production approvals."""
import json,math
from pathlib import Path
from collections import Counter
base=Path("data/audit")
official=json.loads((base/"xg60-official-window-20261217.json").read_text())
paths=["xg60-validation-strata-20261216.json","xg60-batch-1-20261216.json","xg60-batch-2-20261216.json","xg60-batch-3-20261217.json","xg60-batch-4-20261217.json","xg60-recent-20261217.json"]
games={}
for p in paths:
    d=json.loads((base/p).read_text())
    for r in d.get("records",d.get("games",[])):
        assert r["id"] not in games
        games[r["id"]]=r
assert len(games)==497
out=[]
for t in official["teams"]:
    team=t["team"]
    ids=t["ids"] if t["official_match"] else [int(g) for g in json.loads(t["error"].split("expected_order=")[1].split("; selected_order=")[0].replace("'",'"'))]
    assert len(ids)==len(set(ids))==30
    gf=[];ga=[];quality=Counter()
    for g in ids:
        r=games[g]
        x=r.get("diagnostic_xg",r.get("xg"))
        assert len(x)==2 and team in x
        gf.append(x[team]);ga.append(next(v for k,v in x.items() if k!=team))
        old=r.get("old",r.get("status"))=="accepted"
        new=r.get("new",r.get("shadow_validation",{}).get("eligible",False))
        quality["both" if old and new else "old_only" if old else "new_only" if new else "neither"]+=1
    item={"team":team,"ids":ids,"xGF60":sum(gf)/30,"xGA60":sum(ga)/30,"quality":dict(quality),"production_approved":False}
    out.append(item)
    print(json.dumps(item),flush=True)
assert len(out)==32
pairs=[]
for h in out:
    for a in out:
        if h is a:continue
        lh=(h["xGF60"]+a["xGA60"])/2*1.00869
        la=(a["xGF60"]+h["xGA60"])/2*.88508978
        pairs.append({"home":h["team"],"away":a["team"],"lambda_home":lh,"lambda_away":la})
report={"teams":out,"pairs":pairs,"scope":"Frozen official history from run 49992935847, diagnostic xG including unapproved games; no live forecasts or market adjustment."}
Path("xg60-frozen-window.json").write_text(json.dumps(report,indent=2))
print(json.dumps({"teams":len(out),"unique_games":len({g for t in out for g in t["ids"]}),"pairs":len(pairs),"mean_gf":sum(t["xGF60"] for t in out)/32,"mean_ga":sum(t["xGA60"] for t in out)/32,"mean_lambda_home":sum(p["lambda_home"] for p in pairs)/len(pairs),"mean_lambda_away":sum(p["lambda_away"] for p in pairs)/len(pairs)}),flush=True)
