"""Research-only extension of replay59, pinned to its exact MoneyPuck bytes."""
import argparse, json, pathlib, sys, time
from collections import Counter
HERE=pathlib.Path(__file__).parent
# The previous verifier remains unchanged, and the same module is imported.
sys.path.insert(0,str(HERE.parent/'xg-replay59'))
from replay import audit, read_mp, fetch, sha
SOURCE_HASH='6c3fe43bc8174a8d6228e3e5261e28678e18813e471e406d77452897983fe3f0'
SOURCE_URL='https://peter-tanner.com/moneypuck/downloads/shots_2026.zip'
def validate_targets(t,prior):
 assert t['protocol']=='XG60-REPLAY106-RESEARCH-v1'
 assert t['source_sha256']==SOURCE_HASH and t['source_url']==SOURCE_URL
 assert t['source_run_id']==51740769284 and t['source_artifact_id']==17830024838
 targets={x['id']:x for x in t['targets']}
 assert len(targets)==len(t['targets'])==106
 assert len(prior['targets'])==59 and len({x['id'] for x in prior['targets']})==59
 assert not set(targets)&{x['id'] for x in prior['targets']}
 return targets
def verify_source(raw,receipt):
 assert sha(raw)==SOURCE_HASH==receipt['sha256']
 assert len(raw)==receipt['bytes']==8028021
 assert receipt['source_url']==SOURCE_URL
 return True
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument('--source-dir',required=True,type=pathlib.Path)
 ap.add_argument('--out',required=True,type=pathlib.Path)
 ap.add_argument('--offline',action='store_true')
 args=ap.parse_args();out=args.out;out.mkdir(parents=True,exist_ok=True)
 targets_raw=(HERE/'targets.json').read_bytes();t=json.loads(targets_raw)
 prior=json.loads((HERE.parent/'xg-replay59'/'targets.json').read_text())
 targets=validate_targets(t,prior)
 raw=(args.source_dir/'shots_2026.zip').read_bytes()
 receipt_raw=(args.source_dir/'source_receipt.json').read_bytes();receipt=json.loads(receipt_raw)
 verify_source(raw,receipt)
 (out/'source_receipt.json').write_bytes(receipt_raw)
 grouped=read_mp(raw,targets)
 pbdir=out/'pbp';pbdir.mkdir(exist_ok=True)
 got=[];pb_receipts=[]
 for gid,target in sorted(targets.items()):
  f=pbdir/f'{gid}.json';rp=pbdir/f'{gid}.receipt.json'
  try:
   url=f'https://api-web.nhle.com/v1/gamecenter/{gid}/play-by-play'
   if not args.offline:
    time.sleep(0.35)
    b,tm=fetch(url);f.write_bytes(b);rp.write_text(json.dumps({'id':gid,'url':url,'fetched_at':tm,'sha256':sha(b),'bytes':len(b)},indent=2)+'\n')
   b=f.read_bytes();r=json.loads(rp.read_text())
   assert r['sha256']==sha(b) and r['bytes']==len(b) and r['id']==gid and r['url']==url
   pb_receipts.append(r)
   a=audit(target,grouped[gid],json.loads(b));a['official_sha256']=r['sha256']
  except Exception as e:
   a={'id':gid,'status':'HOLD_FETCH_OR_SCHEMA','error':f'{type(e).__name__}: {e}','production_approved':False}
  got.append(a);print(gid,a['status'],flush=True)
 assert {r['id'] for r in got}==set(targets)
 report={'protocol':t['protocol'],'production_approved':False,'target_sha256':sha(targets_raw),'source_sha256':sha(raw),'source_run_id':t['source_run_id'],'source_artifact_id':t['source_artifact_id'],'source_receipt':receipt,'counts':dict(Counter(a['status'] for a in got)),'records':got,'official_receipts':pb_receipts}
 (out/'report.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 print('COUNTS',report['counts'],'SOURCE',report['source_sha256'],'PINNED_SOURCE',True,flush=True)
if __name__=='__main__':main()
