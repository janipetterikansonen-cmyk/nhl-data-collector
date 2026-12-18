"""Read-only MoneyPuck diagnostics. Run from repository root; output to stdout."""
import csv, io, json, hashlib, zipfile, collections
import requests
from pathlib import Path

def fetch(url):
    r = requests.get(url, timeout=(15, 120))
    r.raise_for_status()
    return r.content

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
            for r in grouped[gid]:
                p = int(r["period"])
                if p <= 4 and r["event"] in ("SHOT","GOAL"):
                    mp[p,r["teamCode"]] += 1
                    mp_events.append({"period":p,"team":r["teamCode"],"id":r["shotID"],"event":r["event"],"time":r.get("time")})
            for r in d["plays"]:
                p = r["periodDescriptor"]["number"]
                if p <= 4 and r["typeDescKey"] in ("shot-on-goal","goal"):
                    t = teams[r["details"]["eventOwnerTeamId"]]
                    nhl[p,t] += 1
                    nhl_events.append({"period":p,"team":t,"id":r["eventId"],"event":r["typeDescKey"],"time":r["timeInPeriod"]})
            report.append({"id":gid,"nhl_sha256":hashlib.sha256(raw).hexdigest(),"money_rows":len(grouped[gid]),"counts":[{"period":p,"team":t,"mp":mp[p,t],"nhl":nhl[p,t],"delta":mp[p,t]-nhl[p,t]} for p,t in sorted(mp.keys() | nhl.keys())],"mp_events":mp_events,"nhl_events":nhl_events})
        except Exception as e:
            report.append({"id":gid,"error":str(e)})
    print(json.dumps({"money_sha256":hashlib.sha256(blob).hexdigest(),"original_sha256":archive["source_sha256"],"records":report},indent=2))

if __name__ == "__main__":
    main()
