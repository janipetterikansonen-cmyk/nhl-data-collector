"""Offline snapshot archive primitive; not connected to live collection."""
import hashlib
import json
import re
from pathlib import Path
from datetime import datetime

def save_snapshot(root, run_id, group, received_at, payload):
    if not re.fullmatch(r"[0-9]+-[0-9]+",run_id) or group not in (1,2):
        raise ValueError("invalid_snapshot_identity")
    if datetime.fromisoformat(received_at).tzinfo is None:
        raise ValueError("missing_timezone")
    if not isinstance(payload,bytes):
        raise TypeError("raw_bytes_required")
    json.loads(payload)
    digest=hashlib.sha256(payload).hexdigest()
    folder=Path(root)/run_id/str(group)
    folder.mkdir(parents=True,exist_ok=True)
    raw=folder/"response.json"
    with raw.open("xb") as f:
        f.write(payload)
    metadata={"sha256":digest,"received_at":received_at,"run_id":run_id,"group":group,"price_type":"observed_snapshot","bookmaker":"pinnacle"}
    with (folder/"metadata.json").open("x") as f:
        json.dump(metadata,f,indent=2)
    return metadata
