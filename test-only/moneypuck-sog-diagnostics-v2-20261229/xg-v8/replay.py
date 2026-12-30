"""Reproduce the revision detector against two immutable primary sources and backup."""
import argparse,json,zipfile,sys
from pathlib import Path
from collections import Counter,defaultdict
from decimal import Decimal
from email.utils import parsedate_to_datetime
from detector import *
OLD='ad3d1a01a4199848af79996fab22537b4a7e7824542416c540cfedfc75258fc8'
NEW='1b9efffa9b744103d12b9bd22dbbcaafac16b7fa99c2b7535f7f7adea02213b9'
BACKUP='6cf6bc7289cca90a6350b2814f6b841f99a3640b2dd296f08ebc3a76286249f1'
PROJ='a2e63bd93c0829b0198b5b3b1d433e5aecedd63a3411885f0e9e8e8dc094702f'
NINE={2026020445,2026020447,2026020450,2026020451,2026020458,2026020459,2026020528,2026020540,2026020542}
def pin(p,h):
    b=p.read_bytes();require(sha(b)==h,'ARCHIVE_SHA:'+p.name);z=zipfile.ZipFile(io.BytesIO(b));require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'ARCHIVE_CRC');return z
def norm_receipt(r,kind=None):
    utc=r.get('utc') or r.get('retrieved_utc') or parsedate_to_datetime(r.get('date') or r['http_date']).isoformat()
    return dict(sha256=r['sha256'],bytes=r['bytes'],status=r.get('status',r.get('http_status')),utc=utc,url=r['url'],**({'game':r['game'],'kind':r['kind']} if kind=='nhl' else {}))
def raw_history(projection,backup,mp_latest,focus):
    result=defaultdict(list)
    for p in projection:
        snap=json.loads(backup.read(p['name']))
        require(p['actual']==p['expected']==snap['results_sha256'],'HISTORY_HASH')
        rs={r['nhl_game_id']:r for r in snap['records']}
        for r in p['rows']:
            i=r['game']
            if i not in focus or i not in rs:continue
            m=rs[i];require(m['fixture_id']==r['fixture_id'] and r['payload_game']==i and r['payload_state']=='OFF' and r['status']=='verified','HISTORY_BIND')
            result[i].append(dict(game=i,utc=p['date'],teams=[r['home'],r['away']],sog=r['sog'],mp_status=m['status'],mp=m))
    out={}
    for i,rs in sorted(result.items()):
        revisions=[];prior_gate=False
        for a,b in zip(rs,rs[1:]):
            if not official_transition(a,b):continue
            m=a['mp'];now=mp_latest[i]['after']
            exact=m['status']=='verified' and m['full_game_sog']==a['sog']==now['full_sog'] and m['regulation_unblocked_attempts']==now['regulation_attempts'] and [Decimal(str(m['xg_home_60'])),Decimal(str(m['xg_away_60']))]==[Decimal(x) for x in now['regulation_xg']]
            transition=exact and b['mp_status']=='rejected' and b['sog']!=now['full_sog']
            prior_gate |= transition
            revisions.append(dict(before=a['utc'],after=b['utc'],sog_before=a['sog'],sog_after=b['sog'],mp_status_before=a['mp_status'],mp_status_after=b['mp_status'],prior_gate_evidenced=transition))
        out[i]=dict(revisions=revisions,first_mp_status=rs[0]['mp_status'],last_sog=rs[-1]['sog'],observations=len(rs),**decision(None,bool(revisions),prior_gate,True))
    require(set(out)==focus,'HISTORY_SCOPE')
    return out
