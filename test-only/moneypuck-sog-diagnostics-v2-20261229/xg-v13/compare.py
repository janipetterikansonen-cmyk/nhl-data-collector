"""TEST_ONLY: independent fresh 31 Dec comparison, no xG reconstruction."""
import argparse,csv,io,json,sys,zipfile
from pathlib import Path
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v12' if (HERE.parent/'xg-v12').exists() else 'v12')))
from residual import audit_residual
from audit41 import load,classify,match,nhl_events
from detector import checked_bytes,mp_version,mp_row,mp_delta,require,sha,canonical,nhl_payload,temporal,official_delta
def fresh(root,co):
    mr=json.loads((root/'mp-receipt.json').read_text());b=checked_bytes((root/'shots_2026.zip').read_bytes(),mr);v=mp_version(b,mr);raw=defaultdict(dict)
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        with z.open(z.namelist()[0]) as f:
            for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig')):
                k,_=mp_row(r)
                if k[0] in co:raw[k[0]][k[1]]=r
    src={}
    for r in json.loads((root/'receipts.json').read_text()):
        g,k=r['game'],r['kind'];require(g in co and (g,k) not in src,'SCOPE')
        src[g,k]=nhl_payload((root/f'{g}-{k}.json').read_bytes(),r)
    return v,raw,src
def event_changes(a,b):
    # NHL event IDs bind the same game's consecutive versions; no reliance on MP IDs.
    x={e['eventId']:e for e in a['payload']['plays']};y={e['eventId']:e for e in b['payload']['plays']}
    require(len(x)==len(a['payload']['plays']) and len(y)==len(b['payload']['plays']),'EVENT_ID_DUP')
    relevant={'shot-on-goal','missed-shot','blocked-shot','goal'}
    rows=[]
    for i in sorted(x.keys()|y.keys()):
        u,v=x.get(i),y.get(i)
        if u==v or not any(e and e['typeDescKey'] in relevant for e in (u,v)):continue
        def project(e):
            if not e:return None
            d=e.get('details',{})
            return dict(type=e['typeDescKey'],period=e['periodDescriptor'],clock=e['timeInPeriod'],coordinates=[d.get('xCoord'),d.get('yCoord')],player=d.get('shootingPlayerId',d.get('scoringPlayerId')),owner=d.get('eventOwnerTeamId'),shotType=d.get('shotType'),reason=d.get('reason'))
        p,q=project(u),project(v)
        rows.append(dict(id=i,before=p,after=q,physical_or_class_or_type_change=p!=q))
    return rows
def residual_status(mp,p):
    nhl,_=nhl_events(p);m=match(mp,nhl);r,b=audit_residual(mp,nhl,m,p['payload']['plays'])
    return dict(residual_nhl_reg=len(r),one_field_hypotheses=sum(x['status']=='ONE_FIELD_UNIQUE_CONTEXT_HYPOTHESIS' for x in r),residual_ids=[x['nhl_id'] for x in r],block_hypotheses=len(b))
def run(old,root):
    co,a,ra,u=load(old);b,rb,v=fresh(root,co)
    delta=mp_delta(a,b);season=Counter()
    for z in delta.values():season.update(z['counts'])
    games={};sums={}
    for g,c in sorted(co.items()):
        z=delta.get(g);d=dict(cohort=c,mp_delta=z,mp_raw_row_equal=ra.get(g)==rb.get(g),corrected_xg=None,status='HOLD_TEST_ONLY',production_approved=False)
        if (g,'landing') not in v or (g,'play-by-play') not in v or g not in b['games']:
            d['evidence_gap']='FRESH_SOURCE_MISSING';games[g]=d;continue
        l0,p0=u[g,'landing'],u[g,'play-by-play'];l1,p1=v[g,'landing'],v[g,'play-by-play']
        d['nhl_receipts']=[l1['receipt'],p1['receipt']]
        d['official']={k:official_delta(u[g,k],v[g,k]) for k in ('landing','play-by-play')}
        d['official_shot_event_changes']=event_changes(p0,p1)
        try:
            olddiag=classify(ra[g],a['games'][g],l0,p0);newdiag=classify(rb[g],b['games'][g],l1,p1)
            def slim(i):return {k:i[k] for k in ('reg_mp_rows','reg_nhl_unblocked','complete_reg_exact_unblocked_mapping','all_official_full_sog_agree','shadow_reg_sog_matches','label_only_structural_candidate','exposure_counts','union_exposure_xg','published_reg_xg','sog')}
            d['before']=slim(olddiag);d['after']=slim(newdiag);d['diagnostic_changed']=olddiag!=newdiag
            d['residual_before']=residual_status(a['games'][g],p0);d['residual_after']=residual_status(b['games'][g],p1)
        except (ValueError,TypeError,KeyError,ArithmeticError) as e:
            d['diagnostic_error']=f'{type(e).__name__}: {e}'
        games[g]=d
    for c in sorted(set(co.values())):
        gs=[d for d in games.values() if d['cohort']==c];ok=[d for d in gs if 'after' in d]
        sums[c]=dict(games=len(gs),completed=len(ok),mp_rows_identical=sum(d['mp_raw_row_equal'] for d in gs),mp_games_xg_value_change=sum(bool(d['mp_delta'] and d['mp_delta']['counts'].get('xg_value_changed')) for d in gs),official_sog_revision_games=sum(any(i['sog_changed'] for i in d.get('official',{}).values()) for d in gs),official_shot_event_change_games=sum(any(i['physical_or_class_or_type_change'] for i in d.get('official_shot_event_changes',[])) for d in gs),diagnostics_changed=sum(d['diagnostic_changed'] for d in ok),structural_before=sum(d['before']['label_only_structural_candidate'] for d in ok),structural_after=sum(d['after']['label_only_structural_candidate'] for d in ok),residual_nhl_reg_before=sum(d['residual_before']['residual_nhl_reg'] for d in ok),residual_nhl_reg_after=sum(d['residual_after']['residual_nhl_reg'] for d in ok))
    return dict(scope='TEST_ONLY',old_mp=a['receipt'],new_mp=b['receipt'],season_before_rows=len(a['rows']),season_after_rows=len(b['rows']),season_row_categories=dict(season),fresh_nhl_receipts=len(v),summary=sums,games=games,corrected_xg=None,new_accepted=0,production_approved=False,odds_papi_credits=0)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--old',type=Path,required=True);p.add_argument('--fresh',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=run(a.old,a.fresh)
    with a.out.open('x') as f:json.dump(r,f,separators=(',',':'),allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k!='games'},indent=2))
