"""Verify remote lock persistence and create separate evidence receipts."""
import base64
import hashlib
import json
import os
import subprocess
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from nhl_maaliero22b_archive import read
from nhl_maaliero22b_inputs import dt

root=Path("data/maaliero22b")
repo=os.environ["GITHUB_REPOSITORY"]
sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
paths=subprocess.check_output(["git","diff-tree","--no-commit-id","--name-only","-r",sha],text=True).splitlines()
for name in paths:
    p=Path(name)
    if p.parent!=root/"locks" or p.suffix!=".json":
        continue
    gid=int(p.stem)
    r=read("locks",gid,root)
    response=subprocess.check_output(["gh","api","-i",f"repos/{repo}/contents/{name}?ref={sha}"],text=True)
    headers,body=response.split("\n\n",1)
    observed=parsedate_to_datetime(next(x.split(":",1)[1].strip() for x in headers.splitlines() if x.lower().startswith("date:")))
    remote=base64.b64decode(json.loads(body)["content"])
    assert remote==p.read_bytes()
    assert dt(r["locked_utc"]).timestamp()-1<=observed.timestamp()
    assert observed<min(dt(r["official_start_utc"]),dt(r["start_utc"]))
    receipt={"nhl_game_id":gid,"commit":sha,"server_observed_utc":observed.isoformat(),"file_sha256":hashlib.sha256(remote).hexdigest(),"run_id":os.environ["GITHUB_RUN_ID"]}
    dest=root/"receipts"/p.name
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open("x") as f:
        json.dump(receipt,f,sort_keys=True)
    print("Remote verified:",gid,observed.isoformat())
