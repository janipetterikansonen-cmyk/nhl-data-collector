"""Offline TEST_ONLY, source revision audit. No source mutation, no new acceptance."""
import argparse, hashlib, json, pathlib, sys, tempfile, zipfile
from collections import Counter
PARENT=pathlib.Path(__file__).resolve().parent.parent
sys.path[:0]=[str(PARENT),str(PARENT/'event-v3'),str(PARENT/'xg-v4')]
from replay import verify_and_read, MP_SHA, baseline_direct
from baseline import load_shots,team
from resolver import parse_mp,parse_nhl,resolve,require
from audit import IDS,inspect
NEW_SHA='7b0aa3c99818ad9ccf5015a61d26833ac44276777a83e2acd0c935102afe76ee'
def sha(blob):return hashlib.sha256(blob).hexdigest()
def digest(rows):
    return sha(json.dumps(sorted(rows,key=lambda x:x['shotID']),sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())
def compare_event_keys(old,new):
    # Source-local shotID is NOT a durable key across nightly downloads.
    # Require unique within-game event id AND unchanged physical identity.
    keys=('game_id','period','time','teamCode','shooterPlayerId','xCord','yCord')
    a={r['id']:r for r in old};b={r['id']:r for r in new}
    require(len(a)==len(old) and len(b)==len(new),'AMBIGUOUS_EVENT_ID')
    changed=[];reassigned=[];unmatched=[];fields=Counter()
    for k in sorted(a.keys()&b.keys()):
        u,v=a[k],b[k]
        require(all(f in u and f in v for f in keys),'EVENT_KEY_MISSING')
        if any(u[f]!=v[f] for f in keys):
            unmatched.append(k);continue
        diff=sorted(f for f in u.keys()|v.keys() if f!='shotID' and u.get(f)!=v.get(f))
        if diff:changed.append(k);fields.update(diff)
        if u['shotID']!=v['shotID']:reassigned.append(k)
    return dict(event_id_added=sorted(b.keys()-a.keys()),event_id_removed=sorted(a.keys()-b.keys()),
        physical_identity_changed=unmatched,other_fields_changed=changed,other_changed_fields=dict(fields),
        shot_id_reassigned=reassigned,stable_excluding_shot_id=not(a.keys()^b.keys() or unmatched or changed))
def compare_rows(old,new):
    a={r['shotID']:r for r in old};b={r['shotID']:r for r in new}
    require(len(a)==len(old) and len(b)==len(new),'DUPLICATE_SHOT')
    diff=Counter();changed=[]
    for k in sorted(a.keys()&b.keys()):
        fields=sorted(f for f in a[k].keys()|b[k].keys() if a[k].get(f)!=b[k].get(f))
        if fields:changed.append(k);diff.update(fields)
    return dict(old_rows=len(old),new_rows=len(new),old_digest=digest(old),new_digest=digest(new),
        added=sorted(b.keys()-a.keys()),removed=sorted(a.keys()-b.keys()),changed=changed,changed_fields=dict(diff),
        same_rows_by_id=a==b,original_order_equal=old==new,**compare_event_keys(old,new))
def read_nhl(folder,receipt,gid,kind):
    r=receipt[(gid,kind)];b=(folder/f'{gid}-{kind}.json').read_bytes()
    require(r['status']==200 and r['sha256']==sha(b) and r['bytes']==len(b),'NHL_RECEIPT')
    j=json.loads(b);require(j['id']==gid and j['gameState'] in ('FINAL','OFF'),'NHL_ID_STATE')
    return j
def sog(j):
    return {team(j[k]['abbrev']):j[k]['sog'] for k in ('homeTeam','awayTeam')}
def run(archive,latest,projection,nhl):
    p=json.loads(projection.read_text());records={r['nhl_game_id']:r for r in p['records']};target={r['nhl_game_id']:r for r in p['target']}
    require(len(records)==len(target)==195 and records.keys()==target.keys(),'PROJECTION')
    blob=latest.read_bytes();require(sha(blob)==NEW_SHA,'NEW_SHA')
    with zipfile.ZipFile(latest) as z:require(z.testzip() is None,'NEW_CRC')
    nr=json.loads((nhl/'nhl-receipt.json').read_text())
    receipt={(r['game'],r['kind']):r for r in nr};require(len(nr)==len(receipt)==18 and set(receipt)=={(i,k) for i in IDS for k in ('play-by-play','landing')},'RECEIPT_SCOPE')
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t);old,detail,manifest=verify_and_read(archive,root)
        oldrows=load_shots(old,set(records));newrows=load_shots(blob,set(records));cohort={x['game']:x for x in detail}
        g=[];all195=[]
        for i in sorted(records):
            a=oldrows.get(i,[]);b=newrows.get(i,[]);c=compare_rows(a,b)
            baseline_old=baseline_direct(a,records[i]);baseline_new=baseline_direct(b,records[i])
            all195.append(dict(game=i,**c,old_baseline=baseline_old,new_baseline=baseline_new,actual_status=target[i]['status'],baseline_equal=baseline_old==baseline_new))
            if i not in cohort:continue
            rec=dict(game=i,cohort=cohort[i]['cohort'],**c)
            # Do not silently call a changed source stable just because counts match.
            if i in IDS:
                j=read_nhl(nhl,receipt,i,'play-by-play');landing=read_nhl(nhl,receipt,i,'landing')
                oldj=json.loads((root/'fresh'/f'{i}-play-by-play.json').read_text())
                oldl=json.loads((root/'fresh'/f'{i}-landing.json').read_text())
                d=cohort[i];a4=inspect(a,oldj,d,records[i]);b4=inspect(b,j,d,records[i])
                rec.update(nhl_pbp_exact_json=j==oldj,nhl_landing_exact_json=landing==oldl,
                    nhl_landing_sog=sog(landing),nhl_pbp_sog=sog(j),original_target_sog=sog(records[i]['official_payload']),
                    v4_diagnostic_equal=a4==b4,class_conflicts=b4['class_conflicts'],successor_dependencies=b4['successor_dependencies'],
                    shot_type_gaps=b4['shot_type_gaps'],overtime=b4['overtime'],original_xg_60=b4['original_xg_60'],
                    verified_replacement_xg=None,status='HOLD')
            g.append(rec)
    matched=[r for r in all195 if r['new_baseline']['status']==target[r['game']]['status']=='verified']
    exact=sum(all(r['new_baseline'][k]==target[r['game']][k] for k in ('xg_home_60','xg_away_60')) for r in matched)
    nine=[r for r in g if r['game'] in IDS]
    return dict(scope='TEST_ONLY',old_sha256=MP_SHA,new_sha256=NEW_SHA,actual_target_sha256=p['source_sha256'],exact_target_source_available=False,
        manifest_verified=manifest,cohort_41_same_rows=sum(r['same_rows_by_id'] for r in g),cohort_41_same_order=sum(r['original_order_equal'] for r in g),
        cohort_41_rows=sum(r['new_rows'] for r in g),nine_same_full_source_rows=sum(r['same_rows_by_id'] for r in nine),
        nine_same_diagnostics=sum(r['v4_diagnostic_equal'] for r in nine),nine_same_nhl_pbp=sum(r['nhl_pbp_exact_json'] for r in nine),nine_same_nhl_landing=sum(r['nhl_landing_exact_json'] for r in nine),
        all195_same_rows=sum(r['same_rows_by_id'] for r in all195),all195_same_order=sum(r['original_order_equal'] for r in all195),
        all195_same_baseline=sum(r['baseline_equal'] for r in all195),all195_same_excluding_shot_id=sum(r['stable_excluding_shot_id'] for r in all195),shot_id_reassigned_rows=sum(len(r['shot_id_reassigned']) for r in all195),actual_verified_comparable=len(matched),actual_verified_xg_exact=exact,
        changed_games=[r for r in all195 if not r['original_order_equal'] or not r['baseline_equal']],
        all195_row_digests=[{k:r[k] for k in ('game','old_rows','new_rows','old_digest','new_digest','same_rows_by_id','original_order_equal','baseline_equal')} for r in all195],
        nine_verified_corrections=0,new_accepted=0,production_approved=False,odds_papi_credits=0,games=g)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('archive','latest','projection','nhl','out'):p.add_argument('--'+arg,type=pathlib.Path,required=True)
    a=p.parse_args();r=run(a.archive,a.latest,a.projection,a.nhl)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k not in ('games','changed_games','all195_row_digests')},indent=2))
