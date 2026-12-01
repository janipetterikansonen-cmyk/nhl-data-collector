import json
import hashlib
import math
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests
import numpy as np
import pandas as pd

BASE = 'https://api-web.nhle.com/v1'
COMMIT = 'cad8ae0c53fd2de7bffc36e8fa0c6c8dbefbd762'
SAVED = pd.Timestamp('2026-12-01T12:31:02Z')
PILOT = {
    'id1500023472909714': 'cb68d59a2af6d2f0e34af5997e3533c2f50afb7c7e580083d32d174ce2b670d1',
    'id1500023472909716': '50bc94cce99b71d944300085d274417d676b4292c43c2d029ef440cda88f8b44',
    'id1500023472909718': 'db64d8be7ba3e70ae99412afd3b075368ffff91c51a39e23871f2f8b60e084f7',
    'id1500023472909720': '84b59b8532be86f1e08b8dfdf842ba27870c762bdd3b72c984d55cf0ec6499e8',
    'id1500023472909722': '53099efae584b1c4f117d1181362c9e07a7893b8198877b7c43078142252181d',
}
MODELS = {'Maaliero','M90','OU50','OU75','OU100','OU50_draw5'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical_hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
        allow_nan=False, separators=(',', ':')).encode('utf-8')).hexdigest()


def load_lock(fid):
    path = f'data/pilot_locks/{fid}.json'
    data = subprocess.check_output(['git', 'show', f'{COMMIT}:{path}'])
    require(Path(path).read_bytes() == data, 'Pilot lock modified')
    d = json.loads(data)
    checksum = d.pop('record_sha256')
    require(checksum == PILOT[fid] == canonical_hash(d), 'Lock checksum mismatch')
    require(d['fixture_id'] == fid and set(d['predictions']) == MODELS, 'Wrong lock')
    require(pd.Timestamp(d['snapshot_utc']) <= pd.Timestamp(d['prepared_at_utc'])
            <= SAVED < pd.Timestamp(d['start_utc']), 'Lock timing invalid')
    d['record_sha256'] = checksum
    return d


def get(path):
    response = requests.get(BASE + path, timeout=30)
    response.raise_for_status()
    return response.json()


def regulation(d):
    require(d['gameType'] == 2 and d['gameState'] == 'OFF', 'Not official regular season final')
    last = d['periodDescriptor']['periodType']
    require(last in ('REG','OT','SO') and d['periodDescriptor']['number'] >= 3, 'Unknown final period')
    home, away = d['homeTeam']['abbrev'], d['awayTeam']['abbrev']
    goals = {home: 0, away: 0}
    seen = set()
    for block in d['summary']['scoring']:
        p = block['periodDescriptor']
        if p['periodType'] != 'REG':
            continue
        require(p['number'] in (1,2,3) and p['number'] not in seen, 'Invalid scoring period')
        seen.add(p['number'])
        for goal in block['goals']:
            team = goal['teamAbbrev']['default']
            require(team in goals, 'Unknown scoring team')
            goals[team] += 1
    h, a = goals[home], goals[away]
    fh, fa = d['homeTeam']['score'], d['awayTeam']['score']
    if last == 'REG':
        require((h,a) == (fh,fa) and h != a, 'Regulation final mismatch')
    else:
        require(h == a and (fh,fa) in ((h+1,a),(h,a+1)), 'Overtime final mismatch')
    return h, a


def evaluate(lock, h, a):
    result = []
    outcome = 0 if h > a else 1 if h == a else 2
    for name, pred in sorted(lock['predictions'].items()):
        grid = np.asarray(pred['grid'], dtype=float)
        require(grid.shape == (25,25) and np.isfinite(grid).all() and (grid >= 0).all()
                and abs(grid.sum()-1) < 1e-10, 'Invalid distribution')
        p = np.array([pred['summary'][k] for k in ('p1','px','p2')], dtype=float)
        require(np.isfinite(p).all() and (p >= 0).all() and abs(p.sum()-1) < 1e-8, 'Invalid 1X2')
        exact = float(grid[h,a]) if h < 25 and a < 25 else 0.0
        result.append({'model':name,'probability_exact':exact,
                       'logloss_exact':-math.log(exact) if exact > 0 else None,
                       'zero_probability_exact':exact == 0,
                       'brier_1x2':float(np.sum((p-np.eye(3)[outcome])**2)),
                       'logloss_1x2':-math.log(p[outcome]) if p[outcome] > 0 else None,
                       'brier_over55':(pred['summary']['over55']-int(h+a>=6))**2,
                       'brier_over65':(pred['summary']['over65']-int(h+a>=7))**2})
    return result


