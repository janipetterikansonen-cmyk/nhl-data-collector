"""Disabled production archive candidate. Caller must hold shared lock."""
import subprocess
from pathlib import Path
import hashlib

def persist_candidate(directory, files, approved=False):
    if approved is not True:
        return False
    root=Path(directory).resolve()
    ref="refs/heads/football-oddspapi-pilot"
    def git(*args):
        return subprocess.run(["git",*args],cwd=root,check=True,capture_output=True,timeout=60).stdout
    paths=[]
    hashes={}
    for file in files:
        p=Path(file)
        if p.is_absolute() or ".." in p.parts or not p.as_posix().startswith("data/football/archive/"):
            raise ValueError("invalid_archive_path")
        target=root/p
        if target.resolve()!=target or not target.is_file():
            raise ValueError("invalid_archive_file")
        paths.append(p.as_posix())
        hashes[p.as_posix()]=hashlib.sha256(target.read_bytes()).digest()
    if not paths or len(set(paths))!=len(paths):
        raise ValueError("invalid_archive_manifest")
    if git("symbolic-ref","HEAD").decode().strip()!=ref:
        raise ValueError("wrong_branch")
    git("fetch","origin",ref)
    if git("rev-parse","HEAD")!=git("rev-parse","FETCH_HEAD"):
        raise ValueError("stale_checkout")
    if git("diff","--cached","--name-only"):
        raise ValueError("unexpected_staged_files")
    tracked=set(git("ls-tree","-r","--name-only","-z","HEAD").decode().split("\0"))
    for p,digest in hashes.items():
        if p!="data/football/archive/market.json" and p in tracked:
            if hashlib.sha256(git("show","HEAD:"+p)).digest()!=digest:
                raise ValueError("raw_overwrite_forbidden")
    git("add","--",*paths)
    staged=git("diff","--cached","--name-only","-z").decode().split("\0")
    if any(p and p not in hashes for p in staged):
        raise ValueError("unexpected_staged_files")
    if any(staged):
        git("commit","-m","Persist football odds archive")
        git("push","origin","HEAD:"+ref)
    head=git("rev-parse","HEAD").decode().strip()
    git("fetch","origin",ref)
    if git("rev-parse","FETCH_HEAD").decode().strip()!=head:
        raise RuntimeError("remote_verification_failed")
    for p,digest in hashes.items():
        if hashlib.sha256(git("show",head+":"+p)).digest()!=digest:
            raise RuntimeError("archive_hash_mismatch")
    return True
