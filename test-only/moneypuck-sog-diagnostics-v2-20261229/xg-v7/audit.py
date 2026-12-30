"""TEST_ONLY: bind historical official SOG to hash-pinned MoneyPuck runs."""
import argparse, hashlib, json, zipfile
from pathlib import Path
BACKUP='6cf6bc7289cca90a6350b2814f6b841f99a3640b2dd296f08ebc3a76286249f1'
PARENT='40b6b8101714de23a3bc68696c38fa1a3da52bf112883dbf36e21d5e6b1e7d68'
OLD='ad3d1a01a4199848af79996fab22537b4a7e7824542416c540cfedfc75258fc8'
NEW='1b9efffa9b744103d12b9bd22dbbcaafac16b7fa99c2b7535f7f7adea02213b9'
PROJECTION='a2e63bd93c0829b0198b5b3b1d433e5aecedd63a3411885f0e9e8e8dc094702f'
def req(c,m):
    if not c:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def pinned(p,h):
    b=p.read_bytes();req(sha(b)==h,'SHA:'+p.name);return b
def read_zip(p,h):
    pinned(p,h);z=zipfile.ZipFile(p);req(z.testzip() is None,'CRC');req(len(z.namelist())==len(set(z.namelist())),'DUP_MEMBER');return z
def project_record(r):
    p=r['official_payload']
    return dict(fixture_id=r['fixture_id'],game=r['nhl_game_id'],status=r['status'],checked_at_utc=r['checked_at_utc'],source_sha256=r['source_sha256'],home_60=r['home_60'],away_60=r['away_60'],periods=r['periods'],home=p['homeTeam']['abbrev'],away=p['awayTeam']['abbrev'],sog=[p['homeTeam']['sog'],p['awayTeam']['sog']],payload_game=p['id'],payload_state=p['gameState'],game_type=p['gameType'],period_type=p['periodDescriptor']['periodType'])
def verify_original(raw,entry,ids):
    b=raw.read_bytes();req(sha(b)==entry['expected']==entry['actual'],'RAW_SHA')
    d=json.loads(b);req(len(d)==entry['record_count'],'ROW_COUNT')
    rows=[project_record(r) for r in d.values() if r.get('nhl_game_id') in ids]
    req(rows==entry['rows'],'PROJECT_DRIFT')
    return True
def valid(r):
    req(r['game']==r['payload_game'] and r['status']=='verified' and r['payload_state']=='OFF' and r['game_type']==2,'NHL_ID_STATE')
    req(r['period_type'] in ('REG','OT','SO') and isinstance(r['home'],str) and isinstance(r['away'],str) and r['home']!=r['away'],'NHL_TEAMS')
    req(len(r['sog'])==2 and all(type(x)==int and x>=0 for x in r['sog']),'NHL_SOG')
    return r
