"""Final ledger only if every batch completed and every archive was read back."""
import pathlib,json,sys,collections,os
from campaign import manifest,req,PIN
from sidecar import write_exclusive
P=pathlib.Path
m=manifest();r=P(sys.argv[1]);rb=P(sys.argv[2]);out=P(sys.argv[3])
ids=[];batches=[]
for n,expected in enumerate(m["batches"],1):
    label=f"batch-{n:02}"
    x=json.loads((r/label/"batch-verified.json").read_bytes())
    y=json.loads((rb/(label+".json")).read_bytes())
    req(x["status"]=="BATCH_VERIFIED" and x["production_approved"] is False and x["real_locks"]==0 and x["run_id"]==os.environ["GITHUB_RUN_ID"] and x["head_sha"]==os.environ["GITHUB_SHA"] and x["manifest_sha256"]==PIN and x["ids"]==expected and x["verified"]==len(expected) and y["byte_exact"] is True,"batch final check")
    ids.extend(x["ids"]);batches.append(dict(batch=n,ids=expected,readback=y))
req(len(ids)==len(set(ids))==474,"474 unique")
counts=collections.Counter(w for g in ids for w in m["targets"][str(g)]["windows"])
pilot=collections.Counter(w for g in m["pilot_ids"] for w in m["targets"][str(g)]["windows"])
total=counts+pilot
req(sum(total.values())==960 and len(total)==32 and all(n==30 for n in total.values()),"window coverage")
out.mkdir(parents=True,exist_ok=False)
write_exclusive(out/"campaign-final.json",{"status":"RESEARCH_SOURCE_CAMPAIGN_COMPLETE","scope":"TEST_ONLY","production_approved":False,"real_locks":0,"odds_credit_use":0,"manifest_sha256":PIN,"new_verified":474,"legacy_research_identity":19,"strict_legacy_raw_pass":17,"strict_legacy_raw_hold":2,"uniform_new_source_receipts":474,"legacy_shift_raw_independently_verified":False,"new_window_count":sum(counts.values()),"all_window_count":960,"team_windows":dict(total),"batches":batches})
