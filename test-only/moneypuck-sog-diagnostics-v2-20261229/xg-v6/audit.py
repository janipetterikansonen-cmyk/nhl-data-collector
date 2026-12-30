"""Read-only TEST_ONLY historical and season-wide source comparison. No gate change."""
import argparse, csv, io, json, zipfile, hashlib, re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
OLD_ARCH='ad3d1a01a4199848af79996fab22537b4a7e7824542416c540cfedfc75258fc8'
NEW_ARCH='1b9efffa9b744103d12b9bd22dbbcaafac16b7fa99c2b7535f7f7adea02213b9'
BACKUP='6cf6bc7289cca90a6350b2814f6b841f99a3640b2dd296f08ebc3a76286249f1'
OLD_SOURCE='03f522f4087d2d30e3ab2a164afff98ac3058750df09cf54cdd56f0973ce7d23'
NEW_SOURCE='7b0aa3c99818ad9ccf5015a61d26833ac44276777a83e2acd0c935102afe76ee'
TARGET='94659c9ba197c722cdbb65cc3d5146eab949c36a5b12549eac6f600397a7463c'
NINE={2026020445,2026020447,2026020450,2026020451,2026020458,2026020459,2026020528,2026020540,2026020542}
PHYSICAL=('period','time','teamCode','shooterPlayerId','xCord','yCord')
def req(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def pinned(p,expected):
    b=p.read_bytes();req(sha(b)==expected,'SHA_MISMATCH:'+p.name);z=zipfile.ZipFile(io.BytesIO(b));req(z.testzip() is None,'CRC');req(len(z.namelist())==len(set(z.namelist())),'DUP_MEMBER');return z
def source(p,arch,member,expected):
    with pinned(p,arch) as z:b=z.read(member)
    req(sha(b)==expected,'SOURCE_SHA');return b
def row_digest(row):
    return sha(json.dumps({k:v for k,v in row.items() if k!='shotID'},sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())
def identity(row):
    req(all(k in row and row[k]!='' for k in ('game_id','id',*PHYSICAL)),'MISSING_KEY')
    return (int(row['game_id'])+2026000000 if int(row['game_id'])<1000000 else int(row['game_id']),row['id']),tuple(row[k] for k in PHYSICAL)
def team(t):return {'NJ':'NJD','LA':'LAK','SJ':'SJS','TB':'TBL','MON':'MTL'}.get(t,t)
def read_source(blob,focus):
    out={}; ambiguous=set();agg=defaultdict(lambda:{'home_xg':Decimal(0),'away_xg':Decimal(0),'home_sog':0,'away_sog':0,'home_attempts':0,'away_attempts':0,'rows':0})
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        req(z.testzip() is None and len(z.namelist())==1,'SHOT_ZIP')
        with z.open(z.namelist()[0]) as f:
            r=csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig'));req(len(r.fieldnames)==len(set(r.fieldnames))==124,'SCHEMA')
            total=0;bad=0;seen_shot=set();duplicate_shot=0
            for row in r:
                total+=1
                if row['shotID'] in seen_shot:duplicate_shot+=1
                seen_shot.add(row['shotID'])
                try:k,phys=identity(row)
                except (ValueError,TypeError):bad+=1;continue
                if k in out:ambiguous.add(k)
                else:out[k]=(phys,row['shotID'],row_digest(row),row['xGoal'],row['event'])
                if k[0] in focus:
                    a=agg[k[0]];a['rows']+=1
                    h=team(row['homeTeamCode']);away=team(row['awayTeamCode']);t=team(row['teamCode'])
                    req(t in (h,away),'TEAM');side='home' if t==h else 'away';period=int(row['period'])
                    if period<=3:a[side+'_xg']+=Decimal(row['xGoal']);a[side+'_attempts']+=1
                    if period<=4 and row['event'] in ('SHOT','GOAL'):a[side+'_sog']+=1
            for k in ambiguous:out.pop(k,None)
    return out,ambiguous,dict(total_rows=total,invalid_key_rows=bad,ambiguous_keys=len(ambiguous),duplicate_global_shot_ids=duplicate_shot),agg
def compare(a,b,amb_a,amb_b):
    bad=amb_a|amb_b;ak=set(a)-bad;bk=set(b)-bad
    counts=Counter();by_game=defaultdict(Counter)
    def inc(k,cat):counts[cat]+=1;by_game[k[0]][cat]+=1
    for k in sorted(ak-bk):inc(k,'old_only')
    for k in sorted(bk-ak):inc(k,'new_only')
    for k in sorted(ak&bk):
        x,y=a[k],b[k]
        if x[0]!=y[0]:inc(k,'physical_identity_conflict');continue
        if x[2]!=y[2]:
            inc(k,'other_fields_changed')
            if x[3]!=y[3]:inc(k,'xg_changed')
            if x[4]!=y[4]:inc(k,'event_class_changed')
        elif x[1]!=y[1]:inc(k,'shot_id_only')
        else:inc(k,'all_fields_equal')
    return dict(counts),{str(k):dict(v) for k,v in sorted(by_game.items())}
def history(z):
    snaps=[];h=defaultdict(list)
    for name in sorted(z.namelist()):
        req(re.fullmatch(r'\d{8}T\d{12}Z\.json',name) is not None,'BACKUP_MEMBER')
        s=json.loads(z.read(name));rs=s['records'];ids={r['nhl_game_id'] for r in rs};req(len(ids)==len(rs),'DUP_GAME')
        c=Counter(r['status'] for r in rs);req(all(c[k]==v for k,v in s['counts'].items()),'COUNTS')
        for r in rs:
            req(r['source_sha256']==s['source_sha256'],'SOURCE_BINDING')
            req(r['status'] in ('verified','rejected','missing'),'STATUS')
            h[r['nhl_game_id']].append((name,r))
        snaps.append(dict(name=name,sha256=sha(z.read(name)),source_sha256=s['source_sha256'],results_sha256=s['results_sha256'],counts=s['counts'],records=len(rs)))
    req(len(snaps)==31 and snaps[-1]['source_sha256']==TARGET and snaps[-1]['counts']=={'verified':161,'missing':0,'rejected':34},'TARGET')
    return snaps,h
def agg_obj(a):
    return dict(xg=[str(a['home_xg']),str(a['away_xg'])],attempts=[a['home_attempts'],a['away_attempts']],sog=[a['home_sog'],a['away_sog']],rows=a['rows'])
def verified_equal(r,a):
    return [Decimal(str(r['xg_home_60'])),Decimal(str(r['xg_away_60']))]==[a['home_xg'],a['away_xg']] and r['regulation_unblocked_attempts']==[a['home_attempts'],a['away_attempts']] and r['full_game_sog']==[a['home_sog'],a['away_sog']]
def run(old,new,backup):
    with pinned(backup,BACKUP) as z:snaps,h=history(z)
    rejected={gid for gid,rs in h.items() if rs[-1][1]['status']=='rejected'}
    req(len(rejected)==34 and NINE<=rejected,'COHORT')
    older=source(old,OLD_ARCH,'fresh/shots_2026.zip',OLD_SOURCE);newer=source(new,NEW_ARCH,'shots_2026.zip',NEW_SOURCE)
    a,aa,sa,oldagg=read_source(older,rejected);b,bb,sb,newagg=read_source(newer,rejected)
    counts,bygame=compare(a,b,aa,bb)
    games=[]
    for gid in sorted(rejected):
        rs=h[gid];v=[(n,r) for n,r in rs if r['status']=='verified']
        oldcur=agg_obj(oldagg[gid]);newcur=agg_obj(newagg[gid])
        historic=[dict(snapshot=n,source_sha256=r['source_sha256'],prior_xg=[r['xg_home_60'],r['xg_away_60']],prior_sog=r['full_game_sog'],prior_attempts=r['regulation_unblocked_attempts'],exact_old_raw_aggregate=verified_equal(r,oldagg[gid]),exact_new_raw_aggregate=verified_equal(r,newagg[gid])) for n,r in v]
        games.append(dict(game=gid,in_nine=gid in NINE,first_snapshot=rs[0][0],status_counts=dict(Counter(r['status'] for _,r in rs)),history=[dict(snapshot=n,status=r['status']) for n,r in rs],prior_verified=historic,old_source=oldcur,new_source=newcur,latest_actual_reason=rs[-1][1].get('reason'),correction_xg=None,status='HOLD'))
    verified_changes=[]
    for gid,rs in sorted(h.items()):
        vs=[(r['xg_home_60'],r['xg_away_60']) for _,r in rs if r['status']=='verified']
        if len(set(vs))>1:verified_changes.append(gid)
    return dict(scope='TEST_ONLY',backup_sha256=BACKUP,target_source_sha256=TARGET,exact_target_source_available=False,source_old_sha256=OLD_SOURCE,source_new_sha256=NEW_SOURCE,
        backup_snapshots=len(snaps),backup_distinct_source_hashes=len({s['source_sha256'] for s in snaps}),backup_total_records=sum(s['records'] for s in snaps),snapshots=snaps,
        rejected34_prior_verified=sum(bool(g['prior_verified']) for g in games),nine_prior_verified=sum(bool(g['prior_verified']) and g['in_nine'] for g in games),
        historic_verified_aggregate_matches_current=sum(v['exact_new_raw_aggregate'] for g in games for v in g['prior_verified']),historic_verified_xg_changed_games=verified_changes,
        season_old=sa,season_new=sb,season_comparison=counts,season_by_game=bygame,games=games,accepted=0,production_approved=False,odds_papi_credits=0)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('old','new','backup','out'):p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args();r=run(a.old,a.new,a.backup)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k not in ('snapshots','games','season_by_game')},indent=2))
