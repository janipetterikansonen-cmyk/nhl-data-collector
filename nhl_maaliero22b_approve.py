import json
from pathlib import Path
from nhl_maaliero22b_audit import audit
from nhl_maaliero22b_odds_audit import audit_odds
from nhl_maaliero22b_xg_audit import audit as audit_xg
from nhl_maaliero22b_matrix_audit import audit as audit_matrix
def candidates(root):
    root=Path(root)
    rows,errors=audit(root)
    odds=audit_odds(root.parent)
    xg=audit_xg(root)
    matrix=audit_matrix(root)
    ids=set(odds["odds_passed"]) & set(xg["xg_passed"]) & set(matrix["matrix_passed"])
    return {"candidate_ids":[r["id"] for r in rows if r["id"] in ids],"integrity_errors":errors,"odds_errors":odds["errors"],"xg_errors":xg["errors"],"matrix_errors":matrix["errors"],"missing_xg":xg["missing_evidence"],"approval_written":False}
def approval_preview(root):
    root=Path(root)
    report=candidates(root)
    rows,_=audit(root)
    ids=set(report["candidate_ids"])
    return {str(r["id"]):{"lock_sha256":r["lock_sha256"],"result_sha256":r["result_sha256"],"raw_inputs_verified":True} for r in rows if r["id"] in ids}
def persist(root,proposed):
    root=Path(root)
    p=root/"audit"/"independent_approvals.json"
    old=json.loads(p.read_text()) if p.exists() else {}
    for gid,entry in proposed.items():
        if gid in old and old[gid]!=entry: raise ValueError("Existing approval differs: "+gid)
    merged={**old,**proposed}
    if merged==old: return 0
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(".tmp")
    with tmp.open("x") as f: json.dump(merged,f,sort_keys=True,indent=2)
    tmp.replace(p)
    return len(merged)-len(old)
if __name__=="__main__":
    root="data/maaliero22b"
    report=candidates(root)
    report["proposed_approvals"]=approval_preview(root)
    import sys
    if "--write" in sys.argv:
        report["new_approvals"]=persist(root,report["proposed_approvals"])
        report["approval_written"]=bool(report["new_approvals"])
    print(json.dumps(report,indent=2))
