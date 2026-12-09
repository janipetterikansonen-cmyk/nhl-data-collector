import json,time,os
from pathlib import Path
from datetime import datetime
from football_history_probe import get
from football_account_probe import parse_account
from football_guarded_pilot import preflight
from football_ledger_store import persist_reservation
from football_quota_guard import decide,cycle,ZONE,LIMIT

TARGET={17:2,18:2,8:2,23:2,35:1,34:1}
START="2026-11-27T00:00:00Z"
END="2026-12-02T00:00:00Z"

def select(rows):
    groups={k:[] for k in TARGET}
    seen=set()
    for f in rows:
        if f.get("sportId")!=10 or f.get("statusId")!=2 or f.get("hasOdds") is not True or f.get("tournamentId") not in TARGET:
            continue
        fid=f["fixtureId"]
        t=datetime.fromisoformat(f["startTime"].replace("Z","+00:00"))
        if not fid or fid in seen or t.tzinfo is None or not datetime.fromisoformat(START.replace("Z","+00:00"))<=t<datetime.fromisoformat(END.replace("Z","+00:00")):
            continue
        seen.add(fid)
        groups[f["tournamentId"]].append({k:f[k] for k in ("fixtureId","tournamentId","participant1Name","participant2Name","startTime","trueStartTime")})
    return [f for k,rows in groups.items() for f in sorted(rows,key=lambda x:(x["startTime"],x["fixtureId"]))[:TARGET[k]]]

def authorize(activate=False):
    if not activate:
        return False,"fixture_query_reservation_pending"
    allowed,reason,start,total=preflight()
    if not allowed:
        return False,reason
    run_id=os.environ["GITHUB_RUN_ID"]+"-"+os.environ["GITHUB_RUN_ATTEMPT"]
    persist_reservation(start,run_id,datetime.now(ZONE),total)
    time.sleep(6)
    account=parse_account(get("account"))
    now=datetime.now(ZONE)
    if account["request_limit"]!=LIMIT or cycle(now.date())[0]!=start:
        return False,"post_reservation_cycle_or_limit_changed"
    return decide(now,account["request_count"],now,total,start,True)

def main():
    # Deliberately blocked until shared quota reservation is audited.
    allowed,reason=authorize(activate=False)
    report={"allowed":allowed,"reason":reason,"fixture_attempts":0}
    Path("football-fixture-report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    raise SystemExit(1)

if __name__=="__main__":main()
