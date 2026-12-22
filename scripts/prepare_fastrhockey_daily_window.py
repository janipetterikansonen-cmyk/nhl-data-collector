"""Read-only official schedule plan; never locks predictions."""
import json,sys,time
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from nhl_general_results import get,norm,utc
from nhl_maaliero22b_history import norm as api_team
from nhl_maaliero22b_history_audit import audit_history
now=datetime.now(timezone.utc)
year=now.year if now.month>=7 else now.year-1
f=json.loads(Path("data/audit/xg60-frozen-window-20261217.json").read_text())
cache=json.loads(Path("fastrhockey-cache.json").read_text())
old={g["id"] for g in cache["games"]}
schedules={}
out=[]
for t in f["teams"]:
    team=api_team(t["team"])
    official={}
    try:
        for season in (year-1,year):
            key=(team,str(season))
            schedules[key]=get("/club-schedule-season/"+team+"/"+str(season)+str(season+1))["games"]
            time.sleep(2)
            for g in schedules[key]:
                if g["gameType"]!=2 or utc(g["startTimeUTC"])>=now: continue
                if norm(team) not in (norm(g["homeTeam"]["abbrev"]),norm(g["awayTeam"]["abbrev"])): raise ValueError("Team mismatch")
                if g["gameState"]=="OFF": official[str(g["id"])]=utc(g["startTimeUTC"])
                elif g["gameState"] in ("FINAL","LIVE","CRIT"): raise ValueError("Unfinished recent game")
        ids=sorted(official,key=lambda k:(official[k],k))[-30:]
        if len(ids)!=30: raise ValueError("Incomplete 30 game window")
        audit_history(t["team"],ids,now,schedules)
        out.append({"team":t["team"],"ids":list(map(int,ids)),"eligible":True})
    except Exception as e:
        out.append({"team":t["team"],"eligible":False,"error":str(e)})
ids={g for t in out for g in t.get("ids",[])}
report={"as_of":now.isoformat(),"teams":out,"new_ids":sorted(ids-old),"reused_ids":sorted(ids&old),"complete":len(out)==32 and all(t["eligible"] for t in out),"production_approved":False}
Path("fastrhockey-live-window.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
if not report["complete"]: raise SystemExit(1)
