"""TEST_ONLY diagnostic sidecar. Never produces production-ready records."""
import argparse,io,json,sys,tempfile,zipfile
from pathlib import Path
from collections import Counter
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v13' if (HERE.parent/'xg-v13').exists() else 'v13')))
from compare import fresh
from residual import audit_residual
from audit41 import pinned,classify,match,nhl_events
from detector import checked_bytes,require,sha,canonical,temporal
ORIGINAL='6cf6bc7289cca90a6350b2814f6b841f99a3640b2dd296f08ebc3a76286249f1'
NEW='5f68e9ef19789d129946284780619df32fb81e4bf09668c002f8416a9b943299'
ORIGINAL_MEMBER='20261229T134958988457Z.json'
SCHEMA='NHL-MP-DIAGNOSTIC-SIDECAR-TEST-ONLY-v1'
def read_records(a):
    rows=a['records'];d={r['nhl_game_id']:r for r in rows}
    require(len(d)==len(rows),'DUPLICATE_HISTORICAL_GAME')
    require(dict(Counter(r['status'] for r in rows))=={k:v for k,v in a['counts'].items() if v},'HISTORICAL_COUNTS')
    return d
def history(old,artifact):
    with pinned(old) as z:
        a=json.loads(z.read('fresh/audit-detail.json'));co={r['game']:r['cohort'] for r in a};control_bytes=z.read('fresh/github-2')
    raw=artifact.read_bytes();require(sha(raw)==ORIGINAL,'ORIGINAL_ARTIFACT_SHA')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'ARTIFACT_CRC');target=z.read(ORIGINAL_MEMBER)
    rej=read_records(json.loads(target));ctrl=read_records(json.loads(control_bytes))
    require(len(co)==41 and Counter(co.values())=={'original_rejected':34,'recent_verified_control':7},'COHORT')
    require({g for g,v in co.items() if v=='original_rejected'}=={g for g,r in rej.items() if r['status']=='rejected'},'ORIGINAL_REJECTED_SCOPE')
    refs={}
    for g,c in co.items():
        r=(rej if c=='original_rejected' else ctrl)[g];require(r['status']==('rejected' if c=='original_rejected' else 'verified'),'HISTORICAL_STATUS')
        if c=='original_rejected':require(r['reason']=='Official shots on goal mismatch','ORIGINAL_REASON')
        refs[g]=dict(archived_status=r['status'],archived_reason=r.get('reason'),archived_fixture_id=r['fixture_id'],archived_record_sha=sha(canonical(r)),archived_source_sha256=r['source_sha256'],archived_fetched_at_utc=r['fetched_at_utc'],
                     archived_snapshot_sha256=sha(target if c=='original_rejected' else control_bytes))
    return co,refs
def unpack_new(path,destination):
    b=path.read_bytes();require(sha(b)==NEW,'FRESH_ARCHIVE_SHA')
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'FRESH_ARCHIVE_CRC')
        lines=z.read('SHA256SUMS').decode().splitlines();manifest={}
        for line in lines:
            h,n=line.split('  ',1);require(n not in manifest and Path(n).name==n and n not in ('.','..'),'MANIFEST_PATH');manifest[n]=h
        require(set(manifest)==set(z.namelist())-{'SHA256SUMS'},'MANIFEST_SCOPE')
        for n,h in manifest.items():
            raw=z.read(n);require(sha(raw)==h,'FRESH_FILE_SHA');(destination/n).write_bytes(raw)
def route(diag,m,residual,blocks):
    """Diagnostic reason codes, explicitly not approval states."""
    flags=set()
    if not diag['all_official_full_sog_agree']:flags.add('NHL_OFFICIAL_ENDPOINT_CONFLICT')
    if not diag['complete_reg_exact_unblocked_mapping']:flags.add('REG_EVENT_COVERAGE_INCOMPLETE')
    if not diag['shadow_reg_sog_matches']:flags.add('REG_SOG_RESIDUAL_AFTER_LABEL_SHADOW')
    for k,v in diag['exposure_counts'].items():
        if v:flags.add({'exact_shot_miss_conflict':'EXACT_SHOT_MISS_CLASS_DIFFERENCE','exact_other_class_conflict':'OTHER_EVENT_CLASS_DIFFERENCE','verified_previous_event_conflict':'PREDECESSOR_FEATURE_DIFFERENCE','shot_type_gap':'SHOT_TYPE_EVIDENCE_GAP','near_suggestion_not_exact':'NEAR_IDENTITY_HYPOTHESIS','unmatched_mp':'MP_UNMATCHED_REG_EVENT'}.get(k,'UNRECOGNIZED_FEATURE_DIFFERENCE'))
    if residual:flags.add('NHL_UNMATCHED_REG_EVENT')
    if any(x['period']==4 and x['event']!='BLOCK' for x in m['unmatched_right']) or any(x['period']==4 for x in m['unmatched_left']) or any(x['period']==4 and (x['class_conflict'] or x['mode']!='EXACT_UNIQUE_PHYSICAL' or x['right_class']=='BLOCK') for x in m['pairs']):flags.add('OT_EVENT_DIFFERENCE')
    if blocks:flags.add('BLOCK_CLASS_HYPOTHESIS')
    if 'NHL_OFFICIAL_ENDPOINT_CONFLICT' in flags:category='HOLD_OFFICIAL_SOURCE_CONFLICT'
    elif 'REG_EVENT_COVERAGE_INCOMPLETE' in flags or 'REG_SOG_RESIDUAL_AFTER_LABEL_SHADOW' in flags:category='HOLD_EVENT_COVERAGE'
    elif diag['label_only_structural_candidate'] and 'EXACT_SHOT_MISS_CLASS_DIFFERENCE' in flags:category='HOLD_STRUCTURAL_LABEL_SHADOW_ONLY'
    elif flags:category='HOLD_OTHER_DIAGNOSTIC_DIFFERENCE'
    else:category='HOLD_NO_DISCREPANCY_OBSERVED'
    return category,sorted(flags)
