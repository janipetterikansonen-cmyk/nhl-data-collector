"""Disabled NHL storage candidate, tested separately from live main."""
import hashlib
import re
import subprocess
from pathlib import Path

def persist_nhl(directory, files, run_id, attempt, approved=False, target_branch='football-oddspapi-pilot'):
    if approved is not True:
        return False
    root=Path(directory).resolve()
    if target_branch not in ("football-oddspapi-pilot","main"):
        raise ValueError("invalid_target_branch")
    ref="refs/heads/"+target_branch
    def git(*args):
        return subprocess.run(["git",*args],cwd=root,check=True,capture_output=True,timeout=60).stdout
    if not all(re.fullmatch(r"[0-9]+",v) for v in (run_id,attempt)):
        raise ValueError("invalid_identity")
    pattern=rf"data/NHL_(raw|report)_[0-9]{{8}}_[0-9]{{6}}_{run_id}_{attempt}\.json"
    manifest={}
    kinds=[]
    for name in files:
        match=re.fullmatch(pattern,name)
        p=root/name
        if not match or p.resolve()!=p or not p.is_file() or name in manifest:
            raise ValueError("invalid_manifest")
        manifest[name]=hashlib.sha256(p.read_bytes()).digest()
        kinds.append(match.group(1))
    if sorted(kinds) not in (["report"],["raw","report"]):
        raise ValueError("invalid_manifest")
    if git("symbolic-ref","HEAD").decode().strip()!=ref:
        raise ValueError("wrong_branch")
    git("fetch","origin",ref)
    if git("rev-parse","HEAD")!=git("rev-parse","FETCH_HEAD") or git("diff","--cached","--name-only"):
        raise ValueError("unsafe_checkout")
    for name,digest in manifest.items():
        existing=subprocess.run(["git","show","HEAD:"+name],cwd=root,capture_output=True,timeout=60)
        if existing.returncode==0 and hashlib.sha256(existing.stdout).digest()!=digest:
            raise ValueError("archive_overwrite")
    git("add","--",*manifest)
    staged=git("diff","--cached","--name-only","-z").decode().split("\0")
    if any(p and p not in manifest for p in staged):
        raise ValueError("unexpected_staged_files")
    if any(staged):
        git("commit","-m","Persist NHL collection candidate")
        git("push","origin","HEAD:"+ref)
    head=git("rev-parse","HEAD").decode().strip()
    git("fetch","origin",ref)
    if git("rev-parse","FETCH_HEAD").decode().strip()!=head:
        raise RuntimeError("remote_verification_failed")
    for name,digest in manifest.items():
        if hashlib.sha256(git("show",head+":"+name)).digest()!=digest:
            raise RuntimeError("archive_hash_mismatch")
    return True
