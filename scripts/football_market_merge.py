"""Deterministic merge; conflicting observations must never be overwritten."""
import json

def merge(existing, incoming):
    index={}
    added=duplicates=0
    for phase,rows in (("existing",existing),("incoming",incoming)):
        for row in rows:
            key=row["snapshot_id"]
            canonical=json.dumps(row,sort_keys=True,allow_nan=False)
            if key in index:
                if index[key]!=canonical:
                    raise ValueError("conflicting_snapshot:"+key)
                if phase=="incoming":
                    duplicates+=1
            else:
                index[key]=canonical
                if phase=="incoming":
                    added+=1
    return {"rows":[json.loads(index[k]) for k in sorted(index)],"added":added,"duplicates":duplicates}
