"""TEST_ONLY: independent pre-shot context matching, never modifies or scores rows."""
import argparse,json,sys,tempfile
from pathlib import Path
from decimal import Decimal as D
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v14' if (HERE.parent/'xg-v14').exists() else 'v14')))
from sidecar import history,unpack_new,seal,ORIGINAL,NEW
from compare import fresh
from audit41 import classify,match,nhl_events,dec
from residual import audit_residual
from detector import require,sha,temporal
from feature_audit import type_status
from realign import stamp
SIDE='56f50d2c35d033033cd0326f2447c9a59eab869b04010232312e3adfea69dd56'
NINE={2026020445,2026020447,2026020450,2026020451,2026020458,2026020459,2026020528,2026020540,2026020542}
# Provider vocabulary crosswalk for the observed data. Unmapped types remain unresolved.
CATS={'shot-on-goal':'SHOT','missed-shot':'MISS','goal':'GOAL','blocked-shot':'BLOCK','hit':'HIT','faceoff':'FAC','giveaway':'GIVE','takeaway':'TAKE','delayed-penalty':'DELPEN'}
AGREE='UNIQUE_ADJACENT_CONTEXT_CLASS_AGREES'
DIFF='UNIQUE_ADJACENT_CONTEXT_CLASS_DIFF'
NONADJ='UNIQUE_NONADJACENT_CONTEXT_HYPOTHESIS'
UNKNOWN='UNIQUE_ADJACENT_UNMAPPED_CLASS'
MISSING='NO_PHYSICAL_CONTEXT_MATCH'
AMBIG='AMBIGUOUS_PHYSICAL_CONTEXT'
UNSUPPORTED='UNSUPPORTED_CONTEXT_FIELDS'

def context_key(period,t,team,x,y):
    return (period,D(t),team,D(x),D(y))
def official_context(p):
    u=p['payload'];ids={u[k]['id']:t for k,t in [('homeTeam','HOME'),('awayTeam','AWAY')]}
    ordered=u['plays'];positions={e['eventId']:idx for idx,e in enumerate(ordered)}
    require(len(positions)==len(ordered) and all(ordered[i]['sortOrder']<ordered[i+1]['sortOrder'] for i in range(len(ordered)-1)),'PBP_ORDER')
    index=defaultdict(list)
    for idx,e in enumerate(ordered):
        pd=e['periodDescriptor'];n=pd['number'];d=e.get('details',{})
        if pd['periodType']!='REG' or n not in (1,2,3) or d.get('eventOwnerTeamId') not in ids or type(d.get('xCoord')) is not int or type(d.get('yCoord')) is not int:continue
        k=context_key(n,stamp(n,e['timeInPeriod']),ids[d['eventOwnerTeamId']],d['xCoord'],d['yCoord'])
        index[k].append((idx,e['eventId'],e['typeDescKey']))
    return index,positions,ordered

def find_previous(row,official_id,index,positions):
    # Identity keys do not use class: ensure both sides independently imply the
    # same period, elapsed time, owner team, and integer physical coordinates.
    try:
        n=int(row['period']);now=D(row['time']);dt=D(row['timeSinceLastEvent']);x=D(row['lastEventxCord']);y=D(row['lastEventyCord']);team=row['lastEventTeam']
        if not (n in (1,2,3) and team in ('HOME','AWAY') and all(q.is_finite() and q==q.to_integral_value() for q in (now,dt,x,y)) and dt>=0 and (n-1)*1200<=now-dt<=now<=n*1200 and abs(x)<=100 and abs(y)<=50):raise ValueError('unsupported physical context')
        k=context_key(n,now-dt,team,x,y);cur=positions[official_id]
    except (ValueError,KeyError,ArithmeticError,TypeError):
        return dict(context_state=UNSUPPORTED,previous_candidates=[],official_previous_class=None)
    # Candidates can be nonadjacent only as hypotheses. Do not select by class.
    candidates=[dict(id=j,kind=kind,adjacent=(idx==cur-1)) for idx,j,kind in index.get(k,[]) if idx<cur]
    state=MISSING;candidate_class=None
    if len(candidates)>1:state=AMBIG
    elif candidates:
        candidate_class=CATS.get(candidates[0]['kind'])
        if not candidates[0]['adjacent']:state=NONADJ
        elif candidate_class is None:state=UNKNOWN
        else:state=AGREE if candidate_class==row['lastEventCategory'] else DIFF
    return dict(context_state=state,previous_candidates=candidates,official_previous_class=candidate_class,mp_previous_class=row['lastEventCategory'],mp_previous_clock=dec(now-dt),mp_previous_team=team,mp_previous_coordinates=[dec(x),dec(y)])

