"""TEST_ONLY: exact decimal xG exposure and conditional scenario intervals, not a rescore."""
import argparse,csv,json,sys,tempfile
from pathlib import Path
from decimal import Decimal as D
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v14' if (HERE.parent/'xg-v14').exists() else 'v14')))
from sidecar import history,unpack_new,seal,ORIGINAL,NEW
from compare import fresh
from audit41 import classify,match,nhl_events,dec
from residual import audit_residual
from detector import require,sha,canonical,temporal
SIDE='56f50d2c35d033033cd0326f2447c9a59eab869b04010232312e3adfea69dd56'
ZERO=D(0)
NINE={2026020445,2026020447,2026020450,2026020451,2026020458,2026020459,2026020528,2026020540,2026020542}

def total(rows,ids):
    return sum((rows[i]['xg'] for i in ids),ZERO)
def interval(removed,unknown):
    # All unknown probabilities are independently allowed in [0,1].
    require(removed>=ZERO and type(unknown) is int and unknown>=0,'INVALID_SCENARIO')
    return [dec(-removed),dec(D(unknown)-removed)]
def combine(a,b,subtract=False):
    x,y=map(D,a);u,v=map(D,b)
    return [dec(x-v if subtract else x+u),dec(y-u if subtract else y+v)]
def bounds(mp,nhl,m,diag,t):
    left={i for i,p in mp.items() if p['period']<=3 and p['team']==t}
    right={i for i,p in nhl.items() if p['period']<=3 and p['team']==t and p['event']!='BLOCK'}
    exact=[p for p in m['pairs'] if p['mode']=='EXACT_UNIQUE_PHYSICAL' and p['left'] in left and p['right'] in right]
    linked_l={p['left'] for p in exact};linked_r={p['right'] for p in exact}
    require(len(exact)==len(linked_l)==len(linked_r),'EXACT_BIJECTION')
    dropped=left-linked_l;unscored=right-linked_r
    require(all(p['xg'].is_finite() and ZERO<=p['xg']<=1 for p in (mp[i] for i in left)),'PUBLISHED_XG_DOMAIN')
    exposure={x['id']:x for x in diag['exposure'] if x['team']==t}
    require(set(exposure)<=left and all(D(x['xg'])==mp[i]['xg'] for i,x in exposure.items()),'EXPOSURE_BIND')
    # The source-aligned hypothetical event universe removes every MP attempt
    # not uniquely physically matched to an unblocked official attempt and
    # includes every unlinked official unblocked attempt. Near matches are
    # never promoted; one removed plus one unknown, not counted as two new shots.
    exposed_exact=linked_l&set(exposure)
    retained=total(mp,linked_l);removed=total(mp,dropped);sensitive=total(mp,exposed_exact);published=total(mp,left)
    require(published==retained+removed,'XG_PARTITION')
    require(published==D(diag['published_reg_xg'][t]),'PUBLISHED_XG_BIND')
    scenario_a=interval(removed,len(unscored))
    scenario_b=interval(removed+sensitive,len(unscored)+len(exposed_exact))
    require(D(scenario_b[0])<=D(scenario_a[0])<=D(scenario_a[1])<=D(scenario_b[1]),'SCENARIO_NESTING')
    return dict(team=t,published_reg_xg_observed=dec(published),published_mp_attempts=len(left),official_pbp_unblocked_attempts=len(right),
                exact_unique_unblocked_pairs=len(exact),mp_without_exact_unblocked_match_ids=sorted(dropped),nhl_without_exact_unblocked_match_ids=sorted(unscored),
                mp_without_exact_unblocked_match_published_xg=dec(removed),exact_exposed_mp_ids=sorted(exposed_exact),
                exact_exposed_published_xg=dec(sensitive),observed_flagged_mp_ids=sorted(exposure),observed_flagged_published_xg=dec(total(mp,set(exposure))),
                observed_exposure_or_coverage_union_mp_ids=sorted(dropped|set(exposure)),observed_exposure_or_coverage_union_xg=dec(total(mp,dropped|set(exposure))),
                count_alignment_only_conditional_delta_interval=scenario_a,count_alignment_plus_flagged_exact_rescore_conditional_delta_interval=scenario_b,
                corrected_xg=None)

def summary(items):
    teams=[t for g in items for t in g['teams']]
    ans=dict(games=len(items),team_observations=len(teams),published_reg_xg=dec(sum((D(t['published_reg_xg_observed']) for t in teams),ZERO)),
             mp_without_exact_unblocked_match=sum(len(t['mp_without_exact_unblocked_match_ids']) for t in teams),
             nhl_without_exact_unblocked_match=sum(len(t['nhl_without_exact_unblocked_match_ids']) for t in teams),
             mp_without_exact_unblocked_match_published_xg=dec(sum((D(t['mp_without_exact_unblocked_match_published_xg']) for t in teams),ZERO)),
             exact_exposed_rows=sum(len(t['exact_exposed_mp_ids']) for t in teams),
             exact_exposed_published_xg=dec(sum((D(t['exact_exposed_published_xg']) for t in teams),ZERO)),
             observed_flagged_rows=sum(len(t['observed_flagged_mp_ids']) for t in teams),
             observed_flagged_published_xg=dec(sum((D(t['observed_flagged_published_xg']) for t in teams),ZERO)),
             exposure_or_coverage_union_rows=sum(len(t['observed_exposure_or_coverage_union_mp_ids']) for t in teams),
             exposure_or_coverage_union_published_xg=dec(sum((D(t['observed_exposure_or_coverage_union_xg']) for t in teams),ZERO)),
             games_zero_count_alignment_delta=sum(all(t['count_alignment_only_conditional_delta_interval']==['0','0'] for t in g['teams']) for g in items),
             games_nonzero_flagged_scenario_width=sum(any(D(t['count_alignment_plus_flagged_exact_rescore_conditional_delta_interval'][1])!=D(t['count_alignment_plus_flagged_exact_rescore_conditional_delta_interval'][0]) for t in g['teams']) for g in items))
    ans['exposure_or_coverage_union_share_pct']=dec((100*D(ans['exposure_or_coverage_union_published_xg'])/D(ans['published_reg_xg'])).quantize(D('.0001'))) if D(ans['published_reg_xg']) else None
    return ans

