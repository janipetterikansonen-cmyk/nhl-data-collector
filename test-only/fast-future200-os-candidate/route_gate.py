"""Fail-closed routing for isolated research. Azure existing exact gate or AWS frozen only."""
import pathlib,json,sys
from candidate_gate import gate,manifest,sha,NAMES,req
def choose(old,candidate,observed):
    r=json.loads((observed/"verification.json").read_bytes());o=manifest(old)
    req(r["baseline_sha256"]==sha(old.read_bytes()),"original baseline digest")
    if r["status"]=="PASS":
        req(set(r["checks"])==NAMES and all(r["checks"][n]["match"] and r["checks"][n]["expected"]==o[n] and r["checks"][n]["observed"]==o[n] and sha((observed/n).read_bytes())==o[n] for n in NAMES),"original profile not exactly verified")
        return {"route":"ORIGINAL_SOURCE19_TEST_ONLY","scope":"TEST_ONLY","production_approved":False,"real_locks":0,"original_gate":"PASS"}
    candidate_result=gate(old,candidate,observed)
    return dict(candidate_result,route="AWS_FROZEN_ONLY")
if __name__=="__main__":
    p=pathlib.Path
    try:r=choose(*(p(x) for x in sys.argv[1:4]))
    except (ValueError,KeyError,OSError) as exc:r={"route":"HOLD","reason":str(exc),"production_approved":False}
    p("route-receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
    print(json.dumps(r))
    with p(__import__("os").environ["GITHUB_OUTPUT"]).open("a") as f:f.write("route="+r["route"]+"\n")
    sys.exit(2 if r["route"]=="HOLD" else 0)
