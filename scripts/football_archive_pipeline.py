"""Offline archive pipeline. Caller must hold lock and persist resulting files."""
import json
from pathlib import Path
from football_market_archive import transform
from football_market_store import store

def process(root, destination, groups):
    rows=[]
    rejected=0
    for folder, tournaments in groups:
        path=Path(root)/folder
        metadata=json.loads((path/"metadata.json").read_text())
        result=transform((path/"response.json").read_bytes(),metadata,tournaments)
        rows.extend(result["rows"])
        rejected+=result["rejected_fixtures"]
    result=store(destination,rows)
    return {"added":result["added"],"duplicates":result["duplicates"],"total":len(result["rows"]),"rejected_fixtures":rejected}