def adjacent_evidence(r,official_id,p,positions,ordered):
    idx=positions[official_id]
    if idx==0:return dict(immediate_event=None,comparison_state='NO_PRECEDING_EVENT',different_fields=[])
    e=ordered[idx-1];d=e.get('details',{});n=e['periodDescriptor']['number'];u=p['payload']
    ids={u[k]['id']:t for k,t in [('homeTeam','HOME'),('awayTeam','AWAY')]}
    team=ids.get(d.get('eventOwnerTeamId'));x=d.get('xCoord');y=d.get('yCoord')
    ev=dict(id=e['eventId'],kind=e['typeDescKey'],period=n,team=team,coordinates=[x,y],clock=e['timeInPeriod'])
    if e['periodDescriptor']['periodType']!='REG' or n!=int(r['period']):return dict(immediate_event=ev,comparison_state='DIFFERENT_PERIOD',different_fields=[])
    if team is None or type(x) is not int or type(y) is not int:return dict(immediate_event=ev,comparison_state='IMMEDIATE_EVENT_MISSING_PHYSICAL_FIELDS',different_fields=[])
    try:
        actual=(D(stamp(n,e['timeInPeriod'])),team,D(x),D(y))
        prior=(D(r['time'])-D(r['timeSinceLastEvent']),r['lastEventTeam'],D(r['lastEventxCord']),D(r['lastEventyCord']))
        if not all(q.is_finite() for q in (prior[0],prior[2],prior[3])):raise ValueError('nonfinite')
        different=[k for k,a,b in zip(('clock','team','x','y'),actual,prior) if a!=b]
        return dict(immediate_event=ev,comparison_state='PHYSICAL_FIELDS_DIFFER' if different else 'PHYSICAL_FIELDS_AGREE',different_fields=different)
    except (ValueError,TypeError,KeyError,ArithmeticError):return dict(immediate_event=ev,comparison_state='MP_CONTEXT_UNSUPPORTED',different_fields=[])

def game_rows(g,raw,mp,m,d,p):
    index,positions,ordered=official_context(p);byid={e['eventId']:e for e in ordered}
    exact={z['left']:z for z in m['pairs'] if z['period']<=3 and z['mode']=='EXACT_UNIQUE_PHYSICAL' and z['right_class']!='BLOCK'}
    reg={i:x for i,x in mp.items() if x['period']<=3};prior_exp={x['id']:x['reasons'] for x in d['exposure']}
    rows=[]
    for i,pair in sorted(exact.items()):
        r=raw[i];e=byid[pair['right']];ctx=find_previous(r,pair['right'],index,positions)
        ts=type_status(r['shotType'],e['details'].get('shotType'))
        if ctx['context_state'] not in (AGREE,DIFF):ctx['unresolved_immediate_evidence']=adjacent_evidence(r,pair['right'],p,positions,ordered)
        kind=pair['class_conflict'];previous_conflict=ctx['context_state']==DIFF
        flagged=bool(kind or ts!='AGREE' or previous_conflict)
        rows.append(dict(mp_id=i,nhl_id=pair['right'],team=pair['team'],published_xg=dec(reg[i]['xg']),mp_class=pair['left_class'],nhl_class=pair['right_class'],
                         observed_outcome_class_difference=kind,mp_shot_type=r['shotType'],nhl_shot_type=e['details'].get('shotType'),shot_type_state=ts,**ctx,
                         v11_exposure_reasons=prior_exp.get(i,[]),observed_context_or_type_difference=previous_conflict or ts!='AGREE',
                         union_evidence_flag=flagged,corrected_xg=None))
    return rows,len(reg)-len(exact)

