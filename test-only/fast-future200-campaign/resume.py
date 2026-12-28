"""Plan/resume the historical TEST_ONLY source campaign from actual pinned predecessor ZIPs."""
from pathlib import Path
import zipfile, tempfile, json, os, sys, collections
HERE=Path(__file__).resolve().parent
OLD=HERE if (HERE/"campaign.py").exists() else HERE.parent/"fast_future200_stage8"
sys.path.insert(0,str(OLD))
from campaign import canon,req,sha,manifest,PIN
from verify_game import verify,common
from sidecar import write_exclusive
HOLD=2026020154
OLD_RUN="52335081002"
OLD_HEAD="b1a474322d53244e2635ab54283c6cdbc74984e5"
PINS=[("18065957739","ee400ddce85f93ba84ff8c1d48482553546c49fb415b1f477e8f8683dc592e15",4144670,383,25),("18067581422","34dd48069cfc5fb14e3a64645e049f233b2e1bacd3156261e4d2e92d2f361eab",3324420,315,20)]
STATUS="VERIFIED_RESEARCH"
def read(p): return json.loads(p.read_bytes())
def old_batch(p,n):
    aid,h,size,count,k=PINS[n-1]
    req(p.stat().st_size==size and sha(p.read_bytes())==h,"old ZIP pin "+aid)
    expected=manifest()["batches"][n-1]
    with zipfile.ZipFile(p) as z, tempfile.TemporaryDirectory() as d:
        names=z.namelist()
        req(z.testzip() is None and len(names)==len(set(names)) and all(not Path(x).is_absolute() and ".." not in Path(x).parts for x in names),"old ZIP safety")
        members={}
        for line in z.read("SHA256SUMS").decode().splitlines():
            h1,x=line.split("  ",1);req(x not in members and sha(z.read(x))==h1,"old member digest "+x);members[x]=h1
        req(len(members)==count and set(members)|{"SHA256SUMS"}=={x for x in names if not x.endswith("/")},"old manifest coverage")
        root=Path(d);z.extractall(root)
        a=read(root/"batch-attempts.json")
        req(a["scope"]=="TEST_ONLY" and a["production_approved"] is False and a["batch"]==n and a["planned"]==expected,"old batch scope")
        r=a["results"];want=[STATUS]*k+([] if n==1 else ["HOLD"])
        req([x["status"] for x in r]==want and [x["id"] for x in r]==expected[:len(want)],"old result statuses")
        req({x.name for x in root.iterdir() if x.is_dir()}==set(map(str,expected[:len(want)])),"old directory coverage")
        records=[]
        for g in expected[:k]:
            dr=root/str(g)
            side,out=verify(dr,scope_run=OLD_RUN,scope_head=OLD_HEAD)
            req((dr/"official-id-provenance.json").read_bytes()==canon(side),"old sidecar bytes")
            req((dr/"snapshot-verification.json").read_bytes()==canon(out),"old verification bytes")
            records.append(out)
        exitcode=read(root/"batch-result-shell.json")["exit_code"]
        if n==1:
            q=read(root/"batch-verified.json")
            req(exitcode==0 and q["status"]=="BATCH_VERIFIED" and q["ids"]==expected and q["records"]==records and q["run_id"]==OLD_RUN and q["head_sha"]==OLD_HEAD,"old fully verified ledger")
        else:
            req(exitcode!=0 and not (root/"batch-verified.json").exists() and expected[k]==HOLD,"old fail closed")
            dr=root/str(HOLD);raw=(dr/"fast-shift-source.json").read_bytes()
            r=read(dr/"fast-shift-source-http.json")
            req(raw==b'{"data":[],"total":0}' and sha(raw)=="93fd5b4feec7a9fd7bd879aabf27c59c8638cfeb001d4a78c2fc033d5b813868","old HOLD cause")
            common(r,raw,f"https://api.nhle.com/stats/rest/en/shiftcharts?cayenneExp=gameId={HOLD}")
            req(not (dr/"snapshot-verification.json").exists() and read(dr/"error.json")["status"]=="HOLD","old hold not promoted")
        return {"artifact_id":aid,"sha256":h,"bytes":size,"members":count,"verified":k,"records":records,"scope":"TEST_ONLY"}
def partition(records):
    m=manifest();full=[i for b in m["batches"] for i in b];old=[r["id"] for p in records for r in p["records"]]
    req(len(old)==len(set(old))==45 and old==full[:45] and full[45]==HOLD,"predecessor exact ordered ID prefix")
    remain=full[45:];req(len(remain)==429 and len(set(remain))==429 and not set(old)&set(remain),"remainder partition")
    batches=[[HOLD]]+[remain[i:i+25] for i in range(1,len(remain),25)]
    req([len(b) for b in batches]==[1]+[25]*17+[3],"resume batch sizing")
    req([i for b in batches for i in b]==remain,"resume coverage")
    req(sum(len(m["targets"][str(i)]["windows"]) for i in old)==65,"prior window coverage")
    return m,old,batches
def prepare(one,two,out,expanded):
    records=[old_batch(one,1),old_batch(two,2)]
    m,old,batches=partition(records)
    plan={"schema":"FAST_SOURCE_RESUME_V1","scope":"TEST_ONLY","production_approved":False,"real_locks":0,"odds_credit_use":0,"prior_run":OLD_RUN,"prior_head":OLD_HEAD,"manifest_sha256":PIN,"already_verified":old,"verified_prior_count":45,"hold_first":HOLD,"hold_requires_full_verification_and_artifact_readback":True,"no_automatic_retry":True,"remaining":429,"unattempted":428,"concurrency":1,"max_batch":25,"batches":batches,"prior_artifacts":records}
    write_exclusive(out,plan)
    m["batches"]=batches
    write_exclusive(expanded,m)
    print("PRIOR 45/45 byte verified; ONLY 429 remaining; first singleton HOLD; 428 gated.")
