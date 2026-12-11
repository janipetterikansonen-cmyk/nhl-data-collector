import json
import subprocess
from pathlib import Path
from football_quota_ledger import reserve, validate

BRANCH = "football-oddspapi-pilot"
LEDGER = "data/football/quota-ledger.json"

def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()

def persist_reservation(start, run_id, now, expected_total):
    if git("status","--porcelain"):
        raise RuntimeError("dirty_checkout")
    git("fetch","origin",BRANCH)
    base = git("rev-parse","FETCH_HEAD")
    if git("rev-parse","HEAD") != base:
        raise RuntimeError("stale_checkout")
    path = Path(LEDGER)
    ledger = json.loads(path.read_text())
    total, _ = validate(ledger,start)
    if total != expected_total:
        raise RuntimeError("ledger_changed")
    updated = reserve(ledger,start,run_id,now)
    path.write_text(json.dumps(updated,indent=2)+"\n")
    git("add","--",LEDGER)
    git("-c","user.name=Football Quota Guard","-c","user.email=football-quota@users.noreply.github.com",
        "commit","-m","Reserve football quota "+run_id,"--",LEDGER)
    commit = git("rev-parse","HEAD")
    # Normal fast-forward push rejects competing writes; never force or retry.
    git("push","origin","HEAD:refs/heads/"+BRANCH)
    remote = git("ls-remote","--exit-code","origin","refs/heads/"+BRANCH).split()[0]
    if remote != commit:
        raise RuntimeError("reservation_not_verified")
    git("fetch","origin",BRANCH)
    if git("rev-parse","FETCH_HEAD") != commit:
        raise RuntimeError("reservation_readback_head_changed")
    if json.loads(git("show",commit+":"+LEDGER)) != updated:
        raise RuntimeError("reservation_readback_mismatch")
    return commit
