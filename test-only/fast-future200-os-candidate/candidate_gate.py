"""Research-only runtime comparison gate. Never changes or relaxes original gate."""
import pathlib,json,hashlib,sys
NAMES={"architecture","dpkg.tsv","os-release","python-version","r-system","r-version","runner-image","runtime.sha256"}
def sha(b):return hashlib.sha256(b).hexdigest()
def req(x,m):
    if not x:raise ValueError(m)
def manifest(p):
    rows=[line.split("  ") for line in p.read_text().splitlines()]
    req(len(rows)==8 and {r[1] for r in rows}==NAMES and all(len(r[0])==64 for r in rows),"manifest")
    return dict((n,h) for h,n in rows)
def gate(old,candidate,observed):
    o,c=manifest(old),manifest(candidate)
    req({n for n in NAMES if o[n]!=c[n]}=={"dpkg.tsv"},"candidate differs beyond package inventory")
    r=json.loads((observed/"verification.json").read_bytes())
    req(r["status"]=="HOLD" and {n for n,v in r["checks"].items() if not v["match"]}=={"dpkg.tsv"},"original gate must remain HOLD")
    req(r["baseline_sha256"]==sha(old.read_bytes()),"original baseline digest")
    req(all(r["checks"][n]["expected"]==o[n] and r["checks"][n]["observed"]==c[n] for n in NAMES),"receipt not exact candidate")
    req(all(sha((observed/n).read_bytes())==c[n] for n in NAMES),"candidate bytes differ")
    return {"scope":"TEST_ONLY_FROZEN_INPUT_ONLY","original_gate":"HOLD","candidate_profile":"AWS_UNAPPROVED","candidate_exact_match":True,"production_approved":False,"live_source_fetch_allowed":False,"old_manifest_sha256":sha(old.read_bytes()),"candidate_manifest_sha256":sha(candidate.read_bytes())}
if __name__=="__main__":
    p=pathlib.Path
    report=gate(*(p(x) for x in sys.argv[1:4]));p("candidate-gate.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n");print(report)
