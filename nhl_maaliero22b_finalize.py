import json
from pathlib import Path
from nhl_maaliero22b_stop import approved
from nhl_maaliero22b_analysis import analyze
def finalize(root):
    root=Path(root)
    rows,errors=approved(root)
    if errors: raise ValueError("Archive audit errors")
    if len(rows)<200: return False
    rows=rows[:200]
    report={"cohort":[{"id":r["id"],"lock_sha256":r["lock_sha256"],"result_sha256":r["result_sha256"]} for r in rows],"analysis":analyze(rows)}
    # Compare JSON-decoded content, including stringified object keys.
    serialized=json.dumps(report,sort_keys=True,indent=2,allow_nan=False)
    p=root/"audit"/"final_200.json"
    if p.exists():
        if json.loads(p.read_text())!=json.loads(serialized): raise ValueError("Final report differs")
        return True
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("x") as f: f.write(serialized)
    return True
if __name__=="__main__": print(json.dumps({"finalized":finalize("data/maaliero22b")}))