def run(old,new,backup,proj):
    with pin(old,OLD) as oz,pin(new,NEW) as nz,pin(backup,BACKUP) as bz:
        rawp=proj.read_bytes();require(sha(rawp)==PROJ,'PROJECTION_SHA');projection=json.loads(rawp)
        mr=json.loads(oz.read('fresh/mp-receipt.json'));nr=json.loads(nz.read('source-receipts.json'))
        mr['status']=200
        a=mp_version(oz.read('fresh/shots_2026.zip'),norm_receipt(mr));b=mp_version(nz.read('shots_2026.zip'),norm_receipt(nr['moneypuck']))
        delta=mp_delta(a,b)
        detail=json.loads(oz.read('fresh/audit-detail.json'));focus={d['game'] for d in detail if d['cohort']=='original_rejected'};ctrl={d['game'] for d in detail if d['cohort']=='recent_verified_control'}
        require(len(focus)==34 and len(ctrl)==7 and NINE<=focus,'FOCUS_SCOPE')
        historical=raw_history(projection,bz,delta,focus)
        old_receipts={(r['game'],r['kind']):norm_receipt(r,'nhl') for r in json.loads(oz.read('fresh/nhl-receipts.json'))}
        new_receipts={(r['game'],r['kind']):norm_receipt(r,'nhl') for r in nr['nhl']}
        nine={}
        for i in sorted(NINE):
            pairs={}
            for kind in ('landing','play-by-play'):
                u=nhl_payload(oz.read(f'fresh/{i}-{kind}.json'),old_receipts[i,kind]);v=nhl_payload(nz.read(f'{i}-{kind}.json'),new_receipts[i,kind]);pairs[kind]=official_delta(u,v)
            conflict=pairs['landing']['after']!=pairs['play-by-play']['after']
            changed=any(p['sog_changed'] for p in pairs.values())
            nine[i]=dict(official=pairs,moneypuck=delta[i],target_afternoon_sog=historical[i]['last_sog'],fresh_official_differs_from_target=pairs['landing']['after']!=historical[i]['last_sog'],**decision(delta[i],changed,endpoint_conflict=conflict))
        # Compare baseline morning with the exact archived afternoon official results.
        afternoon=[]
        for i in sorted(focus):
            u=nhl_payload(oz.read(f'fresh/{i}-landing.json'),old_receipts[i,'landing'])
            if u['sog']!=historical[i]['last_sog']:afternoon.append(dict(game=i,morning=u['sog'],target=historical[i]['last_sog']))
        season=Counter()
        for d in delta.values():season.update(d['counts'])
        report=dict(scope='TEST_ONLY',old_source=a['receipt'],new_source=b['receipt'],season_before_rows=len(a['rows']),season_after_rows=len(b['rows']),season_before_games=len(a['games']),season_after_games=len(b['games']),
            season_row_categories=dict(season),global_shotid_repeats=[a['global_shot_id_repeats'],b['global_shot_id_repeats']],historical_games=len(historical),historical_comparisons=sum(d['observations']-1 for d in historical.values()),historical_official_revision_games=sum(bool(d['revisions']) for d in historical.values()),
            historical_official_revision_transitions=sum(len(d['revisions']) for d in historical.values()),historical_prior_gate_games=sum(any(r['prior_gate_evidenced'] for r in d['revisions']) for d in historical.values()),
            historical_initially_missing_revision_games=sum(d['first_mp_status']=='missing' and bool(d['revisions']) for d in historical.values()),
            target_34_mp_unchanged=sum(delta[i]['labels']==['NO_OBSERVED_MP_ROW_CHANGE'] for i in focus),control_7_mp_unchanged=sum(delta[i]['labels']==['NO_OBSERVED_MP_ROW_CHANGE'] for i in ctrl),
            nine_latest_unchanged=sum(not any(x['sog_changed'] or x['semantic_payload_changed'] for x in g['official'].values()) for g in nine.values()),
            morning_target_differences=afternoon,exact_historical_target_mp_available=False,new_accepted=0,production_approved=False,odds_papi_credits=0,
            historical=historical,nine=nine,changed_mp_games={i:d for i,d in delta.items() if d['labels']!=['NO_OBSERVED_MP_ROW_CHANGE']})
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('old','new','backup','projection','out'):p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args();r=run(a.old,a.new,a.backup,a.projection)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k not in ('historical','nine','changed_mp_games')},indent=2))
