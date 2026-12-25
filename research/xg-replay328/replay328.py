"""Read-only 328-ID continuation, two fixed non-overlapping shards."""
import argparse,json,pathlib,sys,time
from collections import Counter
HERE=pathlib.Path(__file__).parent
sys.path.insert(0,str(HERE.parent/'xg-replay59'))
sys.path.insert(0,str(HERE.parent/'xg-replay106'))
from replay import audit,read_mp,fetch,sha
from replay106 import verify_source,SOURCE_HASH,SOURCE_URL
def validate_targets(t,prior1,prior2):
 assert t['protocol']=='XG60-REPLAY328-RESEARCH-v1'
 assert t['source_sha256']==SOURCE_HASH and t['source_url']==SOURCE_URL
 assert t['source_run_id']==51740769284 and t['source_artifact_id']==17830024838
 targets={x['id']:x for x in t['targets']}
 p1={x['id'] for x in prior1['targets']};p2={x['id'] for x in prior2['targets']}
 assert len(p1)==len(prior1['targets'])==59 and len(p2)==len(prior2['targets'])==106
 assert not p1&p2 and not (p1|p2)&set(targets)
 assert len(targets)==len(t['targets'])==328
 assert len(set(t['current_window_ids']))==len(t['current_window_ids'])==493
 assert set(targets)|p1|p2==set(t['current_window_ids'])
 return targets
def shard_targets(targets,shard):
 assert shard in (0,1)
 ids=sorted(targets)[shard*164:(shard+1)*164]
 assert len(ids)==164
 return {i:targets[i] for i in ids}
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument('--source-dir',required=True,type=pathlib.Path)
 ap.add_argument('--out',required=True,type=pathlib.Path)
 ap.add_argument('--shard',required=True,type=int,choices=(0,1))
 ap.add_argument('--offline',action='store_true')
 args=ap.parse_args();out=args.out;out.mkdir(parents=True,exist_ok=True)
 targets_raw=(HERE/'targets.json').read_bytes();t=json.loads(targets_raw)
 p1=json.loads((HERE.parent/'xg-replay59'/'targets.json').read_text())
 p2=json.loads((HERE.parent/'xg-replay106'/'targets.json').read_text())
 targets=shard_targets(validate_targets(t,p1,p2),args.shard)
 raw=(args.source_dir/'shots_2026.zip').read_bytes()
 receipt_raw=(args.source_dir/'source_receipt.json').read_bytes();receipt=json.loads(receipt_raw)
 verify_source(raw,receipt);(out/'source_receipt.json').write_bytes(receipt_raw)
 grouped=read_mp(raw,targets)
 pbdir=out/'pbp';pbdir.mkdir(exist_ok=True)
 got=[];pb_receipts=[]
 for gid,target in sorted(targets.items()):
  f=pbdir/f'{gid}.json';rp=pbdir/f'{gid}.receipt.json'
  try:
   url=f'https://api-web.nhle.com/v1/gamecenter/{gid}/play-by-play'
   if not args.offline:
    # Two runners, each paced at >=0.8 seconds per request including retry backoff.
    time.sleep(0.8)
    b,tm=fetch(url);f.write_bytes(b);rp.write_text(json.dumps({'id':gid,'url':url,'fetched_at':tm,'sha256':sha(b),'bytes':len(b)},indent=2)+'\n')
   b=f.read_bytes();r=json.loads(rp.read_text())
   assert r['sha256']==sha(b) and r['bytes']==len(b) and r['id']==gid and r['url']==url
   pb_receipts.append(r)
   a=audit(target,grouped[gid],json.loads(b));a['official_sha256']=r['sha256']
  except Exception as e:
   a={'id':gid,'status':'HOLD_FETCH_OR_SCHEMA','error':f'{type(e).__name__}: {e}','production_approved':False}
  got.append(a);print(gid,a['status'],flush=True)
 assert {r['id'] for r in got}==set(targets)
 report={'protocol':t['protocol'],'shard':args.shard,'production_approved':False,'target_sha256':sha(targets_raw),'source_sha256':sha(raw),'source_run_id':t['source_run_id'],'source_artifact_id':t['source_artifact_id'],'source_receipt':receipt,'counts':dict(Counter(a['status'] for a in got)),'records':got,'official_receipts':pb_receipts}
 (out/'report.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 print('COUNTS',report['counts'],'SOURCE',report['source_sha256'],'PINNED_SOURCE',True,'SHARD',args.shard,flush=True)
if __name__=='__main__':main()
