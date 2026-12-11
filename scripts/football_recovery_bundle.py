"""Offline recovery bundle: only run-scoped raw files and metadata."""
import hashlib
import json
import re
from pathlib import Path

def bundle(directory, destination, run_id):
    if not re.fullmatch(r"[0-9]+-[0-9]+",run_id):
        raise ValueError("invalid_run_id")
    root=Path(directory).resolve()
    dest=Path(destination).resolve()
    dest.mkdir(parents=True,exist_ok=False)
    manifest={}
    for group in ("1","2"):
        for name in ("response.json","metadata.json"):
            relative=Path("data/football/archive")/run_id/group/name
            p=root/relative
            if not p.exists():
                continue
            if p.resolve()!=p or not p.is_file():
                raise ValueError("unsafe_source")
            data=p.read_bytes()
            target=dest/relative
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open("xb") as f:
                f.write(data)
            manifest[relative.as_posix()]=hashlib.sha256(data).hexdigest()
    (dest/"manifest.json").write_text(json.dumps({"run_id":run_id,"files":manifest,"status":"incomplete_unverified"},sort_keys=True))
    return manifest
