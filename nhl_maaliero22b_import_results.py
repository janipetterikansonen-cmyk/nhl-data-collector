import json, hashlib
from pathlib import Path
from datetime import datetime, timezone
from nhl_general_results import get, regulation, norm, utc

p=Path("data/maaliero22b/imports/Maaliero22B_lukitus_20261130.json")
raw=p.read_bytes()
digest=hashlib.sha256(raw).hexdigest()
assert digest=="cdc95e5bc891c0f4bb7b1c5db00e62745785d85cb890f9214af96531b235ca04"
games=json.loads(raw)["games"]
assert len(games)==len({g["nhl_game_id"] for g in games})==9
results=[]
for g in games:
    gid=g["nhl_game_id"]
    path=f"/gamecenter/{gid}/landing"
    d=get(path)
    assert d["id"]==gid
    assert (norm(d["homeTeam"]["abbrev"]),norm(d["awayTeam"]["abbrev"]))==(norm(g["home"]),norm(g["away"]))
    assert utc(g["locked_utc"])<utc(d["startTimeUTC"])
    assert utc(g["start_utc"])==utc(d["startTimeUTC"])
    h,a,periods=regulation(d)
    results.append(dict(nhl_game_id=gid,home=g["home"],away=g["away"],home_60=h,away_60=a,periods=periods,source="https://api-web.nhle.com/v1"+path,source_sha256=hashlib.sha256(json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest(),official_payload=d,checked_at_utc=datetime.now(timezone.utc).isoformat(),original_snapshot_sha256=digest))
    print(gid,g["home"],g["away"],h,a)
out=Path("data/maaliero22b/imports/results_20261130.json")
out.write_text(json.dumps(results,indent=2,ensure_ascii=False)+"\n")
print("Verified results:",len(results))
