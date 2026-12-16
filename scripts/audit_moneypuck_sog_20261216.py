"""Read-only diagnostic; no OddsPapi, no production writes."""
import csv, io, zipfile, hashlib, json, collections
import requests
import time
from pathlib import Path
IDS=[2026020431,2026020432,2026020435,2026020437,2026020438,2026020439,2026020440,2026020445,2026020447,2026020449,2026020450,2026020451,2026020452,2026020458,2026020459,2026020462,2026020490,2026020491,2026020502,2026020519,2026020517,2026020529,2026020530,2026020527,2026020528,2026020533,2026020531]
URL="https://peter-tanner.com/moneypuck/downloads/shots_2026.zip"
def get(url):
    for attempt in range(4):
        if "api-web.nhle.com" in url:
            time.sleep(3)
        r=requests.get(url,timeout=(15,120))
        if r.status_code != 429:
            r.raise_for_status()
            return r.content
        delay=r.headers.get("Retry-After","60")
        if not delay.isdigit() or int(delay)>120:
            r.raise_for_status()
        time.sleep(max(60,int(delay)))
    r.raise_for_status()
def main():
    blob=get(URL)
    z=zipfile.ZipFile(io.BytesIO(blob))
    names=[n for n in z.namelist() if n.endswith(".csv")]
    assert len(names)==1,names
    groups=collections.defaultdict(collections.Counter)
    shots=collections.defaultdict(list)
    with z.open(names[0]) as f:
        for r in csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")):
            gid=int(r["game_id"])
            if gid<1000000000: gid+=2026000000
            if gid in IDS:
                groups[gid][(r["teamCode"],int(r["period"]),r["event"])]+=1
                shots[gid].append({k:r.get(k) for k in ("shotID","teamCode","period","event","time","xGoal","goal","shooterPlayerId")})
    teamraw=get("https://moneypuck.com/moneypuck/playerData/careers/gameByGame/all_teams.csv")
    teamrows=[]
    for r in csv.DictReader(io.StringIO(teamraw.decode("utf-8-sig"))):
        if r["situation"]=="all" and int(r["gameId"]) in IDS:
            teamrows.append({k:r.get(k) for k in ("gameId","team","xGoalsFor","xGoalsAgainst","iceTime","gameDate")})
    Path("sog-audit.json").write_text(json.dumps({"complete":False,"team_rows":teamrows}))
    out=[]
    for gid in IDS:
        raw=get(f"https://api-web.nhle.com/v1/gamecenter/{gid}/play-by-play")
        d=json.loads(raw)
        assert d["id"]==gid
        teams={d[k]["id"]:d[k]["abbrev"] for k in ("homeTeam","awayTeam")}
        nhl=collections.Counter()
        plays=[]
        for p in d["plays"]:
            t=teams.get(p.get("details",{}).get("eventOwnerTeamId"))
            if t and p["typeDescKey"] in ("shot-on-goal","goal","missed-shot"):
                nhl[(t,p["periodDescriptor"]["number"],p["typeDescKey"])]+=1
                plays.append({"team":t,"period":p["periodDescriptor"]["number"],"event":p["typeDescKey"],"eventId":p.get("eventId"),"timeInPeriod":p.get("timeInPeriod"),"details":p.get("details",{})})
        boxraw=get(f"https://api-web.nhle.com/v1/gamecenter/{gid}/boxscore")
        box=json.loads(boxraw)
        assert box["id"]==gid
        out.append({"id":gid,"moneypuck_shots":shots[gid],"nhl_plays":plays,"moneypuck_events":[[*k,v] for k,v in sorted(groups[gid].items())],"nhl_events":[[*k,v] for k,v in sorted(nhl.items())],"official_sog":{box[k]["abbrev"]:box[k]["sog"] for k in ("homeTeam","awayTeam")},"pbp_sha256":hashlib.sha256(raw).hexdigest(),"box_sha256":hashlib.sha256(boxraw).hexdigest()})
        Path("sog-audit.json").write_text(json.dumps({"source_sha256":hashlib.sha256(blob).hexdigest(),"complete":len(out)==len(IDS),"records":out,"team_rows":teamrows,"team_source_sha256":hashlib.sha256(teamraw).hexdigest()},indent=2))
    print(json.dumps({"source_sha256":hashlib.sha256(blob).hexdigest(),"complete":len(out)==len(IDS),"records":out,"team_rows":teamrows,"team_source_sha256":hashlib.sha256(teamraw).hexdigest()},indent=2))
if __name__=="__main__": main()
