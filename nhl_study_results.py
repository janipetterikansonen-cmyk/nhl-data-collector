"""Prospective NHL 762 results, only committed pre-start receipts count.
No OddsPapi calls, no changes to locked forecasts. Run after approval on main.
"""
import argparse
import math
from pathlib import Path
import numpy as np
import pandas as pd
import requests
import nhl_study_lock as s
from nhl_pilot_results import BASE, MODELS, get, regulation, evaluate

RESULTS = Path('data/study_results')
REPORTS = Path('data/study_reports')
MILESTONES = (50, 100, 200)
KS = (16, 32, 64)


def require(ok, message):
    s.require(ok, message)


def committed(path):
    require(s.git('show', 'HEAD:'+str(path)) == path.read_bytes(),
            'Not committed or changed: '+str(path))


def verified_records():
    records, _ = s.inventory()
    accepted = []
    rejected = []
    for fid, lock in records.items():
        path = s.RECEIPTS / (fid+'.json')
        if not path.exists():
            rejected.append({'fixture_id':fid,'reason':'missing_receipt'})
            continue
        try:
            r = s.read(path)
            checksum = r.pop('receipt_sha256')
            require(checksum == s.digest(r), 'Receipt hash mismatch')
            r['receipt_sha256'] = checksum
            require(r['study']==s.STUDY and r['fixture_id']==fid and
                    str(r['nhl_game_id'])==str(lock['nhl_game_id']) and
                    r['record_sha256']==lock['record_sha256'], 'Receipt identity mismatch')
            require(r['status']=='verified_prestart', 'Invalid receipt status')
            require(s.utc(lock['snapshot_utc']) <= s.utc(lock['prepared_at_utc']) <=
                    s.utc(r['saved_at_utc']) < s.utc(lock['start_utc']), 'Late lock')
            require(s.utc(r['saved_at_utc']) <= s.utc(r['verified_at_utc']) <= s.now(),
                    'Invalid verification time')
            require(bool(r['github_run_id']) and bool(r['github_run_attempt']), 'Missing run identity')
            committed(path)
            lp = s.LOCKS / (fid+'.json')
            committed(lp)
            require(s.git('show', r['lock_commit']+':'+str(lp))==lp.read_bytes(),
                    'Original commit differs')
            require(set(lock['predictions'])==MODELS, 'Missing models')
            accepted.append((lock,r))
        except (ValueError, KeyError, TypeError, OSError, s.subprocess.CalledProcessError) as e:
            rejected.append({'fixture_id':fid,'reason':str(e)})
    accepted.sort(key=lambda x:(s.utc(x[1]['saved_at_utc']),x[0]['fixture_id']))
    require(len(accepted)<=s.LIMIT,'Too many verified locks')
    return accepted,rejected


def fetch_final(lock):
    if s.now() < s.utc(lock['start_utc']): return None
    gid=str(lock['nhl_game_id'])
    endpoint=f'/gamecenter/{gid}/landing'
    data=get(endpoint)
    require(str(data['id'])==gid and data['gameType']==2, 'Wrong NHL game')
    require((data['homeTeam']['abbrev'],data['awayTeam']['abbrev'])==
            (lock['inputs']['home'],lock['inputs']['away']), 'Team mismatch')
    require(abs((s.utc(data['startTimeUTC'])-s.utc(lock['start_utc'])).total_seconds())<=10800,
            'Start time mismatch')
    if data['gameState']!='OFF': return None
    h,a=regulation(data)
    return data,h,a,BASE+endpoint


def validated_result(path, lock, receipt):
    r=s.read(path); checksum=r.pop('result_sha256')
    require(checksum==s.digest(r),'Result hash mismatch');r['result_sha256']=checksum
    require(r['study']==s.STUDY and r['fixture_id']==lock['fixture_id'] and
            str(r['nhl_game_id'])==str(lock['nhl_game_id']) and
            r['record_sha256']==lock['record_sha256'] and
            r['receipt_sha256']==receipt['receipt_sha256'],'Result identity mismatch')
    require(r['source_sha256']==s.digest(r['official_payload']),'Source hash mismatch')
    d=r['official_payload']
    require(str(d['id'])==str(lock['nhl_game_id']) and
            (d['homeTeam']['abbrev'],d['awayTeam']['abbrev'])==
            (lock['inputs']['home'],lock['inputs']['away']), 'Source identity mismatch')
    h,a=regulation(d)
    require([h,a]==[r['home_60'],r['away_60']], 'Result score mismatch')
    require(s.utc(r['checked_at_utc'])>=s.utc(lock['start_utc']), 'Result too early')
    require(r['metrics']==evaluate(lock,h,a),'Metrics mismatch')
    return r


def settle(lock, receipt):
    path=RESULTS/(lock['fixture_id']+'.json')
    if path.exists(): return validated_result(path,lock,receipt)
    final=fetch_final(lock)
    if final is None: return None
    d,h,a,url=final
    r={'study':s.STUDY,'fixture_id':lock['fixture_id'],'nhl_game_id':lock['nhl_game_id'],
       'record_sha256':lock['record_sha256'],'receipt_sha256':receipt['receipt_sha256'],
       'checked_at_utc':s.now().isoformat(),'source':url,'source_sha256':s.digest(d),
       'official_payload':d,'home_60':h,'away_60':a,'metrics':evaluate(lock,h,a)}
    r['result_sha256']=s.digest(r);s.write_once(path,r)
    return r


