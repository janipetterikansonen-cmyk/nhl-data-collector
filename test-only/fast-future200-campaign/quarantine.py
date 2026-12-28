"""Approved one-HOLD quarantine; only 428 previously untouched historical IDs. No production."""
from pathlib import Path
import tempfile,zipfile,os,sys,collections,json
HERE=Path(__file__).resolve().parent
if not (HERE/"resume.py").exists():sys.path.insert(0,str(HERE.parent/"fast_future200_stage9"))
from resume import read,prepare as previous_prepare,partition,PINS,HOLD,OLD_RUN,OLD_HEAD
from campaign import canon,req,sha,manifest,PIN
from sidecar import write_exclusive
from verify_game import common,verify
CANDIDATE_SHA="aecd8b2ff24bfed3d9102b7032ea6b28ba59b064495bd5802e8a52e08e40dca8"
PLAN_SHA="9dcfe7d4f54c40c12936a9d6c0bac7dfbb8b7ad04b795c8be14bb1a0a40d1316"
PREV_PLAN_SHA="8f480dd69a75bb7a103597244e5f158217524cb5f461f6a147d9db63c9e37646"
HOLD_ZIP_SHA="08ab4b01fa8bd494aa957f038ad6602154379e7da42bf54c6ecefd1135be1a78"
EMPTY_SHA="93fd5b4feec7a9fd7bd879aabf27c59c8638cfeb001d4a78c2fc033d5b813868"
APPROVAL={"date":"2026-12-28","user_response":"Hyväksyn","scope":"428 untouched historical snapshots TEST_ONLY; 2026020154 stays HOLD; stop on any new HOLD; no production, schedules or OddsPapi","approved":True}
def validate_candidate(c,records):
    m,old,bs=partition(records);remain=[g for b in bs[1:] for g in b]
    req(c["schema"]=="FAST_SOURCE_QUARANTINE_CANDIDATE_V1" and c["state"]=="PREPARED_NOT_AUTHORIZED" and c["scope"]=="TEST_ONLY" and c["production_approved"] is False,"candidate scope")
    req(c["original_manifest_sha256"]==PIN and c["predecessor_resume_plan_sha256"]==PREV_PLAN_SHA and c["previous_verified"]==old,"candidate predecessor")
    req(c["quarantined_id"]==HOLD and c["quarantined_status"]=="HOLD_UNCHANGED" and c["hold_verified_count"]==0 and c["hold_windows"]==2,"HOLD unchanged")
    req(c["untouched_ids"]==remain and c["batches"]==bs[1:] and len(remain)==len(set(remain))==428 and not set(old)&set(remain) and HOLD not in remain,"only untouched")
    req([len(b) for b in c["batches"]]==[25]*17+[3] and c["max_batch"]==25 and c["concurrency"]==1 and c["stop_on_any_new_hold"] is True and c["strict_unchanged"] is True and c["no_auto_retry"] is True,"guards")
    req(c["max_if_all_untouched_pass"]==473 and c["complete_474_permitted"] is False and c["already_verified_count"]==45 and c["pending_untouched_count"]==428 and c["pending_untouched_windows"]==856 and c["real_locks"]==0 and c["odds_credit_use"]==0,"never claim 474")
    return m,old,bs[1:]
