import csv,gzip,hashlib,io,json,math
from pathlib import Path
from nhl_maaliero22b_audit import envelope,dt
ALIASES={"NJ":"NJD","SJ":"SJS","LA":"LAK","TB":"TBL","MON":"MTL"}
def norm(t): return ALIASES.get(t,t)
def verify(r,raw):
    if hashlib.sha256(raw).hexdigest()!=r["history_sha256"]: raise ValueError("history hash")
    if not dt(r["history_fetched_utc"])<=dt(r["locked_utc"])<dt(r["official_start_utc"]): raise ValueError("history timing")
    from zoneinfo import ZoneInfo
    zone=ZoneInfo("America/New_York")
    expected=min(dt(r["official_start_utc"]).astimezone(zone).date(),dt(r["history_fetched_utc"]).astimezone(zone).date()).isoformat()
    if r["history_cutoff_exclusive"]!=expected: raise ValueError("history cutoff")
    cutoff=expected.replace("-","")
    teams={norm(r["home"]),norm(r["away"])}
    data={}
    for q in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        t=norm(q["team"]); gid=str(int(q["gameId"]))
        if t not in teams or q["situation"]!="all" or q["playoffGame"]!="0" or len(gid)!=10 or gid[4:6]!="02" or q["gameDate"]>=cutoff: continue
        v=(q["gameDate"],float(q["xGoalsFor"]),float(q["xGoalsAgainst"]))
        if any(not math.isfinite(x) or x<0 for x in v[1:]): raise ValueError("invalid xG")
        if (t,gid) in data and data[t,gid]!=v: raise ValueError("conflicting xG")
        data[t,gid]=v
    def means(t,ids):
        rows=sorted((v[0],gid,v[1],v[2]) for (team,gid),v in data.items() if team==norm(t))[-30:]
        if len(rows)<20 or [x[1] for x in rows]!=list(map(str,ids)): raise ValueError("history IDs")
        return [sum(x[i] for x in rows)/len(rows) for i in (2,3)]
    hf,ha=means(r["home"],r["home_history"]); af,aa=means(r["away"],r["away_history"])
    lh=(hf+aa)/2*1.00869; la=(af+ha)/2*.88508978
    if max(abs(lh-r["lambda_home"]),abs(la-r["lambda_away"]))>1e-12: raise ValueError("lambda mismatch")
    return lh,la
def audit(root):
    root=Path(root); passed=[]; missing=[]; errors=[]; cache_sha=None; raw=None
    for p in sorted((root/"locks").glob("*.json")):
        try:
            r=envelope(p)["record"]; sha=r["history_sha256"]; f=root/"history_evidence"/(sha+".csv.gz")
            if not f.exists(): missing.append(int(p.stem)); continue
            if sha!=cache_sha:
                raw=gzip.decompress(f.read_bytes()); cache_sha=sha
            verify(r,raw); passed.append(int(p.stem))
        except (ValueError,KeyError,TypeError,OSError) as e: errors.append({"file":p.name,"error":str(e)})
    return {"xg_passed":passed,"missing_evidence":missing,"errors":errors}
if __name__=="__main__": print(json.dumps(audit("data/maaliero22b"),indent=2))