def seal(g,c,h,diag,m,residual,blocks,mp_r,source):
    category,flags=route(diag,m,residual,blocks)
    # No production xG field name, no production status or approval. Historical
    # status is informational and is never replaced by the diagnostic category.
    shadow={t:dict(mp_original_reg=z['mp_reg'],nhl_event_reg=z['nhl_reg'],test_only_label_shadow_reg=z['shadow_reg_exact_label_only'],unresolved_reg_delta=z['shadow_reg_residual'],nhl_landing_full=z['landing_full'],nhl_pbp_header_full=z['pbp_header_full'],nhl_pbp_counted_full=z['pbp_counted_full']) for t,z in diag['sog'].items()}
    item=dict(game=g,cohort=c,historical_archive=h,diagnostic_route=category,reason_codes=flags,regulation_shadow_counts=shadow,
       diagnostic_published_xg_not_recomputed=diag['published_reg_xg'],diagnostic_exposed_xg_not_delta=diag['union_exposure_xg'],exposure_counts=diag['exposure_counts'],
       unresolved_event_ids=[r['nhl_id'] for r in residual],identity_hypothesis_nhl_ids=[r['nhl_id'] for r in residual if r['status']=='ONE_FIELD_UNIQUE_CONTEXT_HYPOTHESIS'],
       raw_evidence=dict(mp_sha256=mp_r['sha256'],nhl_landing_sha256=source[0]['receipt']['sha256'],nhl_pbp_sha256=source[1]['receipt']['sha256']),
       xg_for_production=None,eligible_for_production=False,auto_accept=False,production_gate_unchanged=True,review_required=True)
    return dict(item,diagnostic_sha256=sha(canonical(item)))
def run(old,artifact,new):
    co,refs=history(old,artifact);items=[]
    with tempfile.TemporaryDirectory(prefix='mp-v14-test-') as td:
        root=Path(td);unpack_new(new,root);mp,raw,src=fresh(root,co)
        require(set(raw)==set(co) and set(src)=={(g,k) for g in co for k in ('landing','play-by-play')},'INCOMPLETE_EVIDENCE')
        for g,c in sorted(co.items()):
            l,p=src[g,'landing'],src[g,'play-by-play']
            try:
                temporal(refs[g]['archived_fetched_at_utc'],mp['receipt']['utc'])
                temporal(refs[g]['archived_fetched_at_utc'],l['receipt']['utc'])
                temporal(refs[g]['archived_fetched_at_utc'],p['receipt']['utc'])
                d=classify(raw[g],mp['games'][g],l,p);nhl,_=nhl_events(p);m=match(mp['games'][g],nhl);res,blocks=audit_residual(mp['games'][g],nhl,m,p['payload']['plays'])
                item=seal(g,c,refs[g],d,m,res,blocks,mp['receipt'],(l,p))
            except (KeyError,ValueError,TypeError,ArithmeticError) as e:
                item=dict(game=g,cohort=c,historical_archive=refs[g],diagnostic_route='HOLD_INVALID_EVIDENCE',reason_codes=['SOURCE_OR_DIAGNOSTIC_ERROR'],error=str(e),xg_for_production=None,eligible_for_production=False,auto_accept=False,production_gate_unchanged=True,review_required=True)
                item['diagnostic_sha256']=sha(canonical(item))
            items.append(item)
    counts={c:dict(Counter(i['diagnostic_route'] for i in items if i['cohort']==c)) for c in sorted(set(co.values()))}
    result=dict(schema=SCHEMA,scope='TEST_ONLY',production_ingestion_allowed=False,source_original_artifact_sha256=ORIGINAL,source_fresh_archive_sha256=NEW,items=items,diagnostic_route_counts=counts,new_accepted=0,odds_papi_credits=0)
    return result
def write_new(out,result):
    # Dedicated filename, no overwrite, no production data/.github path.
    require(out.name.endswith('_TEST_ONLY.json') and not {'data','.github'}&set(out.resolve().parts),'OUTPUT_NOT_TEST_ONLY')
    with out.open('x') as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--old',type=Path,required=True);p.add_argument('--artifact',type=Path,required=True);p.add_argument('--new',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    r=run(a.old,a.artifact,a.new);write_new(a.out,r);print(json.dumps(r['diagnostic_route_counts'],indent=2))
