"""Prospective NHL 762 study. Disabled until explicit pilot approval.
Prepare immutable candidates; verify after successful remote push.
Never run this module on old snapshots or use its self-test as study data.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from nhl_pilot_results import PILOT, MODELS, load_lock, get, regulation, evaluate

STUDY = 'NHL_762_PROSPECTIVE_200'
LIMIT = 200
GATE = Path('study_approval.json')
LOCKS = Path('data/study_locks')
RECEIPTS = Path('data/study_receipts')
FROZEN = {
    'nhl_join.py': 'afb0f770a644e33263edfb9304cd3ee835cecf2a',
    'nhl_models762.py': 'dd1c52fbd7f9cb31a42586972fa4022496f9e038',
    'nhl_pilot_results.py': '8a2d7b9ca0644e57ad2e780463d408c2749613e0',
}
ODDS = [('153','153','1'),('153','154','X'),('153','155','2'),
        ('1526','1526','O55'),('1526','1527','U55'),
        ('1530','1530','O65'),('1530','1531','U65')]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(',', ':')).encode('utf-8')


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def filehash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], stderr=subprocess.STDOUT)


def utc(value):
    t = pd.Timestamp(value)
    require(pd.notna(t) and t.tzinfo is not None, 'Missing timezone')
    return t.tz_convert('UTC')


def now():
    return pd.Timestamp.now(tz='UTC')


def write_once(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = canonical(record)
    with path.open('xb') as f:
        f.write(payload)


def safe_id(value):
    value = str(value)
    require(re.fullmatch(r'[A-Za-z0-9_-]+', value) is not None, 'Bad ID')
    return value


def approval():
    if not GATE.exists():
        print('STUDY_DISABLED: no approval file')
        return None
    require(os.environ.get('GITHUB_ACTIONS') == 'true' and
            os.environ.get('GITHUB_REF') == 'refs/heads/main',
            'Study allowed only in main GitHub Actions')
    a = read(GATE)
    require(a['study'] == STUDY and a['approved'] is True and
            a['limit'] == LIMIT, 'Approval invalid')
    require(utc(a['approved_at_utc']) <= now(), 'Approval not effective')
    require(git('show', 'HEAD:study_approval.json') == GATE.read_bytes(),
            'Approval must be committed')
    for path, expected in FROZEN.items():
        require(git('hash-object', path).decode().strip() == expected and
                git('rev-parse', 'HEAD:'+path).decode().strip() == expected,
                'Frozen code changed: '+path)
    require(set(a['pilot_result_sha256']) == set(PILOT), 'Need five pilot results')
    pilot_ids = set()
    for fid in PILOT:
        lock = load_lock(fid)
        path = Path('data/pilot_results') / (fid+'.json')
        require(path.exists() and filehash(path) == a['pilot_result_sha256'][fid],
                'Pilot result missing or modified')
        require(git('show', 'HEAD:'+str(path)) == path.read_bytes(), 'Pilot result not committed')
        result = read(path)
        require(result['study'] == 'NHL_762_PILOT' and result['fixture_id'] == fid
                and result['lock_sha256'] == PILOT[fid], 'Pilot result mismatch')
        require((result['home'],result['away']) == (lock['inputs']['home'],lock['inputs']['away']),
                'Pilot teams mismatch')
        require(utc(result['checked_at_utc']) >= utc(lock['start_utc']), 'Pilot result too early')
        require(result['metrics'] == evaluate(lock,result['home_60'],result['away_60']),
                'Pilot metric mismatch')
        pilot_ids.add(str(result['nhl_game_id']))
    require(len(pilot_ids) == 5, 'Duplicate pilot NHL ID')
    return a, pilot_ids


def official_match(row, schedule_cache):
    start = utc(row.start_utc)
    candidates = {}
    for offset in (-1,0,1):
        day = str((start+timedelta(days=offset)).date())
        if day not in schedule_cache:
            schedule_cache[day] = get('/score/'+day)['games']
        for game in schedule_cache[day]:
            if (game['gameType'] == 2 and game['homeTeam']['abbrev'] == row.home
                    and game['awayTeam']['abbrev'] == row.away
                    and abs((utc(game['startTimeUTC'])-start).total_seconds()) <= 10800):
                candidates[str(game['id'])] = game
    require(len(candidates) == 1, 'No unique NHL regular season game')
    gid, game = next(iter(candidates.items()))
    require(game['gameState'] in ('FUT','PRE'), 'NHL game not pregame')
    return gid, utc(game['startTimeUTC']), game


def checked_record(path):
    record = read(path)
    checksum = record.pop('record_sha256')
    require(checksum == digest(record), 'Record checksum mismatch')
    record['record_sha256'] = checksum
    require(record['study'] == STUDY and record['fixture_id'] == path.stem,
            'Wrong study or fixture')
    return record


def inventory():
    records = {p.stem: checked_record(p) for p in LOCKS.glob('*.json')}
    ids = {str(r['nhl_game_id']) for r in records.values()}
    require(len(records) == len(ids), 'Duplicate study NHL IDs')
    require(not set(records).intersection(PILOT), 'Pilot in study')
    return records, ids


def receipt_state(lock):
    """Count committed, valid receipts; reserve still-pending candidates.
    Expired candidates without proof never count, and are never reused.
    Corrupt or inconsistent receipts fail closed rather than free a slot.
    """
    fid = lock['fixture_id']
    path = RECEIPTS / (fid + '.json')
    if not path.exists():
        return ('expired_missing_receipt' if now() >= utc(lock['start_utc'])
                else 'pending_receipt'), None
    r = read(path)
    checksum = r.pop('receipt_sha256')
    require(checksum == digest(r), 'Receipt hash mismatch')
    r['receipt_sha256'] = checksum
    require(r['study'] == STUDY and r['fixture_id'] == fid and
            str(r['nhl_game_id']) == str(lock['nhl_game_id']) and
            r['record_sha256'] == lock['record_sha256'], 'Receipt identity mismatch')
    lp = LOCKS / (fid + '.json')
    require(git('show', 'HEAD:'+str(path)) == path.read_bytes(), 'Receipt not committed')
    require(git('show', 'HEAD:'+str(lp)) == lp.read_bytes(), 'Lock not committed')
    require(re.fullmatch('[0-9a-f]{40}', r['lock_commit']) is not None, 'Invalid commit')
    require(git('show', r['lock_commit']+':'+str(lp)) == lp.read_bytes(), 'Original lock mismatch')
    saved = utc(r['saved_at_utc'])
    require(saved <= utc(r['verified_at_utc']) <= now(), 'Invalid verification time')
    require(bool(r['github_run_id']) and bool(r['github_run_attempt']), 'Missing run identity')
    timely = utc(lock['snapshot_utc']) <= utc(lock['prepared_at_utc']) <= saved < utc(lock['start_utc'])
    require(r['status'] in ('verified_prestart','invalid_late_push'), 'Unknown receipt status')
    require(timely == (r['status'] == 'verified_prestart'), 'Receipt timing mismatch')
    return r['status'], r


def study_capacity(records):
    counts = dict(verified_prestart=0, pending_receipt=0,
                  expired_missing_receipt=0, invalid_late_push=0)
    for lock in records.values():
        state, _ = receipt_state(lock)
        counts[state] += 1
    occupied = counts['verified_prestart'] + counts['pending_receipt']
    require(occupied <= LIMIT, 'Study capacity exceeded')
    return occupied, counts


def validate_grid(grid, result):
    require(grid.shape == (25,25) and np.isfinite(grid).all() and (grid>=0).all()
            and abs(grid.sum()-1)<1e-10, 'Invalid grid')
    g = np.arange(25); diff=g[:,None]-g; total=g[:,None]+g
    probs = [grid[diff>0].sum(),grid[diff==0].sum(),grid[diff<0].sum(),
             grid[total>=6].sum(),grid[total>=7].sum()]
    require(np.allclose(probs, result[['p1','px','p2','over55','over65']].to_numpy(float),
                        atol=1e-10,rtol=0), 'Grid/summary mismatch')
    require(0 <= result.error_1x2 < 1e-6 and 0 <= result.error_ou < 1e-6,
            'Model fitting error')


def validate_raw(row, fixture, snapshot):
    require(fixture['sportId']==15 and fixture['tournamentId']==234 and
            fixture['statusName']=='Pre-Game' and fixture['trueStartTime'] is None,
            'Raw fixture not pregame NHL')
    require(utc(fixture['startTime']) == utc(row.start_utc), 'Start mismatch')
    require(utc(row.snapshot_utc)==snapshot, 'Snapshot mismatch')
    b=fixture['bookmakerOdds']['unibet']
    require(b['bookmakerIsActive'] and not b['suspended'], 'Inactive bookmaker')
    for m,o,k in ODDS:
        market=b['markets'][m]; q=market['outcomes'][o]['players']['0']
        require(market['marketActive'] and q['active'] and
                np.isfinite(float(q['price'])) and float(q['price'])>1 and
                float(row[k])==float(q['price']), 'Odds mismatch')
        for field in ('changedAt','bookmakerChangedAt'):
            require(utc(q[field]) == utc(row[k+'_'+field]) <= snapshot, 'Odds time mismatch')
    require(row.home_n == row.away_n == 30, 'History length invalid')
    require(len(set(str(row.home_ids).split(';')))==30 and
            len(set(str(row.away_ids).split(';')))==30, 'History IDs invalid')
    require(max(int(row.home_last),int(row.away_last)) < int(snapshot.strftime('%Y%m%d')),
            'History cutoff invalid')
    for k in ('lambda_home','lambda_away','home_xg','away_xg','home_xga','away_xga'):
        require(np.isfinite(row[k]) and row[k]>=0, 'Invalid xG')
    require(row.lambda_home > 0 and row.lambda_away > 0, 'Invalid lambda')
    require(abs(row.lambda_home-(row.home_xg+row.away_xga)/2)<1e-10 and
            abs(row.lambda_away-(row.away_xg+row.home_xga)/2)<1e-10, 'Lambda mismatch')


def prepare(joined_path, models_path, raw_path, report_path):
    gate = approval()
    if gate is None: return
    a, pilot_ids = gate
    records, used_ids = inventory()
    occupied, counts = study_capacity(records)
    print('STUDY_CAPACITY:', counts)
    if occupied >= LIMIT:
        print('STUDY_VERIFIED_LIMIT_REACHED' if counts['verified_prestart'] == LIMIT
              else 'STUDY_SLOTS_RESERVED'); return
    report=read(report_path)
    require(report['success'] is True and report['http_status']==200 and
            report['bookmaker']=='unibet' and report['tournamentId']==234 and
            set(report['required_markets'])=={153,1526,1530}, 'Invalid report')
    require(Path(report['raw_file']).resolve()==Path(raw_path).resolve(), 'Raw path mismatch')
    require(report['bytes']==Path(raw_path).stat().st_size, 'Raw byte mismatch')
    snapshot=utc(report['received_at'])
    require(utc(a['approved_at_utc']) <= snapshot <= now() and
            (now()-snapshot).total_seconds()<=900, 'Not a fresh post-approval snapshot')
    raw=read(raw_path); raw=raw if isinstance(raw,list) else raw['data']
    fixtures={str(f['fixtureId']):f for f in raw}
    require(len(fixtures)==len(raw), 'Duplicate raw fixture')
    joined=pd.read_csv(joined_path,dtype={'fixture_id':str})
    models=pd.read_csv(models_path,dtype={'fixture_id':str})
    require(not joined.fixture_id.duplicated().any() and
            not models.duplicated(['fixture_id','model']).any() and
            set(joined.fixture_id)==set(models.fixture_id) and len(models)==6*len(joined),
            'Inconsistent model inputs')
    files={'raw':raw_path,'report':report_path,'joined':joined_path,'models':models_path,
           'grids':str(models_path)+'.npz'}
    hashes={k:filehash(v) for k,v in files.items()}
    hashes.update({k:filehash(k) for k in (*FROZEN,'nhl_study_lock.py','study_approval.json')})
    version=git('rev-parse','HEAD').decode().strip()
    schedule_cache={}; added=0
    with np.load(files['grids'],allow_pickle=False) as z:
        grids=z['grids']; pairs=list(zip(z['fixture_id'].astype(str),z['model'].astype(str)))
        require(len(pairs)==len(set(pairs))==len(models) and grids.shape==(len(models),25,25),
                'NPZ mismatch')
        indexes={pair:i for i,pair in enumerate(pairs)}
        for _,row in joined.sort_values(['start_utc','fixture_id']).iterrows():
            if occupied+added>=LIMIT: break
            fid=safe_id(row.fixture_id)
            if fid in records or fid in PILOT: continue
            try:
                validate_raw(row,fixtures[fid],snapshot)
                gid,official_start,game=official_match(row,schedule_cache)
                if gid in used_ids or gid in pilot_ids: continue
                cutoff=min(utc(row.start_utc),official_start)
                m=models[models.fixture_id==fid]
                require(set(m.model)==MODELS and len(m)==6, 'Missing model')
                predictions={}
                for name in sorted(MODELS):
                    grid=grids[indexes[(fid,name)]]; result=m[m.model==name].iloc[0]
                    validate_grid(grid,result)
                    predictions[name]={'summary':json.loads(result.to_json(double_precision=15)),
                                       'grid':grid.tolist()}
                prepared=now()
                require(snapshot<=prepared and (prepared-snapshot).total_seconds()<=900 and
                        prepared+timedelta(minutes=10)<cutoff,'Too late for safe lock')
                record={'schema_version':1,'study':STUDY,'status':'candidate_requires_receipt',
                        'fixture_id':fid,'nhl_game_id':gid,'start_utc':cutoff.isoformat(),
                        'snapshot_utc':snapshot.isoformat(),'prepared_at_utc':prepared.isoformat(),
                        'official_schedule':game,'git_revision':version,
                        'source_files':files,'source_hashes':hashes,
                        'inputs':json.loads(row.to_json(double_precision=15)),'predictions':predictions}
                record['record_sha256']=digest(record)
                write_once(LOCKS/(fid+'.json'),record)
                used_ids.add(gid); added+=1
                print('STUDY_CANDIDATE_CREATED',fid,gid)
            except (ValueError, KeyError, TypeError) as e:
                print('STUDY_CANDIDATE_REJECTED',fid,str(e))
    print('New candidates:',added,'Occupied slots:',occupied+added,'/',LIMIT,
          'All archived candidates:',len(records)+added)


def verify(commit,saved_at,report_path):
    gate=approval()
    if gate is None: return
    require(re.fullmatch('[0-9a-f]{40}',commit) is not None,'Bad commit')
    saved=utc(saved_at)
    require(saved<=now() and (now()-saved).total_seconds()<900,'Stale save confirmation')
    ref=git('ls-remote','origin','refs/heads/main').decode().split()
    require(ref and ref[0]==commit,'Remote main differs from saved commit')
    records,_=inventory(); good=0; invalid=0
    for fid,record in records.items():
        if record['source_files']['report']!=report_path: continue
        path=LOCKS/(fid+'.json'); receipt=RECEIPTS/(fid+'.json')
        if receipt.exists(): continue
        require(git('show',f'{commit}:{path}')==path.read_bytes(),'Committed record mismatch')
        timely=utc(record['snapshot_utc'])<=utc(record['prepared_at_utc'])<=saved<utc(record['start_utc'])
        r={'study':STUDY,'fixture_id':fid,'nhl_game_id':record['nhl_game_id'],
           'record_sha256':record['record_sha256'],'lock_commit':commit,
           'saved_at_utc':saved.isoformat(),'verified_at_utc':now().isoformat(),
           'github_run_id':os.environ.get('GITHUB_RUN_ID'),'github_run_attempt':os.environ.get('GITHUB_RUN_ATTEMPT'),
           'status':'verified_prestart' if timely else 'invalid_late_push'}
        r['receipt_sha256']=digest(r); write_once(receipt,r)
        good+=int(timely); invalid+=int(not timely)
    print('New verified receipts:',good,'Invalid:',invalid)
    print('Receipts must also be committed before counting.')
    if invalid: raise SystemExit(1)


def main():
    p=argparse.ArgumentParser(); subs=p.add_subparsers(dest='command',required=True)
    a=subs.add_parser('prepare')
    for k in ('joined','models','raw','report'): a.add_argument(k)
    a=subs.add_parser('verify')
    for k in ('commit','saved_at','report'): a.add_argument(k)
    args=p.parse_args()
    if args.command=='prepare': prepare(args.joined,args.models,args.raw,args.report)
    else: verify(args.commit,args.saved_at,args.report)


if __name__=='__main__': main()