def get_plan(path):
    plan=read(path);m,old,bs=partition(plan["prior_artifacts"])
    req(plan["already_verified"]==old and plan["batches"]==bs and plan["hold_first"]==HOLD and plan["manifest_sha256"]==PIN and plan["production_approved"] is False and plan["scope"]=="TEST_ONLY","resume plan mismatch")
    req(sha(path.read_bytes())==sha(canon(plan)),"plan canonical")
    for p,pin in zip(plan["prior_artifacts"],PINS):
        aid,h,size,count,k=pin
        req((p["artifact_id"],p["sha256"],p["bytes"],p["members"],p["verified"])==(aid,h,size,count,k),"plan artifact pins")
    return plan
def gate(n,planpath,expanded,root,readbacks):
    plan=get_plan(planpath);m=manifest();m["batches"]=plan["batches"];req(expanded.read_bytes()==canon(m),"expanded exact plan mismatch")
    req(1<=n<=19,"batch range")
    if n==1:
        req(read(readbacks/"pilot.json")["byte_exact"] is True,"pinned pilot readback")
        req(plan["batches"][0]==[HOLD],"single HOLD only")
    else:
        for i in ([1] if n==2 else [1,n-1]):
            b=plan["batches"][i-1];label=f"batch-{i:02}";r=read(root/label/"batch-verified.json");rb=read(readbacks/(label+".json"))
            req(r["ids"]==b and r["verified"]==len(b) and r["status"]=="BATCH_VERIFIED" and r["production_approved"] is False and r["resume_plan_sha256"]==sha(planpath.read_bytes()) and r["run_id"]==os.environ["GITHUB_RUN_ID"] and r["head_sha"]==os.environ["GITHUB_SHA"] and rb["byte_exact"] is True,"prior batch/HOLD gate")
    print("GATE PASS",n,plan["batches"][n-1])
def finalize(n,root,planpath):
    plan=get_plan(planpath);ids=plan["batches"][n-1];a=read(root/"batch-attempts.json")
    req(a["scope"]=="TEST_ONLY" and a["production_approved"] is False and a["batch"]==n and a["planned"]==ids,"resume batch attempts")
    r=a["results"];req([x["id"] for x in r]==ids and all(x["status"]==STATUS for x in r),"resume batch complete")
    records=[]
    for g in ids:
        dr=root/str(g);side,out=verify(dr)
        req((dr/"official-id-provenance.json").read_bytes()==canon(side) and (dr/"snapshot-verification.json").read_bytes()==canon(out),"resume byte readback")
        records.append(out)
    write_exclusive(root/"batch-verified.json",{"scope":"TEST_ONLY","production_approved":False,"status":"BATCH_VERIFIED","batch":n,"manifest_sha256":PIN,"resume_plan_sha256":sha(planpath.read_bytes()),"run_id":os.environ["GITHUB_RUN_ID"],"head_sha":os.environ["GITHUB_SHA"],"ids":ids,"verified":len(records),"records":records,"real_locks":0})
def final(planpath,root,readbacks,out):
    plan=get_plan(planpath);ids=list(plan["already_verified"]);batches=[]
    for i,b in enumerate(plan["batches"],1):
        label=f"batch-{i:02}";r=read(root/label/"batch-verified.json");rb=read(readbacks/(label+".json"))
        req(r["status"]=="BATCH_VERIFIED" and r["production_approved"] is False and r["ids"]==b and r["verified"]==len(b) and r["real_locks"]==0 and r["resume_plan_sha256"]==sha(planpath.read_bytes()) and r["run_id"]==os.environ["GITHUB_RUN_ID"] and r["head_sha"]==os.environ["GITHUB_SHA"] and rb["byte_exact"] is True,"resume final gate")
        ids.extend(b);batches.append(dict(batch=i,ids=b,readback=rb))
    m=manifest();req(ids==[i for b in m["batches"] for i in b] and len(set(ids))==474,"full campaign coverage")
    counts=collections.Counter(w for g in ids+m["pilot_ids"] for w in m["targets"][str(g)]["windows"])
    req(sum(counts.values())==960 and len(counts)==32 and all(n==30 for n in counts.values()),"full window coverage")
    out.mkdir(parents=True,exist_ok=False)
    write_exclusive(out/"campaign-final.json",{"status":"RESEARCH_SOURCE_CAMPAIGN_COMPLETE","scope":"TEST_ONLY","production_approved":False,"real_locks":0,"odds_credit_use":0,"manifest_sha256":PIN,"resume_plan_sha256":sha(planpath.read_bytes()),"prior_verified":45,"new_verified":429,"uniform_new_source_receipts":474,"legacy_research_identity":19,"strict_legacy_raw_pass":17,"strict_legacy_raw_hold":2,"all_window_count":960,"team_windows":dict(counts),"previous_artifacts":plan["prior_artifacts"],"batches":batches})
if __name__=="__main__":
    c=sys.argv[1];a=sys.argv[2:]
    if c=="prepare":prepare(*map(Path,a))
    elif c=="gate":gate(int(a[0]),*map(Path,a[1:]))
    elif c=="finalize":finalize(int(a[0]),*map(Path,a[1:]))
    elif c=="final":final(*map(Path,a))
    else:raise SystemExit("unknown command")
