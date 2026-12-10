"""Offline transformation of archived snapshots into deduplicated market rows."""
import hashlib
import json
from football_market_rows import market_rows

def transform(payload, metadata, tournaments):
    digest=hashlib.sha256(payload).hexdigest()
    if digest!=metadata["sha256"]:
        raise ValueError("checksum_mismatch")
    fixtures=json.loads(payload)
    if not isinstance(fixtures,list):
        raise ValueError("invalid_payload")
    rows={}
    rejected=0
    seen=set()
    for fixture in fixtures:
        try:
            fid=str(fixture["fixtureId"])
            if fid in seen:
                raise ValueError("duplicate_fixture")
            seen.add(fid)
            for row in market_rows(fixture,metadata["received_at"],digest,tournaments):
                rows[row["snapshot_id"]]=row
        except (KeyError,TypeError,ValueError,AttributeError):
            rejected+=1
    return {"rows":list(rows.values()),"rejected_fixtures":rejected}
