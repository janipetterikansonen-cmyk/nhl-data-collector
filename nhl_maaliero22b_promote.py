"""Promote only fresh staged locks; production activation remains separate."""
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from nhl_maaliero22b_archive import archive, read
from nhl_maaliero22b_inputs import dt
from nhl_maaliero22b_stop import approved, reached
import sys

def promote(stage, root=Path("data/maaliero22b")):
    """Stop only on audited approvals; never use the archive count as the target."""
    stage,root=Path(stage),Path(root)
    rows,errors=approved(root)
    if errors:
        raise ValueError("Archive audit errors")
    if reached(r["id"] for r in rows):
        print("Approved research target reached; no new locks")
        return
    original=json.loads((root/"imports/Maaliero22B_lukitus_20261130.json").read_text())
    seen={g["nhl_game_id"] for g in original["games"]}
    seen.update(int(p.stem) for p in (root/"locks").glob("*.json"))
    for p in sorted((stage/"locks").glob("*.json")):
        gid=int(p.stem)
        if gid in seen:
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

if __name__=="__main__":
    promote(sys.argv[1])
