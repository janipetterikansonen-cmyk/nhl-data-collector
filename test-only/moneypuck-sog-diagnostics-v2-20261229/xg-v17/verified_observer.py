"""TEST_ONLY: validate closed batch provenance before the unchanged v16 observer."""
import argparse,io,json,re,sys,tempfile,zipfile
from pathlib import Path
from datetime import datetime
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v16' if (HERE.parent/'xg-v16').exists() else 'v16')))
import observe as v16
from observe import sha,require,COHORT,MP_URL

LEDGER_ID='libfile_786f9f22815c8191aedd02cafe57a3aa'
ACTIVATED_V1='ea0ee811fee7d4883bc7f893b0cadf13af12a17204a976016221974566bfb465'
HEX=re.compile(r'[0-9a-f]{64}')
SOURCE=re.compile(r'(\d+)-(landing|play-by-play)\.json')
RESULT=re.compile(r'(\d+)-result\.json')
MAX_PACKAGE=550_000_000  # private offline resource limit, not a collection rule
MAX_ENTRIES=200
MAX_EXPANDED=4_200_000_000

def exact_json(raw):
    def pairs(xs):
        d={}
        for k,v in xs:
            require(k not in d,'DUPLICATE_JSON_KEY')
            d[k]=v
        return d
    def bad(s):raise ValueError('NON_FINITE_JSON')
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)

