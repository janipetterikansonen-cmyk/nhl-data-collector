"""Production-branch-only CAS writer, proposed for future reviewed activation."""
import json
import subprocess
from pathlib import Path
from football_regular_admission import ledger_state

BRANCH = "refs/heads/football-oddspapi-pilot"
LEDGER = "data/football/quota-ledger.json"

def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True,
                          text=True, timeout=60).stdout.strip()

def read_verified_ledger():
    if git("symbolic-ref", "HEAD") != BRANCH:
        raise RuntimeError("wrong_branch")
    git("fetch", "--no-tags", "origin", BRANCH)
    head = git("rev-parse", "HEAD")
    if git("rev-parse", "FETCH_HEAD") != head:
        raise RuntimeError("stale_checkout")
    contents = json.loads(git("show", head+":"+LEDGER))
    if json.loads(Path(LEDGER).read_text()) != contents:
        raise RuntimeError("local_ledger_changed")
    return contents

def persist_regular(expected, proposal, policy):
    """No force, no retry, no refund. A stale/conflicting checkout cannot write."""
    if git("status", "--porcelain"):
        raise RuntimeError("dirty_checkout")
    if read_verified_ledger() != expected:
        raise RuntimeError("ledger_changed")
    old_total, *_ = ledger_state(expected, policy)
    new_total, *_ = ledger_state(proposal, policy)
    if (new_total != old_total+2 or proposal["reservations"][:-1] != expected["reservations"]
            or any(proposal.get(k) != expected.get(k) for k in expected
                   if k not in ("reservations", "account_floor"))
            or set(proposal) != set(expected)):
        raise ValueError("invalid_reservation_delta")
    Path(LEDGER).write_text(json.dumps(proposal, indent=2)+"\n")
    git("add", "--", LEDGER)
    git("-c", "user.name=Football Quota Guard", "-c",
        "user.email=football-quota@users.noreply.github.com",
        "commit", "-m", "Reserve regular football quota "+proposal["reservations"][-1]["run_id"],
        "--", LEDGER)
    head = git("rev-parse", "HEAD")
    git("push", "origin", "HEAD:"+BRANCH)
    if git("ls-remote", "--exit-code", "origin", BRANCH).split()[0] != head:
        raise RuntimeError("reservation_not_verified")
    if read_verified_ledger() != proposal:
        raise RuntimeError("reservation_readback_mismatch")
    return True
