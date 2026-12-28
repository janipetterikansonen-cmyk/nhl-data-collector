"""Save a batch receipt without promoting or replacing anything. Verify all success files again."""
import pathlib,json,sys,os
from campaign import sha,canon,req,manifest,PIN
from verify_game import verify
from sidecar import write_exclusive
P=pathlib.Path
def run(batch,root):
    m=manifest();ids=m["batches"][batch-1]
    attempts=json.loads((root/"batch-attempts.json").read_bytes())
    req(attempts["scope"]=="TEST_ONLY" and attempts["batch"]==batch and attempts["planned"]==ids and attempts["production_approved"] is False,"batch attempts")
    records=attempts["results"];req([x["id"] for x in records]==ids[:len(records)],"batch target order")
    accepted=[]
    for r in records:
        if r["status"]!="VERIFIED_RESEARCH":break
        dr=root/str(r["id"]);side,out=verify(dr)
        req((dr/"official-id-provenance.json").read_bytes()==canon(side),"sidecar byte readback")
        req((dr/"snapshot-verification.json").read_bytes()==canon(out),"snapshot byte readback")
        accepted.append(out)
    req(len(accepted)==len(records)==len(ids),"batch incomplete")
    write_exclusive(root/"batch-verified.json",{"scope":"TEST_ONLY","production_approved":False,"status":"BATCH_VERIFIED","batch":batch,"manifest_sha256":PIN,"run_id":os.environ["GITHUB_RUN_ID"],"head_sha":os.environ["GITHUB_SHA"],"ids":ids,"verified":len(accepted),"records":accepted,"real_locks":0})
    print("BATCH",batch,"PASS",len(accepted))
if __name__=="__main__":run(int(sys.argv[1]),P(sys.argv[2]))
