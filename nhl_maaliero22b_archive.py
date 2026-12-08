"""Immutable archive helpers; caller must verify inputs before locking."""
import hashlib
import json
import os
from pathlib import Path
from datetime import datetime, timezone
from nhl_maaliero22b_inputs import dt

ROOT = Path("data/maaliero22b")

def canonical(record):
    return json.dumps(record,sort_keys=True,ensure_ascii=False,
                      allow_nan=False,separators=(",",":")).encode("utf-8")

def archive(kind, record, root=ROOT):
    if kind not in ("locks","results"):
        raise ValueError("Invalid archive kind")
    gid = str(record["nhl_game_id"])
    if len(gid)!=10 or not gid.isascii() or not gid.isdigit() or gid[4:6]!="02":
        raise ValueError("Invalid NHL regular season ID")
    if kind=="locks":
        if not dt(record["locked_utc"]) < dt(record["official_start_utc"]):
            raise ValueError("Late lock")
        if dt(record["locked_utc"]) > datetime.now(timezone.utc):
            raise ValueError("Future lock timestamp")
    else:
        lock=read("locks",gid,root)
        if record["lock_sha256"]!=hashlib.sha256(canonical(lock)).hexdigest():
            raise ValueError("Result does not match archived lock")
    payload=canonical(record)
    envelope=canonical({"sha256":hashlib.sha256(payload).hexdigest(),"record":record})
    path=root/kind/(gid+".json")
    path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with path.open("xb") as f:
            f.write(envelope)
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        if path.read_bytes()!=envelope:
            raise ValueError("Existing archive differs; refusing overwrite")
    return path

def read(kind,gid,root=ROOT):
    if kind not in ("locks","results") or not str(gid).isdigit():
        raise ValueError("Invalid archive key")
    data=json.loads((root/kind/(str(gid)+".json")).read_bytes())
    record=data["record"]
    if str(record["nhl_game_id"])!=str(gid):
        raise ValueError("Archive identity mismatch")
    if hashlib.sha256(canonical(record)).hexdigest()!=data["sha256"]:
        raise ValueError("Archive hash mismatch")
    return record
