"""TEST_ONLY: validate published xG and identify feature exposure, never re-score."""
import argparse,csv,io,json,sys,zipfile
from pathlib import Path
from decimal import Decimal as D
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v9' if (HERE.parent/'xg-v9').exists() else 'v9')))
from realign import match,nhl_events,stamp,dec,CLASS
from detector import checked_bytes,mp_row,mp_version,require,sha,canonical,temporal,abbr
from compare_cli import nhl_dir
TYPES={'WRIST':'wrist','SNAP':'snap','SLAP':'slap','TIP':'tip-in','BACK':'backhand','DEFL':'deflected','WRAP':'wrap-around'}
NINE={2026020445,2026020447,2026020450,2026020451,2026020458,2026020459,2026020528,2026020540,2026020542}
FIELDS={'lastEventCategory','lastEventTeam','lastEventxCord','lastEventyCord','timeSinceLastEvent','shotWasOnGoal','shotType','shotRebound','shotGeneratedRebound','shotAngle','shotDistance','arenaAdjustedShotDistance','distanceFromLastEvent','speedFromLastEvent','shotAnglePlusRebound','shotAnglePlusReboundSpeed','shotAngleReboundRoyalRoad'}
SOG={'SHOT','GOAL'}

def read_mp(root,name):
    receipt=json.loads((root/(name+'.json')).read_text());blob=checked_bytes((root/(name+'.zip')).read_bytes(),receipt)
    # Reuse full-season validation for schema, game identity, finite xG, duplicate keys.
    version=mp_version(blob,receipt);raw=defaultdict(dict);blank_counts=Counter()
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        with z.open(z.namelist()[0]) as f:
            reader=csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig'));require(FIELDS<=set(reader.fieldnames),'MP_FEATURE_SCHEMA')
            for r in reader:
                k,m=mp_row(r)
                if r['shotType']=='':blank_counts['blank']+=1
                else:blank_counts['known_or_nonblank']+=1
                if k[0] in NINE:
                    require(k[1] not in raw[k[0]],'DUP_TARGET_ROW');raw[k[0]][k[1]]=r
    require(set(raw)==NINE,'MP_NINE_SCOPE')
    return version,raw,dict(blank_counts)

def observed_sog(row):
    x=D(row['shotWasOnGoal']);require(x in (0,1) and x==int(row['event'] in SOG),'MP_OBSERVED_SOG_CONFLICT')
    return int(x)

def type_status(mp,official):
    if not mp:return 'MP_TYPE_BLANK' if official else 'BOTH_TYPE_MISSING'
    if not official:return 'NHL_TYPE_MISSING'
    if mp not in TYPES:return 'UNMAPPED_MP_TYPE'
    return 'AGREE' if TYPES[mp]==official else 'TYPE_CONFLICT'

def successor_link(prior,successor,prior_official,successor_official,ordered,indices,home,away):
    # No class substitution unless independently all linkage details prove the prior event.
    a,b=prior_official['eventId'],successor_official['eventId']
    require(a in indices and b in indices and indices[a]<indices[b],'OFFICIAL_ORDER')
    between=ordered[indices[a]+1:indices[b]]
    checks=dict(same_period=prior['period']==successor['period'],mp_consecutive_id=int(successor['id'])==int(prior['id'])+1,
        nhl_adjacent=not between,prior_category=successor['lastEventCategory']==prior['event'],
        prior_team=successor['lastEventTeam']==('HOME' if abbr(prior['teamCode'])==home else 'AWAY'),
        prior_coords=(D(successor['lastEventxCord']),D(successor['lastEventyCord']))==(D(prior['xCord']),D(prior['yCord'])),
        prior_time=D(successor['timeSinceLastEvent'])==D(successor['time'])-D(prior['time']))
    if all(checks.values()):state='VERIFIED_PREDECESSOR_FEATURE_CONFLICT'
    elif between:state='INTERVENING_OFFICIAL_EVENTS_NO_DIRECT_LINK_PROVED'
    elif not checks['same_period']:state='PERIOD_BOUNDARY_NO_DIRECT_LINK_PROVED'
    else:state='ADJACENT_BUT_FEATURE_LINK_UNPROVED'
    return dict(status=state,checks=checks,intervening_official_events=[dict(id=e['eventId'],type=e['typeDescKey']) for e in between],
        successor_id=int(successor['id']),successor_official_id=b,successor_period=int(successor['period']),successor_team=abbr(successor['teamCode']),successor_published_xg=successor['xGoal'],
        observed_previous_category=successor['lastEventCategory'],official_candidate_previous_category=CLASS[prior_official['typeDescKey']] if all(checks.values()) else None,
        shot_rebound_observed=successor['shotRebound'],previous_event_context={k:successor[k] for k in ('lastEventTeam','lastEventxCord','lastEventyCord','timeSinceLastEvent','distanceFromLastEvent','speedFromLastEvent','shotAnglePlusRebound','shotAnglePlusReboundSpeed','shotAngleReboundRoyalRoad')},
        recomputed_xg=None)