def changed_counts(rows):return len({tuple(r['sog']) for r in rows})>1
def run(projection,backup,parent,old,new,local_originals=None):
    projections=json.loads(pinned(projection,PROJECTION));prev=json.loads(pinned(parent,PARENT));gids={g['game'] for g in prev['games']}
    with read_zip(backup,BACKUP) as z:snaps={n:json.loads(z.read(n)) for n in z.namelist()}
    req(len(projections)==18 and len({p['name'] for p in projections})==18,'SCOPE')
    checked=0;by_game={i:[] for i in gids}
    for p in projections:
        s=snaps[p['name']];req(p['actual']==p['expected']==s['results_sha256'],'RESULTS_SHA_BINDING')
        req(p['commitDate']<=p['date'],'TIME_ORDER')
        rs={r['nhl_game_id']:r for r in s['records']};seen=set()
        if local_originals:
            f=local_originals/f"official-{p['commit']}.json"
            if f.exists():verify_original(f,p,gids);checked+=1
        for r in p['rows']:
            valid(r);i=r['game'];req(i in gids and i not in seen,'ROW_DUP_SCOPE');seen.add(i)
            if i not in rs:continue
            mp=rs[i];req(mp['fixture_id']==r['fixture_id'],'FIXTURE_BINDING')
            by_game[i].append(dict(snapshot=p['name'],commit=p['commit'],results_sha256=p['actual'],official_payload_sha256=r['source_sha256'],sog=r['sog'],teams=[r['home'],r['away']],regulation_score=[r['home_60'],r['away_60']],periods=r['periods'],mp_status=mp['status'],mp_reason=mp.get('reason'),mp_verified_sog=mp.get('full_game_sog'),mp_verified_xg=[mp.get('xg_home_60'),mp.get('xg_away_60')] if mp['status']=='verified' else None))
    games=[]
    with read_zip(old,OLD) as oz,read_zip(new,NEW) as nz:
        for prior in prev['games']:
            i=prior['game'];rows=by_game[i];req(rows[0]['snapshot']==prior['first_snapshot'] and rows[-1]['snapshot']=='20261229T134958988457Z.json','FIRST_LAST')
            req(all(r['teams']==rows[0]['teams'] for r in rows),'TEAM_DRIFT')
            mp=prior['new_source']['sog'];old_l=json.loads(oz.read(f'fresh/{i}-landing.json'));old_p=json.loads(oz.read(f'fresh/{i}-play-by-play.json'))
            morning=[old_l[k]['sog'] for k in ('homeTeam','awayTeam')];morning_p=[old_p[k]['sog'] for k in ('homeTeam','awayTeam')]
            req(old_l['id']==old_p['id']==i,'FRESH_ID')
            latest=None
            if prior['in_nine']:
                n=json.loads(nz.read(f'{i}-landing.json'));req(n['id']==i,'NEW_ID');latest=[n[k]['sog'] for k in ('homeTeam','awayTeam')]
            transitions=[dict(before=a['snapshot'],after=b['snapshot'],before_sog=a['sog'],after_sog=b['sog'],before_status=a['mp_status'],after_status=b['mp_status']) for a,b in zip(rows,rows[1:]) if a['sog']!=b['sog']]
            prior_v=[r for r in rows if r['mp_status']=='verified']
            former_gate=[r for r in prior_v if r['sog']==r['mp_verified_sog']==mp]
            after_first=next((r for r in rows if r['mp_status']=='rejected' and r['sog']!=mp),None)
            proven=bool(former_gate and after_first and former_gate[0]['snapshot']<after_first['snapshot'] and all(v['exact_new_raw_aggregate'] for v in prior['prior_verified']))
            changed=changed_counts(rows)
            if proven:label='VERIFIED_TO_REJECTED_OFFICIAL_SOG_CHANGE'
            elif changed and rows[0]['mp_status']=='missing':label='OFFICIAL_SOG_CHANGED_WHILE_MP_INITIAL_MISSING'
            elif changed:label='OTHER_OBSERVED_OFFICIAL_SOG_CHANGE'
            else:label='NO_OFFICIAL_SOG_CHANGE_IN_SELECTED_RUNS'
            games.append(dict(game=i,teams=rows[0]['teams'],in_nine=prior['in_nine'],first_official_sog=rows[0]['sog'],target_official_sog=rows[-1]['sog'],current_mp_sog=mp,original_xg=prior['new_source']['xg'],morning_official_landing_sog=morning,morning_official_pbp_sog=morning_p,latest_nhl_landing_sog=latest,
             first_mp_status=rows[0]['mp_status'],latest_mp_status=rows[-1]['mp_status'],observed_transitions=transitions,first_evidence=rows[0],last_evidence=rows[-1],prior_gate_evidence=former_gate,first_rejected_evidence=after_first,selected_observation_count=len(rows),official_sog_change_observed=changed,former_gate_transition_evidenced=proven,
             regulation_score_unchanged=all(r['regulation_score']==rows[0]['regulation_score'] and r['periods']==rows[0]['periods'] for r in rows),morning_differs_from_target=morning!=rows[-1]['sog'],label=label,corrected_xg=None,status='HOLD'))
    if local_originals:print('LOCAL_ORIGINALS_RECHECKED',checked)
    return dict(scope='TEST_ONLY',projection_sha256=PROJECTION,backup_sha256=BACKUP,parent_report_sha256=PARENT,official_files_sha_bound=len(projections),official_game_observations=sum(g['selected_observation_count'] for g in games),games_count=len(games),
       official_sog_changes=sum(g['official_sog_change_observed'] for g in games),formerly_verified_to_rejected_evidenced=sum(g['former_gate_transition_evidenced'] for g in games),initial_missing_with_official_change=sum(g['label']=='OFFICIAL_SOG_CHANGED_WHILE_MP_INITIAL_MISSING' for g in games),
       no_observed_official_change=sum(not g['official_sog_change_observed'] for g in games),morning_target_sog_discrepancies=sum(g['morning_differs_from_target'] for g in games),regulation_score_unchanged=sum(g['regulation_score_unchanged'] for g in games),nine_sog_change=sum(g['in_nine'] and g['official_sog_change_observed'] for g in games),new_accepted=0,production_approved=False,odds_papi_credits=0,games=games)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('projection','backup','parent','old','new','out'):p.add_argument('--'+arg,type=Path,required=True)
    p.add_argument('--local-originals',type=Path)
    a=p.parse_args();r=run(a.projection,a.backup,a.parent,a.old,a.new,a.local_originals)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k!='games'},indent=2))
