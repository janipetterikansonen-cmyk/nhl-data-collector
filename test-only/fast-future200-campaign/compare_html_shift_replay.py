"""Independent result comparison; no source access or acceptance changes."""
import json,sys,pathlib,math,collections
P=pathlib.Path
def read(p):return json.loads(p.read_bytes())
def eq(a,b):return a==b
def diffs(a,b):
 if len(a)!=len(b):return {'lengths':[len(a),len(b)]}
 c=collections.Counter(); examples={}
 for i,(x,y) in enumerate(zip(a,b)):
  for k in set(x)|set(y):
   if x.get(k)!=y.get(k):
    c[k]+=1
    if k not in examples:examples[k]={'row':i,'left':x.get(k),'right':y.get(k)}
 return {'different_fields':dict(c),'examples':examples}
def xg(a,b):
 if len(a)!=len(b):return {'match':False,'reason':'row count'}
 aa={x['event_id']:x for x in a};bb={x['event_id']:x for x in b}
 if len(aa)!=len(a) or len(bb)!=len(b) or set(aa)!=set(bb):return {'match':False,'reason':'event IDs'}
 numeric=['xg_original','xg_recalculated']
 ids=all({k:v for k,v in aa[i].items() if k not in numeric}=={k:v for k,v in bb[i].items() if k not in numeric} for i in aa)
 err=max(abs(aa[i]['xg_recalculated']-bb[i]['xg_recalculated']) for i in aa)
 orig=all((aa[i]['xg_original'] is None and bb[i]['xg_original'] is None) or (aa[i]['xg_original'] is not None and bb[i]['xg_original'] is not None and abs(aa[i]['xg_original']-bb[i]['xg_original'])<=1e-10) for i in aa)
 totals={t:{'left':sum(r['xg_recalculated'] for r in a if r['team']==t),'right':sum(r['xg_recalculated'] for r in b if r['team']==t)} for t in sorted({r['team'] for r in a})}
 return {'match':ids and orig and err<=1e-10,'id_fields_exact':ids,'original_xg_match':orig,'events':len(a),'max_abs_error':err,'team_totals':totals}
def compare(root):
 report={'scope':'TEST_ONLY_OFFLINE_CONTROL_COMPARISON','production_approved':False,'accepted_new_snapshots':0,'nhl_calls':0,'games':[]}
 for g in (2026020152,2026020153):
  d=root/str(g);a=root/'replay'/f'{g}-archived-json';b=root/'replay'/f'{g}-html-derived';o={'id':g}
  try:
   ar,br,ref=map(read,[a/'fast-raw.json',b/'fast-raw.json',d/'fast-raw.json'])
   at,bt,tr=map(read,[a/'direct-lineage.json',b/'direct-lineage.json',d/'direct-lineage.json'])
   ae,be,er=map(read,[a/'fast-events.json',b/'fast-events.json',d/'fast-events.json'])
   af,bf=map(read,[a/'features.json',b/'features.json'])
   o.update(baseline_raw_exact=ar==ref,baseline_lineage_exact=at==tr,baseline_xg=xg(ae,er),html_raw_exact=ar==br,html_raw_differences=diffs(ar,br),html_lineage_exact=at==bt,html_features_exact=af==bf,html_xg=xg(ae,be))
   # Full raw equivalence demanded; display-only differences reported, not silently approved.
   o['status']='CONTROL_EXACT' if all([o['baseline_raw_exact'],o['baseline_lineage_exact'],o['baseline_xg']['match'],o['html_raw_exact'],o['html_lineage_exact'],o['html_features_exact'],o['html_xg']['match']]) else 'HOLD'
  except Exception as e:o.update(status='HOLD',error=str(e))
  report['games'].append(o)
 return report
if __name__=='__main__':
 root=P(sys.argv[1]);r=compare(root);p=root/'comparison.json'
 if p.exists():raise ValueError('refusing overwrite')
 p.write_text(json.dumps(r,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(r,ensure_ascii=False))
 sys.exit(0 if all(g['status']=='CONTROL_EXACT' for g in r['games']) else 2)