def analyze_game(raw,mp,landing,pbp):
    require(landing['teams']==pbp['teams'],'OFFICIAL_TEAMS')
    events,_=nhl_events(pbp);m=match(mp,events)
    require(not m['unmatched_left'] and all(p['mode']=='EXACT_UNIQUE_PHYSICAL' for p in m['pairs']),'INCOMPLETE_EXACT_MAPPING')
    pairs={p['left']:p for p in m['pairs']};require(set(pairs)==set(raw),'RAW_PAIR_BIND')
    ordered=pbp['payload']['plays'];indices={e['eventId']:i for i,e in enumerate(ordered)}
    require(len(indices)==len(ordered) and all(ordered[i]['sortOrder']<ordered[i+1]['sortOrder'] for i in range(len(ordered)-1)),'PBP_ORDER')
    byid={e['eventId']:e for e in ordered};home,away=pbp['teams'];teams=(home,away);result={}
    classes=[];types=[];succ=[];sog_counts=defaultdict(Counter);xg=defaultdict(D);exposure=defaultdict(Counter);type_counts=Counter();reg_ids=[]
    order=sorted(raw);orderpos={i:n for n,i in enumerate(order)}
    # All regulation shots; retain OT counts for coverage, never include OT xG.
    for i in order:
        r=raw[i];p=pairs[i];n=byid[p['right']];k=p['period'];team=p['team']
        require(observed_sog(r)==int(p['left_class'] in SOG),'MP_CLASS_BIND')
        require(p['right_class'] in ('SHOT','MISS','GOAL'),'BLOCK_MATCH_UNSUPPORTED')
        status=type_status(r['shotType'],n['details'].get('shotType'));type_counts[status]+=1
        if status!='AGREE':
            types.append(dict(id=i,official_id=p['right'],period=k,team=team,mp_type=r['shotType'],nhl_type=n['details'].get('shotType'),status=status,published_xg=r['xGoal'],corrected_xg=None))
            if k<=3:exposure[i]['shot_type_evidence_gap']=1
        if k<=3:
            reg_ids.append(i);sog_counts[team]['mp_reg']+=int(p['left_class'] in SOG);sog_counts[team]['shadow_reg_with_official_class']+=int(p['right_class'] in SOG);xg[team]+=D(r['xGoal'])
        else:
            sog_counts[team]['mp_ot']+=int(p['left_class'] in SOG);sog_counts[team]['shadow_ot_matched_only']+=int(p['right_class'] in SOG)
        if p['class_conflict']:
            require({p['left_class'],p['right_class']}=={'SHOT','MISS'},'UNSUPPORTED_CLASS_TRANSITION')
            record=dict(id=i,official_id=p['right'],period=k,team=team,mp_class=p['left_class'],nhl_class=p['right_class'],
                observed_shotWasOnGoal=observed_sog(r),shadow_shotWasOnGoal=int(p['right_class'] in SOG),published_xg=r['xGoal'],shotType=r['shotType'],
                previous_context={f:r[f] for f in ('lastEventCategory','lastEventTeam','timeSinceLastEvent','lastEventxCord','lastEventyCord','shotRebound','shotAngle','shotDistance','shotGeneratedRebound')},corrected_xg=None)
            classes.append(record)
            if k<=3:exposure[i]['observed_outcome_label_conflict']=1
            q=orderpos[i]+1
            if q<len(order):
                j=order[q];s=successor_link(r,raw[j],n,byid[pairs[j]['right']],ordered,indices,home,away);s.update(prior_id=i,prior_official_id=p['right']);succ.append(s)
                if s['status']=='VERIFIED_PREDECESSOR_FEATURE_CONFLICT' and s['successor_period']<=3:exposure[j]['previous_event_model_feature_conflict']=1
            else:succ.append(dict(prior_id=i,status='NO_NEXT_MP_ATTEMPT'))
    for t in events.values():
        team=t['team'];sog_counts[team]['nhl_reg' if t['period']<=3 else 'nhl_ot']+=int(t['event'] in SOG)
    for i,team in enumerate(teams):
        c=sog_counts[team]
        require(c['nhl_reg']+c['nhl_ot']==landing['sog'][i]==pbp['sog'][i],'SOG_ENDPOINT_CONFLICT')
        c['reg_shadow_matches_nhl']=c['shadow_reg_with_official_class']==c['nhl_reg']
    exposures=[dict(id=i,team=pairs[i]['team'],published_xg=raw[i]['xGoal'],reasons=sorted(tags)) for i,tags in sorted(exposure.items())]
    group_totals=defaultdict(D)
    for row in exposures:
        for reason in row['reasons']:group_totals[reason]+=D(row['published_xg'])
    result.update(teams=list(teams),reg_attempts=len(reg_ids),ot_attempts=len(raw)-len(reg_ids),
        published_reg_xg={team:dec(xg[team]) for team in teams},shadow_sum_frozen_published_reg_xg={team:dec(xg[team]) for team in teams},fixed_score_arithmetic_delta={team:'0' for team in teams},
        sog={team:dict(sog_counts[team]) for team in teams},class_conflicts=classes,successor_checks=succ,shot_type_gaps=types,shot_type_counts=dict(type_counts),
        regulation_exposure=exposures,reg_exposure_by_reason={k:dec(v) for k,v in sorted(group_totals.items())},reg_exposure_union_xg=dec(sum((D(r['published_xg']) for r in exposures),D(0))),
        corrected_xg=None,status='HOLD_TEST_ONLY',production_approved=False)
    return result

