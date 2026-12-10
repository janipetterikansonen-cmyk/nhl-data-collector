import json
from pathlib import Path
from nhl_maaliero22b_audit import audit
from nhl_maaliero22b_odds_audit import audit_odds
from nhl_maaliero22b_xg_audit import audit as audit_xg
def candidates(root):
    root=Path(root)
    rows,errors=audit(root)
    odds=audit_odds(root.parent)
    xg=audit_xg(root)
    ids=set(odds["odds_passed"]) & set(xg["xg_passed"])
    return {"candidate_ids":[r["id"] for r in rows if r["id"] in ids],"integrity_errors":errors,"odds_errors":odds["errors"],"xg_errors":xg["errors"],"missing_xg":xg["missing_evidence"],"approval_written":False}
if __name__=="__main__": print(json.dumps(candidates("data/maaliero22b"),indent=2))
