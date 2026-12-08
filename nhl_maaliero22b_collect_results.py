import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone
from nhl_general_results import get, regulation, norm, utc
from nhl_maaliero22b_archive import archive, read, canonical
root=Path("data/maaliero22b")
for p in sorted((root/"locks").glob("*.json")):
    gid=int(p.stem)
    receipt=root/"receipts"/p.name
    if not receipt.exists():
        print("Unverified lock skipped",gid)
        continue
    r=read("locks",gid,root)
    q=json.loads(receipt.read_text())
    assert q["nhl_game_id"]==gid
    assert q["file_sha256"]==hashlib.sha256(p.read_bytes()).hexdigest()
    assert utc(q["server_observed_utc"])<utc(r["official_start_utc"])
    if (root/"results"/p.name).exists():
        read("results",gid,root)
        continue
    if datetime.now(timezone.utc)<utc(r["official_start_utc"]):
        continue
    d=get(f"/gamecenter/{gid}/landing")
    if d["gameState"]!="OFF":
        continue
    assert d["id"]==gid and d["gameType"]==2
    assert (norm(d["homeTeam"]["abbrev"]),norm(d["awayTeam"]["abbrev"]))==(norm(r["home"]),norm(r["away"]))
    assert utc(q["server_observed_utc"])<utc(d["startTimeUTC"])
    h,a,periods=regulation(d)
    record={"nhl_game_id":gid,"lock_sha256":hashlib.sha256(canonical(r)).hexdigest(),"home_60":h,"away_60":a,"periods":periods,"official_payload":d,"source_sha256":hashlib.sha256(canonical(d)).hexdigest(),"checked_at_utc":datetime.now(timezone.utc).isoformat(),"source":f"https://api-web.nhle.com/v1/gamecenter/{gid}/landing"}
    archive("results",record,root)
    assert read("results",gid,root)==record
    print("Verified result",gid,h,a)