def audit_second_hold(p):
    req(p.stat().st_size==34077 and sha(p.read_bytes())==HOLD_ZIP_SHA,"second hold pin")
    with zipfile.ZipFile(p) as z:
        names=z.namelist();req(z.testzip() is None and len(names)==len(set(names)) and all(not Path(x).is_absolute() and ".." not in Path(x).parts for x in names),"second HOLD ZIP safety")
        members={}
        for line in z.read("SHA256SUMS").decode().splitlines():
            h,n=line.split("  ",1);req(n not in members and sha(z.read(n))==h,"second HOLD member");members[n]=h
        req(len(members)==15 and set(members)|{"SHA256SUMS"}=={n for n in names if not n.endswith("/")},"second HOLD coverage")
        a=json.loads(z.read("batch-attempts.json"));req(a["scope"]=="TEST_ONLY" and a["production_approved"] is False and a["batch"]==1 and a["planned"]==[HOLD] and a["results"]==[{"id":HOLD,"status":"HOLD"}],"second hold attempt")
        req(json.loads(z.read("batch-result-shell.json"))["exit_code"]!=0 and "batch-verified.json" not in names and f"{HOLD}/snapshot-verification.json" not in names,"second HOLD not promoted")
        raw=z.read(f"{HOLD}/fast-shift-source.json");r=json.loads(z.read(f"{HOLD}/fast-shift-source-http.json"))
        req(raw==b'{"data":[],"total":0}' and sha(raw)==EMPTY_SHA,"second empty source")
        common(r,raw,f"https://api.nhle.com/stats/rest/en/shiftcharts?cayenneExp=gameId={HOLD}")
        req(json.loads(z.read(f"{HOLD}/error.json"))["status"]=="HOLD","second HOLD error")
    return {"artifact_id":"18068515770","run_id":"52337720341","sha256":HOLD_ZIP_SHA,"bytes":34077,"members":15,"id":HOLD,"status":"HOLD","http_status":200,"shift_rows":0,"shift_sha256":EMPTY_SHA,"fetched_at":r["fetched_at"]}
def prepare(one,two,hold,candidate,out,expanded):
    req(sha(candidate.read_bytes())==CANDIDATE_SHA,"candidate SHA")
    c=read(candidate)
    with tempfile.TemporaryDirectory() as d:
        rp=Path(d)/"resume.json";ep=Path(d)/"expanded.json"
        previous_prepare(one,two,rp,ep);req(sha(rp.read_bytes())==PREV_PLAN_SHA,"predecessor plan SHA");prior=read(rp)
    m,old,batches=validate_candidate(c,prior["prior_artifacts"])
    second=audit_second_hold(hold)
    q={"schema":"FAST_SOURCE_QUARANTINE_APPROVED_V1","scope":"TEST_ONLY","production_approved":False,"real_locks":0,"odds_credit_use":0,"approval":APPROVAL,"candidate_sha256":CANDIDATE_SHA,"candidate":c,"manifest_sha256":PIN,"already_verified":old,"batches":batches,"prior_artifacts":prior["prior_artifacts"],"second_hold":second,"max_verified":473,"complete_474_permitted":False}
    write_exclusive(out,q)
    m["batches"]=batches;write_exclusive(expanded,m)
    print("APPROVED: 45 preserved; HOLD 2026020154 excluded and unverified; 428 only, 18 batches")
def get_plan(path):
    q=read(path);req(path.read_bytes()==canon(q) and sha(path.read_bytes())==PLAN_SHA,"plan SHA/canonical")
    req(q["schema"]=="FAST_SOURCE_QUARANTINE_APPROVED_V1" and q["scope"]=="TEST_ONLY" and q["production_approved"] is False and q["approval"]==APPROVAL and q["manifest_sha256"]==PIN and q["real_locks"]==q["odds_credit_use"]==0 and q["max_verified"]==473 and q["complete_474_permitted"] is False,"approved scope")
    req(q["candidate_sha256"]==CANDIDATE_SHA and sha(canon(q["candidate"]))==CANDIDATE_SHA,"candidate pin")
    m,old,batches=validate_candidate(q["candidate"],q["prior_artifacts"])
    req(q["already_verified"]==old and q["batches"]==batches,"approved partition")
    for p,pin in zip(q["prior_artifacts"],PINS):
        aid,h,size,count,k=pin;req((p["artifact_id"],p["sha256"],p["bytes"],p["members"],p["verified"])==(aid,h,size,count,k),"predecessor pins")
    s=q["second_hold"];req(s["artifact_id"]=="18068515770" and s["run_id"]=="52337720341" and s["sha256"]==HOLD_ZIP_SHA and s["id"]==HOLD and s["status"]=="HOLD" and s["shift_rows"]==0 and s["shift_sha256"]==EMPTY_SHA,"second HOLD pin")
    return q
def ledger(n,root,planpath,readbacks):
    q=get_plan(planpath);b=q["batches"][n-1];label=f"batch-{n:02}"
    r=read(root/label/"batch-verified.json");rb=read(readbacks/(label+".json"))
    req(r["ids"]==b and r["verified"]==len(b) and r["status"]=="BATCH_VERIFIED" and r["production_approved"] is False and r["real_locks"]==0 and r["quarantine_plan_sha256"]==sha(planpath.read_bytes()) and r["run_id"]==os.environ["GITHUB_RUN_ID"] and r["head_sha"]==os.environ["GITHUB_SHA"] and rb["byte_exact"] is True and rb["production_approved"] is False,"predecessor readback")
    return r,rb
