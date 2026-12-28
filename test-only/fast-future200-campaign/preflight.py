"""Archived 19 pilot, including actual direct trace of the two prior HOLD games."""
import pathlib,zipfile,json,sys,tempfile,shutil
from campaign import sha,canon,req,manifest,PIN
from sidecar import build,write_exclusive
from verify_game import SIBLING,compare_events,verify_receipt,key,official
sys.path.insert(0,str(SIBLING))
from verify_snapshot import audit,LEGACY_RUN,LEGACY_HEAD
P=pathlib.Path
PINS={"source":("8923487c18cc850a0c3560726230fe0d79da1af7020572d477d6a187de9515e3",2184638),"full":("00696134ed1a8a7a1fd734859bf8b531f090d64a806f7c7b9dd49d96c5b852af",201044)}
def checked(p,k,dest):
    h,size=PINS[k];req(p.stat().st_size==size and sha(p.read_bytes())==h,"pilot artifact pin")
    with zipfile.ZipFile(p) as z:
        names=z.namelist();req(len(names)==len(set(names)) and all(not P(n).is_absolute() and ".." not in P(n).parts for n in names),"zip paths")
        req(z.testzip() is None,"CRC");listed=set()
        for line in z.read("SHA256SUMS").decode().splitlines():
            h,n=line.split("  ",1);n=n.removeprefix("./");req(sha(z.read(n))==h,"manifest file");listed.add(n)
        extras=set(names)-listed;req(extras==({"SHA256SUMS","os-audit/SHA256SUMS"} if k=="source" else {"SHA256SUMS"}),"manifest coverage")
        if k=="source":
            for line in z.read("os-audit/SHA256SUMS").decode().splitlines():
                h,n=line.split("  ",1);req(sha(z.read("os-audit/"+n))==h,"OS manifest")
        z.extractall(dest)
def run(source,full,out):
    out.mkdir(exist_ok=False,parents=True)
    m=manifest()
    with tempfile.TemporaryDirectory() as tmp:
        base=P(tmp);d1=base/"source";d2=base/"full";checked(source,"source",d1);checked(full,"full",d2)
        root=d1/"source-snapshot-evidence"
        for n in ("environment-audit.json","os-verification.json"):shutil.copyfile(d1/n,root/n)
        pilot=audit(root,SIBLING/"targets.json",SIBLING/"inventory-index.json",LEGACY_RUN,LEGACY_HEAD)
        req(pilot["attempted"]==19 and pilot["verified"]==17 and pilot["held"]==2,"legacy strict pilot")
        req({x["id"] for x in pilot["records"] if x["status"]=="HOLD"}=={2026020319,2026020487},"original hold IDs")
        summary=json.loads((d2/"full-trace-summary.json").read_bytes());req(summary["scope"]=="TEST_ONLY_OFFLINE_AGGREGATE_REPLAY" and summary["production_approved"] is False and [x["id"] for x in summary["results"]]==[2026020319,2026020487] and all(x["status"]=="OFFLINE_AGGREGATE_REPLAY_COMPLETE" for x in summary["results"]),"full replay scope")
        rows=[]
        for i in (2026020319,2026020487):
            p=root/str(i);raw=(p/"fast-raw.json").read_bytes();off=(p/"official-before.json").read_bytes();trace=(d2/f"{i}-direct-lineage.json").read_bytes()
            req(raw==(d2/f"{i}-replay-fast-raw.json").read_bytes(),"not byte-exact replay")
            req(off==(p/"official-after.json").read_bytes(),"official before/after")
            r=json.loads((p/"receipt.json").read_bytes());req(r["fast_raw_sha256"]==sha(raw),"old receipt")
            o=verify_receipt(r["before"],off,r["target"],True)
            verify_receipt(r["after"],off,r["target"],True)
            bind={"manifest_sha256":PIN,"receipt_sha256":sha((p/"receipt.json").read_bytes()),"official_before_sha256":sha(off),"official_after_sha256":sha(off),"fast_raw_sha256":sha(raw),"direct_trace_sha256":sha(trace),"source_artifact_sha256":PINS["source"][0],"full_replay_artifact_sha256":PINS["full"][0],"shift_raw_independently_verified":False}
            side=build(json.loads(off),json.loads(raw),json.loads(trace),bind)
            mp={a["fast_event_idx"]:a["official_event_id"] for a in side["attempts"]}
            f=json.loads((p/"fast-events.json").read_bytes());d=[dict(x,event_id=mp[x["event_id"]]) for x in f]
            req(compare_events(o,o,d)=="EXACT_EVENT_ID_KEY" and {x["event_id"]:key(x) for x in d}=={x["event_id"]:key(x) for x in o},"legacy sidecar exact ID")
            name=str(i)+"-official-id-provenance.json";digest=write_exclusive(out/name,side)
            rows.append({"id":i,"sidecar_sha256":digest,"official_events":side["official_events"],"attempt_ids":side["attempt_ids"],"raw_byte_exact":True})
        req(set(m["pilot_ids"])=={x["id"] for x in pilot["records"]},"pilot ID manifest")
        report={"scope":"TEST_ONLY","production_approved":False,"original_strict_raw_pass":17,"original_strict_raw_hold":2,"research_identity_verified":19,"bridge_rows":rows,"manifest_sha256":PIN,"legacy_shift_raw_independently_verified":False,"real_locks":0,"status":"RESEARCH_PREFLIGHT_PASS"}
        write_exclusive(out/"pilot-preflight.json",report)
    print("PASS research pilot 19/19; original strict raw 17 PASS / 2 HOLD unchanged")
if __name__=="__main__":run(*(P(x) for x in sys.argv[1:4]))
