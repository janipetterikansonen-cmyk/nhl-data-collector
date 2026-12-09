import json,time
from pathlib import Path
from datetime import datetime
from football_history_probe import get
from football_account_probe import parse_account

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

def main():
    # Deliberately blocked until shared quota reservation is audited.
    report={"allowed":False,"reason":"fixture_query_reservation_pending","fixture_attempts":0}
    Path("football-fixture-report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    raise SystemExit(1)

if __name__=="__main__":main()