def gate(n,planpath,expanded,root,readbacks):
    q=get_plan(planpath);m=manifest();m["batches"]=q["batches"];req(expanded.read_bytes()==canon(m),"expanded exact plan mismatch")
    req(1<=n<=18,"batch range")
    rb=read(readbacks/"pilot.json");req(rb["byte_exact"] is True and rb["production_approved"] is False,"pinned pilot readback")
    if n>1:ledger(n-1,root,planpath,readbacks)
    print("GATE PASS",n,q["batches"][n-1])
def finalize(n,root,planpath):
    q=get_plan(planpath);ids=q["batches"][n-1];a=read(root/"batch-attempts.json")
    req(a["scope"]=="TEST_ONLY" and a["production_approved"] is False and a["batch"]==n and a["planned"]==ids,"batch attempts")
    r=a["results"];req([x["id"] for x in r]==ids and all(x["status"]=="VERIFIED_RESEARCH" for x in r),"batch incomplete or new HOLD")
    records=[]
    for g in ids:
        dr=root/str(g);side,out=verify(dr)
        req((dr/"official-id-provenance.json").read_bytes()==canon(side) and (dr/"snapshot-verification.json").read_bytes()==canon(out),"snapshot readback")
        records.append(out)
    write_exclusive(root/"batch-verified.json",{"scope":"TEST_ONLY","production_approved":False,"status":"BATCH_VERIFIED","batch":n,"manifest_sha256":PIN,"quarantine_plan_sha256":sha(planpath.read_bytes()),"run_id":os.environ["GITHUB_RUN_ID"],"head_sha":os.environ["GITHUB_SHA"],"ids":ids,"verified":len(records),"records":records,"real_locks":0})
def final(planpath,root,readbacks,out):
    q=get_plan(planpath);ids=list(q["already_verified"]);batches=[]
    for i,b in enumerate(q["batches"],1):
        r,rb=ledger(i,root,planpath,readbacks);ids.extend(b);batches.append(dict(batch=i,ids=b,readback=rb))
    m=manifest();full=[i for b in m["batches"] for i in b];req(ids==[i for i in full if i!=HOLD] and len(set(ids))==473 and HOLD not in ids,"473 only")
    counts=collections.Counter(w for g in ids+m["pilot_ids"] for w in m["targets"][str(g)]["windows"])
    hc=collections.Counter(m["targets"][str(HOLD)]["windows"]);req(sum(counts.values())==958 and len(counts)==32 and all(n==30 for n in (counts+hc).values()) and sum(hc.values())==2,"958 window coverage")
    out.mkdir(parents=True,exist_ok=False)
    write_exclusive(out/"quarantine-final.json",{"status":"RESEARCH_428_COLLECTION_COMPLETE_ONE_HOLD_REMAINS","scope":"TEST_ONLY","production_approved":False,"real_locks":0,"odds_credit_use":0,"manifest_sha256":PIN,"quarantine_plan_sha256":sha(planpath.read_bytes()),"prior_verified":45,"new_verified":428,"verified_total":473,"target_total":474,"quarantined_id":HOLD,"quarantined_status":"HOLD_UNCHANGED","complete_474_permitted":False,"new_window_count":921,"all_window_count":958,"legacy_research_identity":19,"strict_legacy_raw_pass":17,"strict_legacy_raw_hold":2,"team_windows":dict(counts),"previous_artifacts":q["prior_artifacts"],"second_hold":q["second_hold"],"batches":batches})
if __name__=="__main__":
    cmd=sys.argv[1];a=sys.argv[2:]
    if cmd=="prepare":prepare(*map(Path,a))
    elif cmd=="gate":gate(int(a[0]),*map(Path,a[1:]))
    elif cmd=="finalize":finalize(int(a[0]),*map(Path,a[1:]))
    elif cmd=="final":final(*map(Path,a))
    else:raise SystemExit("unknown command")
