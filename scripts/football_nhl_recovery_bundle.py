"""Create run-scoped NHL recovery copy without network access."""
import hashlib
import json
import re
from pathlib import Path

def bundle(directory,destination,run_id,attempt):
    if not all(isinstance(v,str) and re.fullmatch(r"[0-9]+",v) for v in (run_id,attempt)):
        raise ValueError("invalid_identity")
    root=Path(directory).resolve()
    dest=Path(destination).resolve()
    data=root/"data"
    if data.resolve()!=data:
        raise ValueError("unsafe_data_directory")
    pattern=rf"NHL_(raw|report)_[0-9]{{8}}_[0-9]{{6}}_{run_id}_{attempt}\.json"
    manifest={}
    dest.mkdir(parents=True,exist_ok=False)
    for p in sorted(data.glob("NHL_*.json")):
        if not re.fullmatch(pattern,p.name):
            continue
        if p.resolve()!=p or not p.is_file():
            raise ValueError("unsafe_source")
        payload=p.read_bytes()
        target=dest/"data"/p.name
        target.parent.mkdir(exist_ok=True)
        with target.open("xb") as f:
            f.write(payload)
        if target.read_bytes()!=payload:
            raise RuntimeError("backup_readback_failed")
        manifest["data/"+p.name]=hashlib.sha256(payload).hexdigest()
    result={"run_id":run_id,"attempt":attempt,"status":"incomplete_unverified","files":manifest}
    with (dest/"manifest.json").open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2)
    return result
