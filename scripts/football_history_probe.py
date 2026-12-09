import os,json,time,math
from datetime import datetime,timezone
from pathlib import Path
import requests
from football_account_probe import parse_account

FIXTURE="id1000003472036314"
CUTOFF=datetime.fromisoformat("2026-11-27T19:45:00+00:00")
BASE="https://api.oddspapi.io/v4/"
def get(endpoint,**params):
    response=requests.get(BASE+endpoint,params={"apiKey":os.environ["ODDSPAPI_API_KEY"],**params},timeout=45,allow_redirects=False)
    if response.status_code!=200:
        raise RuntimeError("http_"+str(response.status_code))
    return response.json()

def inspect(data):
    if data["fixtureId"]!=FIXTURE:
        raise ValueError("fixture_mismatch")
    markets=data["bookmakers"]["pinnacle"]["markets"]
    report={}
    for mid,ids in {"101":["101","102","103"],"1010":["1010","1011"]}.items():
        for oid in ids:
            snaps=markets.get(mid,{}).get("outcomes",{}).get(oid,{}).get("players",{}).get("0",[])
            pre=[]
            for s in snaps:
                t=datetime.fromisoformat(s["createdAt"].replace("Z","+00:00"))
                if t.tzinfo is None: raise ValueError("naive_timestamp")
                if t<CUTOFF: pre.append((t,s))
            pre.sort(key=lambda x:x[0])
            valid=[(t,s) for t,s in pre if s.get("active") is True and type(s.get("price")) in (int,float) and math.isfinite(s["price"]) and s["price"]>1]
            report[oid]={"snapshots":len(snaps),"prematch":len(pre),"valid_active":len(valid),"first_seen":valid[0][0].isoformat() if valid else None,"last_seen":valid[-1][0].isoformat() if valid else None,"last_state_active":pre[-1][1].get("active") is True if pre else False}
    return report

def main():
    report={"fixture_id":FIXTURE,"cutoff":CUTOFF.isoformat(),"history_attempts":0}
    try:
        before=parse_account(get("account"))
        if before["request_limit"]!=250 or before["request_remaining"]<150:
            raise ValueError("quota_safety_stop")
        report["before"]=before["request_count"]
        time.sleep(6)
        report["history_attempts"]=1
        try:
            data=get("historical-odds",fixtureId=FIXTURE,bookmakers="pinnacle")
            report["coverage"]=inspect(data)
        finally:
            time.sleep(6)
            after=parse_account(get("account"))
            report["after"]=after["request_count"]
            report["delta"]=report["after"]-report["before"]
    except Exception as exc:
        report["error"]=type(exc).__name__
    Path("football-history-report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    if "error" in report: raise SystemExit(1)

if __name__=="__main__": main()
