import hashlib,json
from pathlib import Path
from nhl_maaliero22b_audit import envelope,dt
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def audit_odds(data):
    data=Path(data)
    reports={sha(p):p for p in data.glob("NHL_report_*.json")}
    passed=[]; errors=[]
    for p in sorted((data/"maaliero22b"/"locks").glob("*.json")):
        try:
            r=envelope(p)["record"]
            report=json.loads(reports[r["report_sha256"]].read_bytes())
            raw=data/Path(report["raw_file"]).name
            if sha(raw)!=r["raw_sha256"] or raw.stat().st_size!=report["bytes"]: raise ValueError("raw hash/size")
            if report["bookmaker"]!="unibet" or report["success"] is not True or report["http_status"]!=200: raise ValueError("report")
            if not dt(report["request_started_utc"])<=dt(report["response_received_utc"])==dt(r["received_utc"])<=dt(r["locked_utc"])<dt(r["official_start_utc"]): raise ValueError("timing")
            matches=[f for f in json.loads(raw.read_bytes()) if f["fixtureId"]==r["fixture_id"]]
            if len(matches)!=1: raise ValueError("fixture")
            f=matches[0]
            if dt(f["startTime"])!=dt(r["start_utc"]) or f["sportId"]!=15 or f["tournamentId"]!=234: raise ValueError("schedule")
            u=f["bookmakerOdds"]["unibet"]
            if not u["bookmakerIsActive"] or u["suspended"]: raise ValueError("bookmaker inactive")
            keys={"153:153","153:154","153:155","1526:1526","1526:1527","1530:1530","1530:1531"}
            if set(r["odds"])!=keys: raise ValueError("market set")
            for key in keys:
                m,o=key.split(":"); market=u["markets"][m]; player=market["outcomes"][o]["players"]["0"]
                if not market["marketActive"] or not player["active"] or player["price"]!=r["odds"][key]: raise ValueError("price "+key)
            passed.append(int(p.stem))
        except (ValueError,KeyError,TypeError,OSError) as e: errors.append({"file":p.name,"error":str(e)})
    return {"odds_passed":passed,"errors":errors}
if __name__=="__main__": print(json.dumps(audit_odds("data"),indent=2))
