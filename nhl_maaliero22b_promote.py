"""Promote only fresh staged locks; production activation remains separate."""
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from nhl_maaliero22b_archive import archive, read
from nhl_maaliero22b_inputs import dt
import sys
stage=Path(sys.argv[1])
root=Path("data/maaliero22b")
original=json.loads((root/"imports/Maaliero22B_lukitus_20261130.json").read_text())
seen={g["nhl_game_id"] for g in original["games"]}
seen.update(int(p.stem) for p in (root/"locks").glob("*.json"))
for p in sorted((stage/"locks").glob("*.json")):
    gid=int(p.stem)
    if gid in seen or len(seen)>=200:
        continue
    r=read("locks",gid,stage)
    now=datetime.now(timezone.utc)
    if not r.get("staging_only") or not dt(r["locked_utc"])<=now:
        raise ValueError("Invalid staging record")
    if now-dt(r["locked_utc"])>timedelta(minutes=5):
        continue
    if min(dt(r["official_start_utc"]),dt(r["start_utc"]))-now<timedelta(minutes=15):
        continue
    r["staging_only"]=False
    r["promotion_utc"]=now.isoformat()
    archive("locks",r,root)
    assert read("locks",gid,root)==r
    seen.add(gid)
    print("Promoted pending remote commit:",gid)
