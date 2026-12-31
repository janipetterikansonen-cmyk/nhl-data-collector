"""TEST_ONLY residual event hypothesis audit. No promotion or xG substitution."""
import argparse,json,sys
from pathlib import Path
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v11' if (HERE.parent/'xg-v11').exists() else 'v11')))
from audit41 import load,classify,match,nhl_events,dec
from detector import require,sha,canonical

def relation(a,b):
    p,q=a['physical'],b['physical']
    if p[0]!=q[0] or p[2]!=q[2]:return None
    dt=abs(p[1]-q[1]);sameplayer=p[3]==q[3];samecoords=p[4:]==q[4:]
    if dt==0 and sameplayer and samecoords:return 'EXACT'
    if dt==0 and samecoords:return 'SHOOTER_ONLY'
    if sameplayer and samecoords and 0<dt<=10:return 'CLOCK_ONLY'
    if dt==0 and sameplayer:return 'COORDINATES_ONLY'
    if dt<=5:return 'LOCAL_TIME_MULTI_FIELD'
    return None

def physical(v):
    p=v['physical'];return dict(period=p[0],time=p[1],team=p[2],player=p[3],x=dec(p[4]),y=dec(p[5]),event=v['event'],published_xg=dec(v['xg']))

def audit_residual(mp,nhl,m,ordered):
    idx={e['eventId']:i for i,e in enumerate(ordered)};require(len(idx)==len(ordered) and all(ordered[i]['sortOrder']<ordered[i+1]['sortOrder'] for i in range(len(ordered)-1)),'ORDER')
    exact={p['left']:p['right'] for p in m['pairs'] if p['mode']=='EXACT_UNIQUE_PHYSICAL'}
    fixed_right={j:i for i,j in exact.items()}
    near={p['left']:p['right'] for p in m['pairs'] if p['mode']!='EXACT_UNIQUE_PHYSICAL'}
    targets=[p['id'] for p in m['unmatched_right'] if p['period']<=3 and p['event']!='BLOCK']
    reg_left=[p['id'] for p in m['unmatched_left'] if p['period']<=3]
    strong={'CLOCK_ONLY','SHOOTER_ONLY','COORDINATES_ONLY','EXACT'}
    forward=defaultdict(list);reverse=defaultdict(list)
    for i,a in sorted(mp.items()):
        for j,b in sorted(nhl.items()):
            r=relation(a,b)
            if r:
                forward[i].append((j,r));reverse[j].append((i,r))
    def context(i,j):
        period=nhl[j]['period'];anchors=sorted((idx[r],l,r) for l,r in exact.items() if nhl[r]['period']==period)
        prev=next((x for x in reversed(anchors) if x[0]<idx[j]),None);nxt=next((x for x in anchors if x[0]>idx[j]),None)
        between=bool(prev and nxt and prev[1]<i<nxt[1])
        residual_mp_in_bracket=[k for k in reg_left if prev and nxt and prev[1]<k<nxt[1] and mp[k]['period']==period]
        residual_nhl_in_bracket=[k for k in targets if prev and nxt and prev[0]<idx[k]<nxt[0] and nhl[k]['period']==period]
        return dict(previous_exact_anchor=None if prev is None else {'mp':prev[1],'nhl':prev[2]},next_exact_anchor=None if nxt is None else {'mp':nxt[1],'nhl':nxt[2]},mp_inside_exact_bracket=between,residual_mp_in_bracket=residual_mp_in_bracket,residual_nhl_in_bracket=residual_nhl_in_bracket)
    result=[]
    for j in sorted(targets):
        options=[]
        for i,r in reverse[j]:
            ctx=context(i,j)
            competing_m=[a for a,t in reverse[j] if t in strong and a!=i]
            competing_n=[b for b,t in forward[i] if t in strong and b!=j]
            free=i not in exact and i not in near
            # Explicit one-field identity hypothesis; no actual pairing change.
            supported=free and r in strong-{'EXACT'} and not competing_m and not competing_n and ctx['mp_inside_exact_bracket'] and ctx['residual_mp_in_bracket']==[i] and ctx['residual_nhl_in_bracket']==[j]
            options.append(dict(mp_id=i,relation=r,mp=physical(mp[i]),occupied_exact=exact.get(i),occupied_near=near.get(i),other_strong_mp_candidates=[dict(id=k,physical=physical(mp[k]),occupied_exact=exact.get(k)) for k in competing_m],other_strong_nhl_candidates=[dict(id=k,physical=physical(nhl[k]),occupied_exact_mp=fixed_right.get(k)) for k in competing_n],context=ctx,one_field_unique_context_hypothesis=supported))
        avail=[p for p in options if p['occupied_exact'] is None and p['occupied_near'] is None]
        supported=[p for p in options if p['one_field_unique_context_hypothesis']]
        reason='ONE_FIELD_UNIQUE_CONTEXT_HYPOTHESIS' if len(supported)==1 else 'UNRESOLVED_FREE_CANDIDATES' if avail else 'ONLY_OCCUPIED_CANDIDATES' if options else 'NO_CANDIDATE_WITHIN_RULES'
        result.append(dict(nhl_id=j,nhl=physical(nhl[j]),status=reason,candidates=options,accepted_match=None,corrected_xg=None))
    # Extra MP rows that may correspond to blocked shots are separate.
    blocks=[]
    for i in reg_left:
        for j,r in forward[i]:
            if nhl[j]['event']=='BLOCK' and j not in fixed_right and r in strong:
                blocks.append(dict(mp_id=i,mp=physical(mp[i]),nhl_id=j,nhl=physical(nhl[j]),relation=r,context=context(i,j),status='BLOCK_HYPOTHESIS_ONLY',corrected_xg=None))
    return result,blocks