def main():
    folder = Path('data/pilot_results')
    folder.mkdir(parents=True, exist_ok=True)
    schedules = {}
    official_ids = set()
    pending = 0
    errors = 0
    for fid in PILOT:
        try:
            lock = load_lock(fid)
            start = pd.Timestamp(lock['start_utc'])
            path = folder / f'{fid}.json'
            if path.exists():
                result = json.loads(path.read_text())
                require(result['lock_sha256'] == PILOT[fid], 'Existing result lock mismatch')
                require(result['nhl_game_id'] not in official_ids, 'Duplicate NHL game')
                official_ids.add(result['nhl_game_id'])
                print('ALREADY_RECORDED', fid)
                continue
            if pd.Timestamp.now(tz='UTC') < start:
                pending += 1
                print('NOT_STARTED', fid)
                continue
            candidates = {}
            for offset in (-1,0,1):
                day = str((start+timedelta(days=offset)).date())
                if day not in schedules:
                    schedules[day] = get('/score/'+day)['games']
                for game in schedules[day]:
                    if (game['gameType']==2 and game['homeTeam']['abbrev']==lock['inputs']['home']
                        and game['awayTeam']['abbrev']==lock['inputs']['away']
                        and abs((pd.Timestamp(game['startTimeUTC'])-start).total_seconds())<=10800):
                        candidates[game['id']] = game
            require(len(candidates)==1, 'No unique NHL match')
            gid, game = next(iter(candidates.items()))
            require(gid not in official_ids, 'Duplicate NHL game')
            if game['gameState'] != 'OFF':
                pending += 1
                print('NOT_OFFICIAL_FINAL', fid, game['gameState'])
                continue
            endpoint = f'/gamecenter/{gid}/landing'
            d = get(endpoint)
            require(d['id']==gid and d['homeTeam']['abbrev']==lock['inputs']['home']
                    and d['awayTeam']['abbrev']==lock['inputs']['away'], 'NHL identity mismatch')
            require(abs((pd.Timestamp(d['startTimeUTC'])-start).total_seconds())<=10800, 'NHL start mismatch')
            h,a = regulation(d)
            record = {'study':'NHL_762_PILOT','fixture_id':fid,'nhl_game_id':gid,
                      'lock_commit':COMMIT,'lock_sha256':PILOT[fid],
                      'verified_push_time_utc_from_run_log':SAVED.isoformat(),
                      'checked_at_utc':datetime.now(timezone.utc).isoformat(),
                      'source':BASE+endpoint,'source_sha256':canonical_hash(d),
                      'home':lock['inputs']['home'],'away':lock['inputs']['away'],
                      'home_60':h,'away_60':a,'last_period_type':d['periodDescriptor']['periodType'],
                      'official_final':[d['homeTeam']['score'],d['awayTeam']['score']],
                      'scoring':d['summary']['scoring'],'metrics':evaluate(lock,h,a)}
            with path.open('x',encoding='utf-8') as f:
                json.dump(record,f,ensure_ascii=False,allow_nan=False,indent=2)
            official_ids.add(gid)
            print('PILOT_RESULT_SAVED', fid, h,a)
        except (ValueError, KeyError, TypeError, OSError, requests.RequestException, subprocess.CalledProcessError) as e:
            errors += 1
            print('PILOT_RESULT_ERROR',fid,type(e).__name__,str(e))
    print('Official results:',len(official_ids),'/ 5')
    print('Pending:',pending,'Errors:',errors)
    print('MAIN_STUDY_COUNT: 0')
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