def run(old,artifact,new,sidecar):
    blob=sidecar.read_bytes();require(sha(blob)==SIDE,'V14_PIN')
    prior={r['game']:r for r in json.loads(blob)['items']};co,refs=history(old,artifact);require(set(prior)==set(co),'COHORT')
    items=[]
    with tempfile.TemporaryDirectory(prefix='mp-v18-readonly-') as td:
        root=Path(td);unpack_new(new,root);version,raw,src=fresh(root,co)
        require(set(raw)==set(co) and set(src)=={(g,k) for g in co for k in ('landing','play-by-play')},'SOURCE_SCOPE')
        for g,c in sorted(co.items()):
            l,p=src[g,'landing'],src[g,'play-by-play']
            for r in (version['receipt'],l['receipt'],p['receipt']):temporal(refs[g]['archived_fetched_at_utc'],r['utc'])
            mp=version['games'][g];d=classify(raw[g],mp,l,p);nhl,_=nhl_events(p);m=match(mp,nhl);res,blocks=audit_residual(mp,nhl,m,p['payload']['plays'])
            verified=seal(g,c,refs[g],d,m,res,blocks,version['receipt'],(l,p));require(verified==prior[g],'V14_REPLAY_MISMATCH')
            teams=[bounds(mp,nhl,m,d,t) for t in p['teams']]
            a,b=teams;key='count_alignment_plus_flagged_exact_rescore_conditional_delta_interval'
            item=dict(game=g,cohort=c,diagnostic_route=verified['diagnostic_route'],reason_codes=verified['reason_codes'],
                      official_endpoint_conflict=not d['all_official_full_sog_agree'],scenario_evidence_scope='PBP_ONLY_OFFICIAL_CONFLICT' if not d['all_official_full_sog_agree'] else 'PBP_EVENT_UNIVERSE_CONDITIONAL',
                      teams=teams,game_total_delta_interval_conditional=combine(a[key],b[key]),home_minus_away_delta_interval_conditional=combine(a[key],b[key],True),
                      diagnostic_sha256=verified['diagnostic_sha256'],corrected_xg=None,eligible_for_production=False,auto_accept=False)
            items.append(item)
    orig=[i for i in items if i['cohort']=='original_rejected'];controls=[i for i in items if i['cohort']=='recent_verified_control']
    require(len(orig)==34 and len(controls)==7 and {i['game'] for i in orig if i['diagnostic_route']=='HOLD_STRUCTURAL_LABEL_SHADOW_ONLY'}==NINE,'NINE_BIND')
    groups={r:summary([i for i in orig if i['diagnostic_route']==r]) for r in sorted({i['diagnostic_route'] for i in orig})}
    return dict(schema='NHL-MP-XG-CONDITIONAL-SENSITIVITY-TEST-ONLY-v1',scope='TEST_ONLY',original_artifact_sha256=ORIGINAL,fresh_archive_sha256=NEW,v14_sidecar_sha256=SIDE,v14_replay_count=len(items),
                original_34=summary(orig),control_7=summary(controls),original_groups=groups,items=items,corrected_xg=None,new_accepted=0,production_approved=False,source_requests=0,odds_papi_credits=0)

def write_csv(p,report):
    fields='game cohort diagnostic_route scenario_evidence_scope team published_reg_xg_observed published_mp_attempts official_pbp_unblocked_attempts exact_unique_unblocked_pairs mp_without_exact_unblocked_match_count nhl_without_exact_unblocked_match_count mp_without_exact_unblocked_match_published_xg exact_exposed_count exact_exposed_published_xg observed_exposure_or_coverage_union_xg count_only_delta_low count_only_delta_high flagged_rescore_delta_low flagged_rescore_delta_high'.split()
    with p.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for g in report['items']:
            for t in g['teams']:
                d={k:g[k] for k in ('game','cohort','diagnostic_route','scenario_evidence_scope')};d.update({k:v for k,v in t.items() if k in fields})
                d.update(mp_without_exact_unblocked_match_count=len(t['mp_without_exact_unblocked_match_ids']),nhl_without_exact_unblocked_match_count=len(t['nhl_without_exact_unblocked_match_ids']),exact_exposed_count=len(t['exact_exposed_mp_ids']))
                d['count_only_delta_low'],d['count_only_delta_high']=t['count_alignment_only_conditional_delta_interval'];d['flagged_rescore_delta_low'],d['flagged_rescore_delta_high']=t['count_alignment_plus_flagged_exact_rescore_conditional_delta_interval'];w.writerow(d)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('old','artifact','new','sidecar','out','csv'):p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args()
    require(a.out.name.endswith('_TEST_ONLY.json') and a.csv.name.endswith('_TEST_ONLY.csv') and not any({'data','.github'}&set(v.resolve().parts) for v in (a.out,a.csv)), 'OUTPUT_NOT_TEST_ONLY')
    r=run(a.old,a.artifact,a.new,a.sidecar)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    write_csv(a.csv,r)
    print(json.dumps({k:r[k] for k in ('original_34','control_7','original_groups')},indent=2))
