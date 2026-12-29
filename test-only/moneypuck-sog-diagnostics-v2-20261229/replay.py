"""Offline TEST_ONLY replay of source-pinned 34+7 archive and 195 production projections."""
import argparse, hashlib, json, pathlib, tempfile, zipfile, subprocess, sys
from collections import Counter
from baseline import load_shots, summarize
from candidate import evaluate
ARCHIVE_SHA="ad3d1a01a4199848af79996fab22537b4a7e7824542416c540cfedfc75258fc8"
MP_SHA="03f522f4087d2d30e3ab2a164afff98ac3058750df09cf54cdd56f0973ce7d23"
def sha(blob):return hashlib.sha256(blob).hexdigest()
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def verify_and_read(archive,root):
    blob=archive.read_bytes()
    require(sha(blob)==ARCHIVE_SHA,"ARCHIVE_SHA_MISMATCH")
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None,"ARCHIVE_CRC")
        names=z.namelist()
        require(len(names)==len(set(names)),"DUPLICATE_MEMBER")
        for n in names:
            p=pathlib.PurePosixPath(n)
            require(not p.is_absolute() and '..' not in p.parts,"UNSAFE_PATH")
        z.extractall(root)
    manifest=(root/'SHA256SUMS').read_text().splitlines()
    for line in manifest:
        digest,name=line.split(maxsplit=1)
        name=name.lstrip('*')
        require(sha((root/name).read_bytes())==digest,"MANIFEST_MISMATCH:"+name)
    require(len(manifest)==len([p for p in root.rglob('*') if p.is_file()])-1,"MANIFEST_COVERAGE")
    initial=(root/'fresh/audit-detail.json').read_bytes()
    subprocess.run([sys.executable,str(root/'fresh_audit.py')],cwd=root,check=True,stdout=subprocess.DEVNULL)
    require((root/'fresh/audit-detail.json').read_bytes()==initial,"EVENT_REPLAY_DRIFT")
    mp=(root/'fresh/shots_2026.zip').read_bytes()
    require(sha(mp)==MP_SHA,"MP_SHA_MISMATCH")
    return mp,json.loads(initial),len(manifest)
def baseline_direct(rows,result):
    if not rows:return {"status":"missing"}
    try:return {"status":"verified",**summarize(rows,result)}
    except (ValueError,KeyError,TypeError) as e:return {"status":"rejected","reason":str(e)}
def run(archive,projection):
    p=json.loads(projection.read_text())
    records=p['records'];actual={x['nhl_game_id']:x for x in p['target']}
    ids={r['nhl_game_id'] for r in records}
    require(len(ids)==len(records)==len(actual)==195 and set(actual)==ids,"COHORT_ID_MISMATCH")
    with tempfile.TemporaryDirectory() as t:
        blob,detail,manifest=verify_and_read(archive,pathlib.Path(t))
        details={d['game']:d for d in detail}
        require(len(details)==len(detail)==41 and set(details)<=ids,"EVENT_COHORT_MISMATCH")
        wanted={i for i in ids}
        rows=load_shots(blob,wanted)
        all_out=[]
        for r in records:
            gid=r['nhl_game_id']
            rr=rows.get(gid,[])
            ref=baseline_direct(rr,r)
            new=evaluate(rr,r,details.get(gid),MP_SHA,p['source_sha256'])
            require(new['legacy_record']==ref,"GATE_DRIFT:"+str(gid))
            require(new['diagnostic']['production_approved'] is False,"UNSAFE_APPROVAL")
            require(new['diagnostic']['candidate_correction_xg'] is None,"UNSAFE_XG_CHANGE")
            all_out.append({"id":gid,"actual_run_status":actual[gid]['status'],"legacy_replay":ref,**new})
    rejected=[q for q in all_out if q['id'] in details and details[q['id']]['cohort']=='original_rejected']
    controls=[q for q in all_out if q['id'] in details and details[q['id']]['cohort']=='recent_verified_control']
    require(len(rejected)==34 and len(controls)==7,"COHORT_SIZE")
    require(all(q['actual_run_status']=='rejected' and q['legacy_replay']['status']=='rejected' for q in rejected),"REJECTION_DRIFT")
    require(all(q['diagnostic']['event_evidence']=='ARCHIVED_DIAGNOSTIC' for q in rejected+controls),"DIAGNOSTIC_ERROR")
    # Prior-day selected controls are not all identical to actual afternoon status; do not rewrite history.
    def summary(qs):
        return {"n":len(qs),"actual_run":dict(Counter(q['actual_run_status'] for q in qs)),
                "morning_replay":dict(Counter(q['legacy_replay']['status'] for q in qs)),
                "same_status_as_afternoon":sum(q['actual_run_status']==q['legacy_replay']['status'] for q in qs),
                "legacy_candidate_equal":sum(q['legacy_record']==q['legacy_replay'] for q in qs)}
    common=[(q["legacy_record"],actual[q["id"]]) for q in all_out
            if q["legacy_record"]["status"]==actual[q["id"]]["status"]=="verified"]
    exact=sum(a["xg_home_60"]==b["xg_home_60"] and a["xg_away_60"]==b["xg_away_60"] for a,b in common)
    max_delta=max((max(abs(a["xg_home_60"]-b["xg_home_60"]),abs(a["xg_away_60"]-b["xg_away_60"])) for a,b in common),default=None)
    report={"scope":"TEST_ONLY", "archive_sha256":ARCHIVE_SHA,"manifest_verified":manifest,
            "source_sha256":MP_SHA,"target_source_sha256":p['source_sha256'],
            "target_results_sha256":p['results_sha256'],"all_195":summary(all_out),
            "rejected_34":summary(rejected),"prior_verified_controls_7":summary(controls),
            "diagnostic_codes_41":dict(Counter(c for q in rejected+controls for c in q['diagnostic']['reason_codes'])),
            "actual_archived_xg_pairs":len(common),"actual_archived_xg_exact":exact,"actual_archived_max_abs_xg_delta":max_delta,
            "verified_replay_xg_exact":sum(q['legacy_replay']['status']=='verified' and q['legacy_record']==q['legacy_replay'] for q in all_out),
            "actual_status_changes":[{"id":q['id'],"actual":q['actual_run_status'],"replay":q['legacy_replay']['status']} for q in all_out if q['actual_run_status']!=q['legacy_replay']['status']],
            "records":all_out,"production_approved":False,"odds_papi_credits":0}
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument('--archive',type=pathlib.Path,required=True)
    p.add_argument('--projection',type=pathlib.Path,required=True)
    p.add_argument('--out',type=pathlib.Path,required=True)
    a=p.parse_args()
    result=run(a.archive,a.projection)
    with a.out.open('x') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k!='records'},indent=2))