def ledger_bytes(l):
    # Exact serialization of the pinned ledger.py write() function.
    return (json.dumps(l,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()

def prefix(l,i):
    return {**l,'events':l['events'][:i]}

def ishash(x):return isinstance(x,str) and HEX.fullmatch(x) is not None

def instant(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'))
    require(t.tzinfo is not None and t.utcoffset() is not None,'TIMEZONE_REQUIRED')
    return t

def ledger_preflight(raw,expected_sha,version):
    require(ishash(expected_sha) and sha(raw)==expected_sha,'LEDGER_PIN_MISMATCH')
    l=exact_json(raw)
    require(set(l)=={'study_id','scope','production_approved','cohort_sha256','events'},'LEDGER_HEADER_SHAPE')
    require(type(version) is int and version==len(l['events']) and version>=1,'LEDGER_VERSION_EVENT_COUNT')
    require(raw==ledger_bytes(l),'LEDGER_SERIALIZATION')
    require(sha(ledger_bytes(prefix(l,1)))==ACTIVATED_V1,'ACTIVATION_PREFIX_BYTES')
    require(l['production_approved'] is False,'LEDGER_PRODUCTION_FLAG')
    prev=None;reserve=None;closed=[];file_ids=set();artifact_ids=set();artifact_hashes=set()
    for i,e in enumerate(l['events'],1):
        require(set(e)=={'prev','body','sha256'},'LEDGER_EVENT_SHAPE')
        b=e['body'];at=instant(b['at'])
        require(prev is None or prev<=at,'LEDGER_TIME_ORDER');prev=at
        if b['type']=='ACTIVATE':require(i==1,'ACTIVATION_POSITION')
        elif b['type']=='RESERVATION':
            require(reserve is None,'RESERVATION_ALREADY_PENDING')
            reserve=(e,i,sha(ledger_bytes(prefix(l,i))))
        elif b['type']=='CLOSE':
            require(reserve is not None and b['reservation_sha256']==reserve[0]['sha256'],'CLOSE_RESERVATION_BIND')
            a=b['artifact'];require(set(a)=={'library_file_id','file_id','sha256'},'ARTIFACT_ID_SHAPE')
            require(isinstance(a['library_file_id'],str) and a['library_file_id'].startswith('libfile_') and isinstance(a['file_id'],str) and a['file_id'].startswith('file_') and ishash(a['sha256']),'ARTIFACT_ID_FORMAT')
            require(a['library_file_id']!=LEDGER_ID and a['library_file_id'] not in artifact_ids and a['file_id'] not in file_ids and a['sha256'] not in artifact_hashes,'ARTIFACT_DUPLICATE_IDENTITY')
            artifact_ids.add(a['library_file_id']);file_ids.add(a['file_id']);artifact_hashes.add(a['sha256'])
            for row in b['rows']:
                require(set(row)=={'game_id','status','raw_pass','production_approved'} and type(row['game_id']) is int and type(row['raw_pass']) is bool and row['production_approved'] is False,'CLOSE_ROW_TYPES')
            closed.append((*reserve,b));reserve=None
        else:raise ValueError('UNKNOWN_LEDGER_EVENT')
    return l,closed

def source_name(name,ids):
    if name=='shots_2026.zip':return MP_URL
    m=SOURCE.fullmatch(name)
    require(m is not None and int(m[1]) in ids,'OUT_OF_RESERVATION_SOURCE')
    return f'https://api-web.nhle.com/v1/gamecenter/{m[1]}/{m[2]}'

def batch_preflight(raw,res,version,prefix_sha,close):
    require(sha(raw)==close['artifact']['sha256'],'CLOSED_ARTIFACT_SHA')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        info=z.infolist();names=set(z.namelist())
        require(len(info)==len(names) and len(info)<=MAX_ENTRIES and sum(i.file_size for i in info)<=MAX_EXPANDED and all(Path(i.filename).name==i.filename and not i.is_dir() for i in info),'ARCHIVE_RESOURCE_OR_PATH')
        require(z.testzip() is None,'ARCHIVE_CRC')
        require({'SHA256SUMS','reservation.json','durable-readback.json','outcome.json'}<=names,'BATCH_REQUIRED_MEMBERS')
        manifest={}
        for line in z.read('SHA256SUMS').decode().splitlines():
            h,n=line.split('  ',1);require(ishash(h) and n not in manifest,'MANIFEST_ENTRY');manifest[n]=h
        require(set(manifest)==names-{'SHA256SUMS'} and all(sha(z.read(n))==h for n,h in manifest.items()),'MANIFEST_BYTES')
        require(exact_json(z.read('reservation.json'))==res,'RESERVATION_FILE_BINDING')
        rb=exact_json(z.read('durable-readback.json'))
        require(rb.get('library_file_id')==LEDGER_ID and isinstance(rb.get('file_id'),str) and rb['file_id'].startswith('file_') and rb.get('byte_exact_readback') is True and rb.get('reservation_sha256')==res['sha256'] and rb.get('run_id')==res['body']['run_id'],'READBACK_IDENTITY')
        require(type(rb.get('version')) is int and rb['version']==version,'READBACK_VERSION')
        require(rb.get('ledger_sha256')==prefix_sha,'READBACK_PREFIX_SHA')
        o=exact_json(z.read('outcome.json'));begin=instant(res['body']['at']);completed=instant(o['completed_utc'])
        require(begin<=completed<=instant(close['at']),'OUTCOME_TIME_ORDER')
        require(o['scope']=='TEST_ONLY' and o['production_approved'] is False and o['cohort_sha256']==COHORT and o['reservation_sha256']==res['sha256'],'OUTCOME_BINDING')
        ids=set(res['body']['due_ids']);all_ids=ids|set(res['body']['missed_ids']);rows=o['rows']
        require(len(rows)==len(all_ids) and {r['game_id'] for r in rows}==all_ids,'OUTCOME_ID_SET')
        expected=[]
        for r in rows:
            require(type(r['game_id']) is int and type(r['raw_pass']) is bool and r['production_approved'] is False,'OUTCOME_ROW_TYPES')
            expected.append({k:r[k] for k in ('game_id','status','raw_pass','production_approved')})
            n=f"{r['game_id']}-result.json"
            if n in names:require(exact_json(z.read(n))==r,'ALL_RESULT_FILE_BINDING')
            elif r['status']!='HOLD_WINDOW_MISSED':
                require(r['status']=='HOLD_SOURCE_OR_PARSE' and r.get('detail')=='reservation or fixture window expired before capture','MISSING_RESULT_FILE')
        require(expected==close['rows'],'CLOSE_OUTCOME_BINDING')
        for n in names-{'SHA256SUMS','reservation.json','durable-readback.json','outcome.json'}:
            if RESULT.fullmatch(n):
                require(int(RESULT.fullmatch(n)[1]) in all_ids,'OUT_OF_RESERVATION_RESULT');continue
            base=n.removesuffix('.receipt.json');url=source_name(base,ids)
            require(base+'.receipt.json' in names,'SOURCE_RECEIPT_MISSING')
            if n!=base+'.receipt.json':continue
            rec=exact_json(z.read(n))
            require(rec['file']==base and rec['url']==url,'RECEIPT_SOURCE_BINDING')
            require(begin<=instant(rec['started_utc'])<=instant(rec['retrieved_utc'])<=completed,'RECEIPT_TIME_ORDER')
            if base in names:
                b=z.read(base)
                require(type(rec['status']) is int and rec['status']==200 and not rec.get('error') and type(rec['bytes']) is int and rec['bytes']==len(b) and rec['sha256']==sha(b),'RECEIPT_BYTES_BINDING')
            else:
                require(rec.get('bytes') is None and rec.get('sha256') is None and (rec.get('error') or rec.get('status')!=200),'RECEIPT_SUCCESS_WITHOUT_BYTES')
        return dict(reservation_sha256=res['sha256'],reservation_version=version,reservation_prefix_sha256=prefix_sha,artifact_sha256=sha(raw),rows=len(rows))

def read_bounded(p,limit=MAX_PACKAGE):
    with p.open('rb') as f:b=f.read(limit+1)
    require(len(b)<=limit,'INPUT_RESOURCE_LIMIT')
    return b

def observe_verified(package,ledger,expected_sha,version,bundles):
    # Snapshot exact bytes once so re-opening caller paths cannot silently change evidence.
    lb=read_bounded(ledger,2_000_000);l,closed=ledger_preflight(lb,expected_sha,version)
    with tempfile.TemporaryDirectory(prefix='mp-v17-readonly-') as tmp:
        root=Path(tmp);lp=root/'ledger.json';lp.write_bytes(lb)
        pp=root/'approved.zip';pp.write_bytes(read_bounded(package))
        # Verify the original pinned ledger chain *before* inspecting closed artifacts.
        rt=root/'runtime';rt.mkdir();L,_=v16.runtime(pp,rt);c=L.load_cohort(rt/'cohort.json');s=L.state(l,c);v16.activation(s)
        supplied={}
        for i,p in enumerate(bundles):
            raw=read_bounded(p);h=sha(raw);require(h not in supplied,'DUPLICATE_SUPPLIED_ARTIFACT')
            q=root/f'artifact-{i}.zip';q.write_bytes(raw);supplied[h]=q
        require(set(supplied)=={b['artifact']['sha256'] for _,_,_,b in closed},'CLOSED_ARTIFACT_SET')
        witnesses=[batch_preflight(supplied[b['artifact']['sha256']].read_bytes(),r,v,h,b) for r,v,h,b in closed]
        result=v16.observe(pp,lp,expected_sha,list(supplied.values()))
        require(result['closed']==len(s['done']) and result['new_accepted']==0 and result['production_approved'] is False,'OBSERVER_OUTPUT_BINDING')
        result.update(schema='NHL-MP-PROSPECTIVE-OBSERVER-v2',ledger_version=version,reservation_prefix_checks=witnesses,provenance_preflight='PASS_TEST_ONLY',primary_validation_complete=False)
        return result

def cli():
    p=argparse.ArgumentParser();p.add_argument('--package',type=Path,required=True);p.add_argument('--ledger',type=Path,required=True);p.add_argument('--ledger-sha',required=True);p.add_argument('--ledger-version',type=int,required=True);p.add_argument('--bundle',type=Path,action='append',default=[]);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    require(a.out.name.endswith('_TEST_ONLY.json') and not {'data','.github'}&set(a.out.resolve().parts),'OUTPUT_NOT_TEST_ONLY')
    result=observe_verified(a.package,a.ledger,a.ledger_sha,a.ledger_version,a.bundle)
    with a.out.open('x') as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
if __name__=='__main__':cli()
