"""Test-only archive persistence to an isolated Git branch."""
import subprocess
from pathlib import Path

REF="refs/heads/football-archive-storage-test"

def persist(directory):
    directory=Path(directory)
    def git(*args):
        return subprocess.run(["git",*args],cwd=directory,check=True,capture_output=True,text=True,timeout=60).stdout.strip()
    if git("symbolic-ref","HEAD")!=REF:
        raise ValueError("wrong_branch")
    git("fetch","origin",REF)
    if git("rev-parse","HEAD")!=git("rev-parse","FETCH_HEAD"):
        raise ValueError("stale_checkout")
    git("add","--","data/football/archive-test")
    if git("diff","--cached","--name-only"):
        if any(not p.startswith("data/football/archive-test/") for p in git("diff","--cached","--name-only").splitlines()):
            raise ValueError("unexpected_staged_files")
        git("commit","-m","Persist isolated football archive test")
        git("push","origin","HEAD:"+REF)
    head=git("rev-parse","HEAD")
    if git("ls-remote","origin",REF).split()[0]!=head:
        raise ValueError("remote_verification_failed")
    return head