def bins(probs, outcomes):
    p=np.asarray(probs); y=np.asarray(outcomes); rows=[]
    for i in range(10):
        mask=(p>=i/10)&((p<(i+1)/10) if i<9 else (p<=1))
        n=int(mask.sum())
        rows.append({'lo':i/10,'hi':(i+1)/10,'n':n,
                     'forecast_mean':float(p[mask].mean()) if n else None,
                     'observed_rate':float(y[mask].mean()) if n else None})
    return rows


def coverage(p,q,score1,score2):
    # Top 64 marginal cells suffice for the top 64 pair products; stable ties.
    a=np.asarray(p).ravel(); b=np.asarray(q).ravel()
    ia=np.argsort(-a,kind='stable')[:64]; ib=np.argsort(-b,kind='stable')[:64]
    joint=a[ia,None]*b[ib][None,:]
    order=np.argsort(-joint.ravel(),kind='stable')
    i,j=np.unravel_index(order,joint.shape)
    x=score1[0]*25+score1[1] if max(score1)<25 else -1
    y=score2[0]*25+score2[1] if max(score2)<25 else -1
    return {str(k):{'hit':bool(np.any((ia[i[:k]]==x)&(ib[j[:k]]==y))),
                    'mass':float(joint.ravel()[order[:k]].sum())} for k in KS}


def report(rows):
    # Rows are in lock order. Pair only fixed adjacent locks, never re-pair pending games.
    done=[(l,r) for l,r in rows if r is not None]
    pairs=[(rows[i],rows[i+1]) for i in range(0,len(rows)-1,2)
           if rows[i][1] is not None and rows[i+1][1] is not None]
    out={'study':s.STUDY,'locked':len(rows),'settled':len(done),'pending':len(rows)-len(done),
         'fixture_ids':[l['fixture_id'] for l,r in rows],
         'artificial_pair_policy':'Nonoverlapping adjacent locks, ordered by saved time and fixture ID; independent match product; stable tie order',
         'artificial_pairs':len(pairs),'actual_coupons':{'status':'not_available','n':0},
         'roi':{'status':'not_available_without_documented_actual_payouts_and_stakes'},'models':{}}
    for name in sorted(MODELS):
        mm=[next(x for x in r['metrics'] if x['model']==name) for l,r in done]
        scores={}
        for k in ('logloss_exact','logloss_1x2','brier_1x2','brier_over55','brier_over65'):
            vals=[x[k] for x in mm]
            scores[k]={'mean':float(np.mean(vals)) if vals and all(v is not None for v in vals) else None,
                       'n':len(vals),'undefined_or_infinite':sum(v is None for v in vals)}
        cal={}
        for label in ('p1','px','p2','over55','over65'):
            p=[];y=[]
            for l,r in done:
                h,a=r['home_60'],r['away_60'];p.append(l['predictions'][name]['summary'][label])
                y.append(int({'p1':h>a,'px':h==a,'p2':h<a,'over55':h+a>=6,'over65':h+a>=7}[label]))
            cal[label]=bins(p,y)
        cov={str(k):{'hits':0,'n':len(pairs),'mass_sum':0.0} for k in KS}
        for (l,r),(l2,r2) in pairs:
            c=coverage(l['predictions'][name]['grid'],l2['predictions'][name]['grid'],
                       (r['home_60'],r['away_60']),(r2['home_60'],r2['away_60']))
            for k,v in c.items():
                cov[k]['hits']+=int(v['hit']);cov[k]['mass_sum']+=v['mass']
        for v in cov.values():
            v['hit_rate']=v['hits']/v['n'] if v['n'] else None
            v['mean_predicted_coverage']=v['mass_sum']/v['n'] if v['n'] else None
        out['models'][name]={'metrics':scores,'calibration':cal,'coverage':cov}
    return out


def main():
    if s.approval() is None: return
    accepted,rejected=verified_records();rows=[];errors=[]
    for l,r in accepted:
        try: result=settle(l,r)
        except (ValueError,KeyError,TypeError,OSError,requests.RequestException) as e:
            errors.append({'fixture_id':l['fixture_id'],'reason':str(e)});result=None
        rows.append((l,result))
    latest=report(rows);latest['checked_at_utc']=s.now().isoformat()
    latest['unverified_candidates']=rejected;latest['result_errors']=errors
    REPORTS.mkdir(parents=True,exist_ok=True)
    target=REPORTS/'latest.json';temp=target.with_suffix('.tmp')
    temp.write_bytes(s.canonical(latest));temp.replace(target)
    for n in MILESTONES:
        if len(rows)>=n and all(r is not None for l,r in rows[:n]):
            path=REPORTS/f'milestone_{n}.json'
            milestone=report(rows[:n])
            if path.exists(): require(s.read(path)==milestone,'Milestone changed')
            else: s.write_once(path,milestone)
    print('VERIFIED_LOCKS:',len(rows),'/',s.LIMIT,'SETTLED:',latest['settled'])
    print('UNVERIFIED:',len(rejected),'RESULT_ERRORS:',len(errors))
    if len(rows)==s.LIMIT and latest['settled']==s.LIMIT: print('STUDY_COMPLETE')
    if rejected or errors: raise SystemExit(1)

if __name__=='__main__': main()
