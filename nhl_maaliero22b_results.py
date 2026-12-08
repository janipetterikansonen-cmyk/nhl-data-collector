import hashlib,json
from pathlib import Path
from datetime import datetime,timezone
from nhl_maaliero22b_archive import archive,read,canonical
from nhl_maaliero22b_official import verify_result
from nhl_general_results import get,regulation,utc
root=Path("data/maaliero22b")
for p in sorted((root/"receipts").glob("*.json")):
    gid=int(p.stem)
    lock=read("locks",gid,root)
    receipt=json.loads(p.read_text())
    assert receipt["nhl_game_id"]==gid
    assert hashlib.sha256((root/"locks"/p.name).read_bytes()).hexdigest()==receipt["file_sha256"]
    assert utc(receipt["server_observed_utc"])<utc(lock["official_start_utc"])
    if (root/"results"/p.name).exists():
        read("results",gid,root)
        continue
    if datetime.now(timezone.utc)<utc(lock["official_start_utc"]):
        print("Pending start:",gid)
        continue
    d=get(f"/gamecenter/{gid}/landing")
    if d["gameState"]!="OFF":
        print("Pending official result:",gid)
        continue
    h,a,periods=regulation(d)
    source_hash=hashlib.sha256(json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
    record={"status":"verified","official_payload":d,"source_sha256":source_hash,"home_60":h,"away_60":a,"source":f"https://api-web.nhle.com/v1/gamecenter/{gid}/landing","checked_at_utc":datetime.now(timezone.utc).isoformat()}
    verified=verify_result(lock,record)
    verified.update(official_payload=d,lock_sha256=hashlib.sha256(canonical(lock)).hexdigest())
    archive("results",verified,root)
    print("Verified regulation result:",gid,h,a)
