"""Read-only MoneyPuck diagnostics. Run from repository root; output to stdout."""
import csv, io, json, hashlib, zipfile, collections
import requests
import time
from pathlib import Path

def fetch(url):
    for attempt in range(4):
        if "api-web.nhle.com" in url:
            time.sleep(2)
        r = requests.get(url, timeout=(15, 120))
        if r.status_code != 429:
            r.raise_for_status()
            return r.content
        if attempt < 3:
            retry = r.headers.get("Retry-After", "")
            time.sleep(max(60 * (attempt + 1), int(retry) if retry.isdigit() else 0))
    r.raise_for_status()

def main():
    archive = json.loads(Path("data/moneypuck_xg/20261218T113051586439Z.json").read_text())
    ids = {int(r["nhl_game_id"]) for r in archive["records"]}
    blob = fetch(archive["source_url"])
    grouped = collections.defaultdict(list)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if len(names) != 1:
            raise ValueError("Unexpected CSV layout")
        with z.open(names[0]) as f:
            for row in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
                raw = int(row["game_id"])
                gid = raw if raw >= 1000000000 else 2026000000 + raw
                if gid in ids:
                    grouped[gid].append(row)
    report = []
    for gid in sorted(ids):
        try:
            raw = fetch(f"https://api-web.nhle.com/v1/gamecenter/{gid}/play-by-play")
            d = json.loads(raw)
            if d["id"] != gid or d["gameState"] != "OFF":
                raise ValueError("NHL identity or state mismatch")
            teams = {d[k]["id"]: d[k]["abbrev"] for k in ("homeTeam","awayTeam")}
            mp, nhl = collections.Counter(), collections.Counter()
            mp_events, nhl_events = [], []
            mp_all, nhl_all = [], []
            for r in grouped[gid]:
                p = int(r["period"])
                if p <= 4:
                    mp_all.append({"period":p,"team":r["teamCode"],"id":r["shotID"],"event":r["event"],"time":r.get("time"),"xGoal":r.get("xGoal")})
                if p <= 4 and r["event"] in ("SHOT","GOAL"):
                    mp[p,r["teamCode"]] += 1
                    mp_events.append({"period":p,"team":r["teamCode"],"id":r["shotID"],"event":r["event"],"time":r.get("time")})
            for r in d["plays"]:
                p = r["periodDescriptor"]["number"]
                if p <= 4:
                    nhl_all.append({"period":p,"team":teams.get(r.get("details",{}).get("eventOwnerTeamId")),"id":r["eventId"],"event":r["typeDescKey"],"time":r["timeInPeriod"],"details":r.get("details",{})})
                if p <= 4 and r["typeDescKey"] in ("shot-on-goal","goal"):
                    t = teams[r["details"]["eventOwnerTeamId"]]
                    nhl[p,t] += 1
                    nhl_events.append({"period":p,"team":t,"id":r["eventId"],"event":r["typeDescKey"],"time":r["timeInPeriod"]})
            report.append({"id":gid,"nhl_sha256":hashlib.sha256(raw).hexdigest(),"money_rows":len(grouped[gid]),"counts":[{"period":p,"team":t,"mp":mp[p,t],"nhl":nhl[p,t],"delta":mp[p,t]-nhl[p,t]} for p,t in sorted(mp.keys() | nhl.keys())],"mp_events":mp_events,"nhl_events":nhl_events,"mp_all":mp_all,"nhl_all":nhl_all})
        except Exception as e:
            report.append({"id":gid,"error":str(e)})
            if isinstance(e, requests.HTTPError) and e.response is not None and e.response.status_code == 429:
                break
    print(json.dumps({"money_sha256":hashlib.sha256(blob).hexdigest(),"original_sha256":archive["source_sha256"],"records":report},indent=2))
    if len(report) != len(ids) or any("error" in r or not r.get("money_rows") for r in report):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
