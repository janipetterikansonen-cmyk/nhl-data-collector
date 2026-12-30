"""Offline diagnostic only. Never repairs xG, accepts games or edits source material."""
import argparse, json, pathlib, sys, tempfile
from collections import Counter
from decimal import Decimal
PARENT=pathlib.Path(__file__).resolve().parent.parent
sys.path[:0]=[str(PARENT),str(PARENT/'event-v3')]
from replay import verify_and_read, MP_SHA, run as regression
from baseline import load_shots, team
from resolver import parse_mp, parse_nhl, exact, require, integer, check_unique, resolve
IDS={2026020445,2026020447,2026020450,2026020451,2026020458,2026020459,2026020528,2026020540,2026020542}
TYPES={'WRIST':'wrist','SNAP':'snap','SLAP':'slap','TIP':'tip-in','BACK':'backhand','DEFL':'deflected','WRAP':'wrap-around'}
D=Decimal
def mass(rows):return str(sum((e['xg'] for e in rows),D(0)))
def exposed(pairs, ids):return mass([a for a,b in pairs if a['uid'] in ids])
def previous_matches(prev, cur):
    try:
        return (integer(prev['period'])==integer(cur['period']) and integer(prev['id'])<integer(cur['id'])
            and integer(cur['time'])-integer(prev['time'])==integer(cur['timeSinceLastEvent'])
            and integer(prev['playerNumThatDidEvent'])==integer(cur['playerNumThatDidLastEvent'])
            and prev['team']==cur['lastEventTeam'] and prev['event']==cur['lastEventCategory']
            and integer(prev['xCord'])==integer(cur['lastEventxCord'])
            and integer(prev['yCord'])==integer(cur['lastEventyCord']))
    except (ValueError, KeyError, TypeError):return False
def predecessor(cur, raw, links, nhl_previous):
    lookup=[p for p in raw if previous_matches(p,cur)]
    if len(lookup)!=1:return None
    p=lookup[0]['shotID'];c=cur['shotID']
    if p not in links or c not in links:return None
    if nhl_previous.get(links[c]['uid'])!=links[p]['uid']:return None
    return p
def overtime(raw,j):
    m=[];n=[]
    for r in raw:
        if integer(r['period'])!=4:continue
        m.append(dict(uid=r['shotID'],order=integer(r['id']),period=4,time=integer(r['time']),team=team(r['teamCode']),player=integer(r['shooterPlayerId']),x=integer(r['xCord']),y=integer(r['yCord']),event=r['event']))
    ts={j[k]['id']:team(j[k]['abbrev']) for k in ('homeTeam','awayTeam')}
    event={'shot-on-goal':'SHOT','missed-shot':'MISS','goal':'GOAL'}
    for r in j['plays']:
        if r['periodDescriptor']['periodType']!='OT' or r['typeDescKey'] not in event:continue
        require(r['periodDescriptor']['number']==4,'UNEXPECTED_OT')
        d=r['details'];mm,ss=map(int,r['timeInPeriod'].split(':'))
        n.append(dict(uid=r['eventId'],order=r['sortOrder'],period=4,time=3600+mm*60+ss,team=ts[d['eventOwnerTeamId']],player=d.get('shootingPlayerId',d.get('scoringPlayerId')),x=d['xCoord'],y=d['yCoord'],event=event[r['typeDescKey']]))
    check_unique(m);check_unique(n)
    pairs,mo,no,amb=exact(m,n)
    require(not amb,'OT_AMBIGUITY')
    return dict(exact_pairs=len(pairs),mp_only=mo,nhl_only=no,class_conflicts=[{'mp':a,'nhl':b} for a,b in pairs if a['event']!=b['event']],included_in_regulation_xg=False)
