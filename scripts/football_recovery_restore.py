"""Validate recovery bundle before restoring run-scoped files locally."""
import hashlib
import json
import re
from pathlib import Path

def restore(bundle_dir, directory):
    source=Path(bundle_dir).resolve()
    root=Path(directory).resolve()
    m=json.loads((source/"manifest.json").read_text())
    run=m["run_id"]
    if not isinstance(run,str) or not re.fullmatch(r"[0-9]+-[0-9]+",run):
        raise ValueError("invalid_run_id")
    allowed={f"data/football/archive/{run}/{g}/{n}" for g in ("1","2") for n in ("response.json","metadata.json")}
    if m["status"]!="incomplete_unverified" or not isinstance(m["files"],dict) or not m["files"] or not set(m["files"])<=allowed:
        raise ValueError("invalid_manifest")
    pending=[]
    for name,digest in m["files"].items():
        p=source/name
        target=root/name
        if p.resolve()!=p or target.resolve()!=target:
            raise ValueError("unsafe_path")
        data=p.read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError("hash_mismatch")
        if target.exists() and target.read_bytes()!=data:
            raise ValueError("overwrite_forbidden")
        pending.append((target,data))
    for target,data in pending:
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():
            with target.open("xb") as f:
                f.write(data)
        if target.read_bytes()!=data:
            raise ValueError("restore_unverified")
    return sorted(m["files"])