def run(path):
    co,version,raw,src=load(path);games={};counts=Counter();potential=[]
    for g,c in sorted(co.items()):
        l,p=src[g,'landing'],src[g,'play-by-play'];nhl,_=nhl_events(p);mp=version['games'][g];m=match(mp,nhl)
        base=classify(raw[g],mp,l,p);rows,blocks=audit_residual(mp,nhl,m,p['payload']['plays'])
        # Test-only counterfactual count/coverage check: only unique context hypotheses
        # with matching classes; only when collectively removing all residual REG pairs.
        hypotheses=[(r['nhl_id'],a['mp_id']) for r in rows for a in r['candidates'] if a['one_field_unique_context_hypothesis'] and nhl[r['nhl_id']]['event']==mp[a['mp_id']]['event']]
        rem_m={p['id'] for p in m['unmatched_left'] if p['period']<=3}
        rem_n={p['id'] for p in m['unmatched_right'] if p['period']<=3 and p['event']!='BLOCK'}
        near_reg=[p for p in m['pairs'] if p['period']<=3 and p['mode']!='EXACT_UNIQUE_PHYSICAL']
        incompatible_reg=[p for p in m['pairs'] if p['period']<=3 and (p['right_class']=='BLOCK' or p['class_conflict'] and {p['left_class'],p['right_class']}!={'SHOT','MISS'})]
        candidate=bool(hypotheses and len({i for j,i in hypotheses})==len(hypotheses)==len({j for j,i in hypotheses}) and rem_m=={i for j,i in hypotheses} and rem_n=={j for j,i in hypotheses} and not near_reg and not incompatible_reg and base['all_official_full_sog_agree'] and base['shadow_reg_sog_matches'])
        if c=='original_rejected':
            counts.update(r['status'] for r in rows);counts['residual_nhl_reg']+=len(rows);counts['block_hypotheses']+=len(blocks);counts['near_reg_already_reported']+=len(near_reg)
            if candidate:potential.append(g)
        games[g]=dict(cohort=c,nhl_receipts=[l['receipt'],p['receipt']],residual_nhl=rows,block_hypotheses=blocks,existing_near_reg=near_reg,reg_unmatched_mp=sorted(rem_m),counterfactual_only_same_class_complete=candidate,base_structural_candidate=base['label_only_structural_candidate'],corrected_xg=None,status='HOLD_TEST_ONLY',production_approved=False)
    return dict(scope='TEST_ONLY',archive_sha256=sha(path.read_bytes()),mp_receipt=version['receipt'],original_34_counts=dict(counts),hypothetical_additional_games=potential,games=games,accepted_matches=0,new_accepted=0,corrected_xg=None,production_approved=False,odds_papi_credits=0)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=run(a.archive)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(r['original_34_counts'],r['hypothetical_additional_games'])
