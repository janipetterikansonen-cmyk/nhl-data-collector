"""Read-only reconciliation of archived xG60 games with official schedules."""
import json,sys,time
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from nhl_maaliero22b_history_audit import audit_history
from audit_xg30_sources import main
main()
window=json.loads(Path("xg30-sources.json").read_text())
paths=["xg60-validation-strata-20261216.json","xg60-batch-1-20261216.json","xg60-batch-2-20261216.json","xg60-batch-3-20261217.json","xg60-batch-4-20261217.json"]
records=[]
for p in paths:
    d=json.loads((Path("data/audit")/p).read_text())
    records.extend(d.get("records",d.get("games",[])))
ids=[r["id"] for r in records]
assert len(ids)==len(set(ids))==493
now=datetime.now(timezone.utc)
schedules={}
out=[]
for t in window["teams"]:
    item={"team":t["team"],"ids":t["ids"],"missing_archive":sorted(set(t["ids"])-set(ids))}
    try:
        audit_history(t["team"],t["ids"],now,schedules)
        item["official_match"]=True
    except Exception as e:
        item["official_match"]=False
        item["error"]=str(e)
    out.append(item)
    print(json.dumps(item),flush=True)
    time.sleep(3)
wids={g for t in out for g in t["ids"]}
report={"as_of":now.isoformat(),"team_sha256":window["team_sha256"],"shot_sha256":window["shot_sha256"],"teams":out,"archive_only":sorted(set(ids)-wids),"window_only":sorted(wids-set(ids))}
Path("xg60-window-audit.json").write_text(json.dumps(report,indent=2))
print(json.dumps({"teams":len(out),"official_matches":sum(t["official_match"] for t in out),"archive_only":report["archive_only"],"window_only":report["window_only"]}),flush=True)
