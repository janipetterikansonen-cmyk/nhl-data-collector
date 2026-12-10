"""Local atomic research archive update; caller must hold shared lock."""
import json
import os
import tempfile
from pathlib import Path
from football_market_merge import merge

def store(path, incoming):
    path=Path(path)
    existing=json.loads(path.read_text()) if path.exists() else []
    if not isinstance(existing,list):
        raise ValueError("invalid_archive")
    result=merge(existing,incoming)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".market-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(result["rows"],f,sort_keys=True,allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return result