def inspect(raw,j,d,record):
    gid=d['game'];m=parse_mp(raw);n=parse_nhl(j,gid)
    pairs,mo,no,amb=exact(m,[e for e in n if e['event']!='BLOCK'])
    require(not(mo or no or amb),'REG_IDENTITY_DRIFT')
    cls=[(a,b) for a,b in pairs if a['event']!=b['event']]
    require(cls and all({a['event'],b['event']}=={'MISS','SHOT'} for a,b in cls),'CLASS_DRIFT')
    rawreg=[r for r in raw if integer(r['period'])<=3]
    links={a['uid']:b for a,b in pairs}
    ordered=sorted(j['plays'],key=lambda x:x['sortOrder'])
    nhl_prev={b['eventId']:a['eventId'] for a,b in zip(ordered,ordered[1:])}
    byid={a['uid']:a for a,b in pairs}
    classids={a['uid'] for a,b in cls}
    dependencies=[]
    for r in rawreg:
        p=predecessor(r,rawreg,links,nhl_prev)
        if p in classids:
            dependencies.append(dict(predecessor_mp=p,successor_mp=r['shotID'],predecessor_nhl=links[p]['uid'],successor_nhl=links[r['shotID']]['uid'],seconds=integer(r['timeSinceLastEvent']),original_successor_xg=str(byid[r['shotID']]['xg'])))
    type_gaps=[];type_other=[]
    for a,b in pairs:
        if not a['shot_type'] and b['shot_type']:
            type_gaps.append(dict(mp=a['uid'],nhl=b['uid'],mp_type=a['shot_type'],nhl_type=b['shot_type'],original_xg=str(a['xg'])))
        elif TYPES.get(a['shot_type'])!=b['shot_type'] or not a['shot_type']:
            type_other.append(dict(mp=a['uid'],nhl=b['uid'],mp_type=a['shot_type'],nhl_type=b['shot_type']))
    require(not type_other,'UNMAPPED_TYPES')
    prior=d['prior_classification_tracking']
    class_rows=[]
    for a,b in cls:
        old=[p for p in prior if p['key']==[a['period'],a['time'],a['team'],a['jersey']] and p['old_mp']==a['event'] and p['old_nhl_html']==b['event']]
        require(len(old)==1 and D(old[0]['old_mp_xg'])==a['xg'],'PRIOR_XG_DRIFT')
        class_rows.append(dict(mp=a['uid'],nhl=b['uid'],team=a['team'],period=a['period'],time=a['time'],mp_class=a['event'],nhl_class=b['event'],original_xg=str(a['xg']),prior_original_xg_equal=True,shot_type_equal=TYPES.get(a['shot_type'])==b['shot_type']))
    teams=d['teams']
    orig={t:mass([a for a,b in pairs if a['team']==t]) for t in teams}
    relabel={t:d['full_mp_sog'][t]+sum(int(b['event']=='SHOT')-int(a['event']=='SHOT') for a,b in cls if a['team']==t) for t in teams}
    target={team(record['official_payload'][k]['abbrev']):record['official_payload'][k]['sog'] for k in ('homeTeam','awayTeam')}
    ot=overtime(raw,j)
    union=classids|{x['successor_mp'] for x in dependencies}|{x['mp'] for x in type_gaps}
    return dict(game=gid,teams=teams,reg_exact_pairs=len(pairs),class_conflicts=class_rows,successor_dependencies=dependencies,shot_type_gaps=type_gaps,
        original_xg_60=orig,original_xg_total=mass(m),class_original_xg=exposed(pairs,classids),
        successor_original_xg=exposed(pairs,{x['successor_mp'] for x in dependencies}),type_gap_original_xg=exposed(pairs,{x['mp'] for x in type_gaps}),
        exposed_unique_rows=len(union),exposed_original_xg=exposed(pairs,union),
        full_mp_sog=d['full_mp_sog'],hypothetical_full_sog=relabel,nhl_morning_pbp_sog=d['full_pbp_sog'],nhl_morning_landing_sog=d['full_landing_sog'],target_afternoon_sog=target,
        class_only_full_sog_matches_target=(relabel==target),class_only_full_sog_matches_morning=(relabel==d['full_pbp_sog']==d['full_landing_sog']),
        overtime=ot, relabel_only_xg_delta='0',candidate_correction_xg=None,production_approved=False,status='HOLD')
def run(archive,projection):
    p=json.loads(projection.read_text())
    records={r['nhl_game_id']:r for r in p['records']};games=[]
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);blob,detail,manifest=verify_and_read(archive,root)
        mp=load_shots(blob,{d['game'] for d in detail})
        found=set()
        for d in detail:
            gid=d['game']
            j=json.loads((root/'fresh'/f'{gid}-play-by-play.json').read_text())
            if d['cohort']=='original_rejected' and resolve(parse_mp(mp[gid]),parse_nhl(j,gid))['sog_accounting']['class_only_explains_all_event_differences']:
                found.add(gid);games.append(inspect(mp[gid],j,d,records[gid]))
        require(found==IDS,'NINE_GAME_COHORT_DRIFT')
    games.sort(key=lambda g:g['game'])
    rr=regression(archive,projection)
    require(rr['all_195']['legacy_candidate_equal']==195 and rr['actual_archived_xg_exact']==160,'BASELINE_REGRESSION')
    counts=Counter(x['mp_class']+'->'+x['nhl_class'] for g in games for x in g['class_conflicts'])
    totals={k:str(sum((D(g[k]) for g in games),D(0))) for k in ('original_xg_total','class_original_xg','successor_original_xg','type_gap_original_xg','exposed_original_xg')}
    return dict(scope='TEST_ONLY',source_sha256=MP_SHA,target_source_sha256=p['source_sha256'],exact_target_source_available=False,manifest_verified=manifest,reg_exact_pairs=sum(g['reg_exact_pairs'] for g in games),class_counts=dict(counts),successors=sum(len(g['successor_dependencies']) for g in games),type_gaps=sum(len(g['shot_type_gaps']) for g in games),exposed_unique_rows=sum(g['exposed_unique_rows'] for g in games),totals=totals,full_sog_target_matches=sum(g['class_only_full_sog_matches_target'] for g in games),full_sog_morning_matches=sum(g['class_only_full_sog_matches_morning'] for g in games),baseline_195_equal=195,actual_archived_xg_exact=160,new_accepted=0,production_approved=False,odds_papi_credits=0,games=games)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('archive','projection','out'):p.add_argument('--'+arg,type=pathlib.Path,required=True)
    a=p.parse_args();result=run(a.archive,a.projection)
    with a.out.open('x') as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='games'},indent=2))