def run(root):
    a,rawa,blank_a=read_mp(root,'before');b,rawb,blank_b=read_mp(root,'after');temporal(a['receipt']['utc'],b['receipt']['utc']);require(a['receipt']['url']==b['receipt']['url'],'SOURCE_URL')
    u,v=nhl_dir(root/'before'),nhl_dir(root/'after');require(set(u)==set(v)=={(g,k) for g in NINE for k in ('landing','play-by-play')},'NINE_OFFICIAL_SCOPE')
    out={};totals=Counter();xs=defaultdict(D);counts=Counter()
    for g in sorted(NINE):
        for k in ('landing','play-by-play'):temporal(u[g,k]['receipt']['utc'],v[g,k]['receipt']['utc'])
        before=analyze_game(rawa[g],a['games'][g],u[g,'landing'],u[g,'play-by-play'])
        after=analyze_game(rawb[g],b['games'][g],v[g,'landing'],v[g,'play-by-play'])
        require(before==after,'CHANGED_FEATURE_AUDIT_BETWEEN_SOURCES')
        require(rawa[g]==rawb[g],'CHANGED_TARGET_RAW_ROWS')
        for k in ('reg_attempts','ot_attempts'):totals[k]+=after[k]
        totals['reg_class_conflicts']+=sum(z['period']<=3 for z in after['class_conflicts'])
        totals['verified_successor_feature_conflicts']+=sum(z['status']=='VERIFIED_PREDECESSOR_FEATURE_CONFLICT' and z['successor_period']<=3 for z in after['successor_checks'])
        totals['reg_shot_type_gaps']+=sum(z['period']<=3 for z in after['shot_type_gaps'])
        totals['reg_union_exposed_rows']+=len(after['regulation_exposure'])
        totals['games_reg_shadow_sog_matches_nhl']+=all(z['reg_shadow_matches_nhl'] for z in after['sog'].values())
        totals['raw_rows_all_124_fields_unchanged']+=len(rawa[g]);xs['union']+=D(after['reg_exposure_union_xg'])
        for k,w in after['reg_exposure_by_reason'].items():xs[k]+=D(w)
        counts.update(after['shot_type_counts'])
        out[g]=dict(raw_rows_sha256=sha(canonical(rawb[g])),source_versions_agree=True,source_receipts=[u[g,k]['receipt'] for k in ('landing','play-by-play')]+[v[g,k]['receipt'] for k in ('landing','play-by-play')],**after)
    return dict(scope='TEST_ONLY',source_receipts=[a['receipt'],b['receipt']],whole_season_shot_type_fill_counts=[blank_a,blank_b],totals=dict(totals),shot_type_comparison=dict(counts),
                reg_exposure_xg={k:dec(v) for k,v in sorted(xs.items())},games=out,corrected_xg=None,new_accepted=0,production_approved=False,odds_papi_credits=0)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=run(a.inputs)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k!='games'},indent=2))
