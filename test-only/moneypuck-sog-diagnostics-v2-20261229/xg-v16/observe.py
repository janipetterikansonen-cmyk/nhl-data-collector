"""Read-only prospective shadow analysis. No capture, scheduler, or writes to inputs."""
import argparse,csv,hashlib,importlib.util,io,json,sys,tempfile,zipfile
from pathlib import Path
from collections import Counter,defaultdict
from datetime import timedelta
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v14' if (HERE.parent/'xg-v14').exists() else 'v14')))
from sidecar import route
from audit41 import classify,match,nhl_events
from residual import audit_residual
from detector import checked_bytes,mp_version,mp_row,nhl_payload,canonical,require
PKG='d7bbcfb83b68062fb4050e6f26cec4390851dbb909dd4f78001fa4fb6afe7d86'
RUNTIME='5a50de1f4bbc613f7b3ab4ce9be78b68ac9396e10a05263233ffad94b40a5e5c'
COHORT='3067d051b3d00b497a91178c4381c65dd913b07843f9d1545596b3b6162ded71'
APPROVAL='libfile_9f8e75d597648191b2613c17b5fdc152 v0 SHA256 c304591c7df2ea1195915f1d2ed925c8ef0a5fc3fc472e76ba749537c2dfd8d9'
TASK='Automation_b028ccd4834c81919a7474870eca80dc'
MP_URL='https://peter-tanner.com/moneypuck/downloads/shots_2026.zip'
def sha(b):return hashlib.sha256(b).hexdigest()
def load_module(name,p):
    spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def runtime(package,root):
    b=package.read_bytes();require(sha(b)==PKG,'RUNTIME_PACKAGE_SHA')
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'RUNTIME_CRC')
        require(sha(z.read('RUNTIME_SHA256SUMS'))==RUNTIME,'RUNTIME_MANIFEST_SHA')
        for line in z.read('RUNTIME_SHA256SUMS').decode().splitlines():
            h,n=line.split('  ',1);n=n.removeprefix('./');require(Path(n).name==n and sha(z.read(n))==h,'RUNTIME_MEMBER_SHA')
        for n in ('ledger.py','raw_gate.py','cohort.json'):(root/n).write_bytes(z.read(n))
    require(sha((root/'cohort.json').read_bytes())==COHORT,'COHORT_SHA')
    return load_module('pinned_ledger',root/'ledger.py'),load_module('pinned_raw_gate',root/'raw_gate.py')
def activation(s):
    a=s['active'];require(a and a['automation_id']==TASK and a['user_approval_ref']==APPROVAL and a['code_sha256']==RUNTIME and a['policy']=='TEST_ONLY_NO_PRODUCTION','ACTIVATION_BINDING')
def receipt(z,name,url,begin,end,date,**extra):
    r=json.loads(z.read(name+'.receipt.json'))
    require(r['file']==name and r['url']==url and not r.get('error'),'SOURCE_RECEIPT_IDENTITY')
    require(begin<=date(r['started_utc'])<=date(r['retrieved_utc'])<=end,'SOURCE_WINDOW')
    normalized=dict(sha256=r['sha256'],bytes=r['bytes'],status=r['status'],utc=r['retrieved_utc'],url=url,**extra)
    return normalized,checked_bytes(z.read(name),normalized)
def mp_index(blob,mr,ids):
    v=mp_version(blob,mr);raw=defaultdict(dict)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        with z.open(z.namelist()[0]) as f:
            for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig')):
                k,_=mp_row(r)
                if k[0] in ids:raw[k[0]][k[1]]=r
    return raw,v['games']
def diagnostic(g,raw,mp,l,p):
    d=classify(raw,mp,l,p);n,_=nhl_events(p);m=match(mp,n)
    res,blocks=audit_residual(mp,n,m,p['payload']['plays']);cat,flags=route(d,m,res,blocks)
    return dict(diagnostic_route=cat,reason_codes=flags,unresolved_event_ids=[r['nhl_id'] for r in res],
                diagnostic_published_xg_not_recomputed=d['published_reg_xg'],diagnostic_exposed_xg_not_delta=d['union_exposure_xg'],
                regulation_shadow_counts=d['sog'],exposure_counts=d['exposure_counts'])
def closed_pairs(l):
    pending=None
    for e in l['events']:
        if e['body']['type']=='RESERVATION':pending=e
        if e['body']['type']=='CLOSE':yield pending,e['body'];pending=None
def seal(g,row,artifact,diag):
    out=dict(game=g,frozen_raw_gate_status=row['status'],frozen_raw_gate_pass=row['raw_pass'],artifact_sha256=artifact,
             **diag,eligible_for_production=False,auto_accept=False,xg_for_production=None)
    out['diagnostic_sha256']=sha(canonical(out));return out
