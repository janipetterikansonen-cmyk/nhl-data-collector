"""Stop only on independently approved, integrity-checked unique games."""
import json
from pathlib import Path
from nhl_maaliero22b_audit import audit, dt
from nhl_maaliero22b_legacy_audit import audit_legacy
def reached(ids): return len(set(ids))>=200
def approved(root):
    root=Path(root)
    rows,errors=audit(root)
    rows += audit_legacy(root)
    if len({r['id'] for r in rows}) != len(rows): raise ValueError('Duplicate legacy/live ID')
    rows.sort(key=lambda r:(dt(r['start']),r['id']))
    p=root/"audit"/"independent_approvals.json"
    approvals=json.loads(p.read_text()) if p.exists() else {}
    return [r for r in rows if approvals.get(str(r["id"]))=={"lock_sha256":r["lock_sha256"],"result_sha256":r["result_sha256"],"raw_inputs_verified":True}],errors
if __name__=="__main__":
    rows,errors=approved("data/maaliero22b")
    print(json.dumps({"approved":len(rows),"stop":reached(r["id"] for r in rows),"errors":errors}))