def summarize(games):
    rows=[r for g in games for r in g['rows']]
    def exposure(pred):
        a=[r for r in rows if pred(r)];return dict(rows=len(a),published_xg=dec(sum((D(r['published_xg']) for r in a),D(0))))
    return dict(games=len(games),exact_regulation_rows=len(rows),unmatched_or_nonexact_regulation_rows=sum(g['unmatched_or_nonexact_regulation_rows'] for g in games),
                context_states=dict(Counter(r['context_state'] for r in rows)),shot_type_states=dict(Counter(r['shot_type_state'] for r in rows)),
                verified_v11_predecessor_flags=exposure(lambda r:'verified_previous_event_conflict' in r['v11_exposure_reasons']),
                exact_adjacent_predecessor_class_difference=exposure(lambda r:r['context_state']==DIFF),
                additional_exact_adjacent_predecessor_difference=exposure(lambda r:r['context_state']==DIFF and 'verified_previous_event_conflict' not in r['v11_exposure_reasons']),
                nonadjacent_class_difference_hypothesis=exposure(lambda r:r['context_state']==NONADJ and r['official_previous_class'] is not None and r['official_previous_class']!=r['mp_previous_class']),
                observed_outcome_class_difference=exposure(lambda r:r['observed_outcome_class_difference']),
                context_or_type_difference=exposure(lambda r:r['observed_context_or_type_difference']),
                unresolved_predecessor_context=exposure(lambda r:r['context_state'] not in (AGREE,DIFF)),
                unresolved_context_not_already_flagged=exposure(lambda r:r['context_state'] not in (AGREE,DIFF) and not r['union_evidence_flag']),
                unresolved_context_immediate_comparison=dict(Counter(r['unresolved_immediate_evidence']['comparison_state'] for r in rows if 'unresolved_immediate_evidence' in r)),
                outcome_difference_only_in_reviewed_fields=exposure(lambda r:r['observed_outcome_class_difference'] and not r['observed_context_or_type_difference']),
                outcome_difference_with_context_verified_and_type_agree=exposure(lambda r:r['observed_outcome_class_difference'] and r['context_state']==AGREE and r['shot_type_state']=='AGREE'),
                union_exact_rows=exposure(lambda r:r['union_evidence_flag']))

def run(old,artifact,new,sidecar):
    blob=sidecar.read_bytes();require(sha(blob)==SIDE,'V14_PIN')
    prior={r['game']:r for r in json.loads(blob)['items']};co,refs=history(old,artifact);require(set(prior)==set(co),'COHORT')
    items=[]
    with tempfile.TemporaryDirectory(prefix='mp-v19-readonly-') as td:
        root=Path(td);unpack_new(new,root);version,raw,src=fresh(root,co)
        require(set(raw)==set(co) and set(src)=={(g,k) for g in co for k in ('landing','play-by-play')},'SOURCE_SCOPE')
        for g,c in sorted(co.items()):
            l,p=src[g,'landing'],src[g,'play-by-play']
            for r in (version['receipt'],l['receipt'],p['receipt']):temporal(refs[g]['archived_fetched_at_utc'],r['utc'])
            mp=version['games'][g];d=classify(raw[g],mp,l,p);nhl,_=nhl_events(p);m=match(mp,nhl);res,blocks=audit_residual(mp,nhl,m,p['payload']['plays'])
            verified=seal(g,c,refs[g],d,m,res,blocks,version['receipt'],(l,p));require(verified==prior[g],'V14_REPLAY_MISMATCH')
            rows,nonexact=game_rows(g,raw[g],mp,m,d,p)
            items.append(dict(game=g,cohort=c,diagnostic_route=verified['diagnostic_route'],diagnostic_sha256=verified['diagnostic_sha256'],unmatched_or_nonexact_regulation_rows=nonexact,rows=rows,corrected_xg=None,eligible_for_production=False))
    nine=[i for i in items if i['game'] in NINE];orig=[i for i in items if i['cohort']=='original_rejected'];ctrl=[i for i in items if i['cohort']=='recent_verified_control']
    require(len(nine)==9 and all(i['diagnostic_route']=='HOLD_STRUCTURAL_LABEL_SHADOW_ONLY' for i in nine),'NINE_BIND')
    # Compact on-disk detail: all exact REG rows with context/type class
    # disagreement, outcome-class conflict, or a previous v11 exposure; full
    # population denominators are retained in each game's summary.
    detail=[]
    for i in items:
        d={k:v for k,v in i.items() if k!='rows'};d['summary']=summarize([i])
        d['flagged_or_context_hypothesis_rows']=[r for r in i['rows'] if r['union_evidence_flag'] or r['v11_exposure_reasons'] or r['context_state'] not in (AGREE,DIFF)]
        detail.append(d)
    return dict(schema='NHL-MP-PRE-SHOT-CONTEXT-TEST-ONLY-v1',scope='TEST_ONLY',original_artifact_sha256=ORIGINAL,fresh_archive_sha256=NEW,v14_sidecar_sha256=SIDE,v14_replay_count=len(items),
                nine=summarize(nine),original_34=summarize(orig),control_7=summarize(ctrl),items=detail,corrected_xg=None,new_accepted=0,production_approved=False,source_requests=0,odds_papi_credits=0)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('old','artifact','new','sidecar','out'):p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args();require(a.out.name.endswith('_TEST_ONLY.json') and not {'data','.github'}&set(a.out.resolve().parts),'OUTPUT_NOT_TEST_ONLY')
    r=run(a.old,a.artifact,a.new,a.sidecar)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:r[k] for k in ('nine','original_34','control_7')},indent=2))