def batch(path,res,close,c,L,G,root,ledger_id):
    artifact=close['artifact'];b=path.read_bytes();require(sha(b)==artifact['sha256'],'CLOSED_ARTIFACT_SHA')
    simple=L.verified_bundle(path,res);require(simple==close['rows'],'CLOSE_ROWS_MISMATCH')
    begin=L.date(res['body']['at']);deadline=begin+timedelta(minutes=30)
    fixtures={f['game_id']:f for f in c['fixtures']};items=[]
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        require(json.loads(z.read('reservation.json'))==res,'RESERVATION_FILE_BINDING')
        readback=json.loads(z.read('durable-readback.json'));require(readback['reservation_sha256']==res['sha256'] and readback['run_id']==res['body']['run_id'] and readback['library_file_id']==ledger_id and readback['byte_exact_readback'] is True and readback['file_id'] and len(readback['ledger_sha256'])==64,'RESERVATION_READBACK_BINDING')
        outcome=json.loads(z.read('outcome.json'));rows=outcome['rows']
        eligible=[r for r in rows if r['status'] in ('HOLD','RAW_STRICT_PASS_TEST_ONLY')]
        if eligible:
            mr,blob=receipt(z,'shots_2026.zip',MP_URL,begin,deadline,L.date)
            p=root/(artifact['sha256']+'.zip');p.write_bytes(blob)
            m=G.mp_rows(p,{r['game_id'] for r in eligible})
            try: raw,mp=mp_index(blob,mr,{r['game_id'] for r in eligible});mp_error=None
            except (KeyError,ValueError,TypeError,ArithmeticError) as e:raw=mp={};mp_error=str(e)
        for row in rows:
            g=row['game_id'];f=fixtures[g]
            if row['status'] in ('HOLD_WINDOW_MISSED','HOLD_SOURCE_OR_PARSE'):
                d=dict(diagnostic_route='HOLD_NO_COMPLETE_PRIMARY_EVIDENCE',reason_codes=[row['status']])
            else:
                end=min(deadline,L.date(f['start_utc'])+timedelta(hours=72))
                require(L.date(f['start_utc'])+timedelta(hours=36)<=begin<=L.date(mr['utc'])<=end,'MP_GAME_WINDOW')
                sources={}
                for kind in ('landing','play-by-play'):
                    rr,bb=receipt(z,f'{g}-{kind}.json',f'https://api-web.nhle.com/v1/gamecenter/{g}/{kind}',begin,end,L.date,game=g,kind=kind)
                    sources[kind]=(rr,bb)
                frozen=G.evaluate(f,m.get(g,[]),json.loads(sources['play-by-play'][1]),json.loads(sources['landing'][1]))
                frozen['source_sha256']={'moneypuck':mr['sha256'],**{k:v[0]['sha256'] for k,v in sources.items()}}
                # JSON normalize the replay (frozen gate can use tuples).
                require(json.loads(json.dumps(frozen,allow_nan=False))==row,'FROZEN_GATE_REPLAY_MISMATCH')
                require(json.loads(z.read(f'{g}-result.json'))==row,'RESULT_FILE_BINDING')
                try:
                    if mp_error:raise ValueError(mp_error)
                    d=diagnostic(g,raw[g],mp[g],nhl_payload(sources['landing'][1],sources['landing'][0]),nhl_payload(sources['play-by-play'][1],sources['play-by-play'][0]))
                except (KeyError,ValueError,TypeError,ArithmeticError) as e:d=dict(diagnostic_route='HOLD_DIAGNOSTIC_UNAVAILABLE',reason_codes=['DIAGNOSTIC_SCHEMA_OR_EVIDENCE_ERROR'],detail=str(e))
            items.append(seal(g,row,artifact['sha256'],d))
    return items
def observe(package,ledger,expected_sha,bundles):
    lb=ledger.read_bytes();require(sha(lb)==expected_sha,'LEDGER_PIN_MISMATCH')
    with tempfile.TemporaryDirectory(prefix='mp-v16-readonly-') as tmp:
        root=Path(tmp);L,G=runtime(package,root);c=L.load_cohort(root/'cohort.json');l=json.loads(lb);s=L.state(l,c);activation(s)
        # Exact set of independently materialized/pinned closed archives. No
        # pending or unlisted bundle can be used as evidence.
        pairs=list(closed_pairs(l));expected={x['artifact']['sha256'] for _,x in pairs}
        supplied={sha(p.read_bytes()):p for p in bundles}
        require(len(supplied)==len(bundles) and set(supplied)==expected,'CLOSED_ARTIFACT_SET')
        items=[]
        for res,close in pairs:items+=batch(supplied[close['artifact']['sha256']],res,close,c,L,G,root,'libfile_786f9f22815c8191aedd02cafe57a3aa')
        require(len(items)==len(s['done']) and len({i['game'] for i in items})==len(items),'CLOSED_COUNT')
        return dict(scope='TEST_ONLY',schema='NHL-MP-PROSPECTIVE-OBSERVER-v1',ledger_sha256=expected_sha,ledger_head=s['head'],cohort_sha256=COHORT,cohort_size=63,attempted=s['attempts'],closed=len(items),pending=bool(s['pending']),strict_pass=sum(i['frozen_raw_gate_pass'] for i in items),diagnosed=sum(i['diagnostic_route'] not in ('HOLD_NO_COMPLETE_PRIMARY_EVIDENCE','HOLD_DIAGNOSTIC_UNAVAILABLE') for i in items),route_counts=dict(Counter(i['diagnostic_route'] for i in items)),items=items,production_approved=False,new_accepted=0,source_requests=0,odds_papi_credits=0,validation_status='WAIT_FOR_PRIMARY_EVIDENCE' if not items else 'DESCRIPTIVE_TEST_ONLY')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--package',type=Path,required=True);p.add_argument('--ledger',type=Path,required=True);p.add_argument('--ledger-sha',required=True);p.add_argument('--bundle',type=Path,action='append',default=[]);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    require(a.out.name.endswith('_TEST_ONLY.json') and not {'data','.github'}&set(a.out.resolve().parts),'OUTPUT_NOT_TEST_ONLY')
    result=observe(a.package,a.ledger,a.ledger_sha,a.bundle)
    with a.out.open('x') as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
