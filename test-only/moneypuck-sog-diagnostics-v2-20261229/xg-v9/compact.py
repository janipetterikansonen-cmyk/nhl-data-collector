"""Preserve exception-level evidence; exact normal pairs remain reproducible."""
import argparse,json,hashlib
from pathlib import Path
from decimal import Decimal
from collections import Counter
def run(path):
    raw=path.read_bytes();d=json.loads(raw);totals=Counter();classes=Counter();unmatched=Counter();exposure=Decimal(0)
    for g,x in d['nine'].items():
        for label,z in x['versions'].items():
            pairs=z.pop('pairs');summary=z['summary']
            z['all_pairs_sha256']=hashlib.sha256(json.dumps(pairs,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            z['exceptions']=[p for p in pairs if p['class_conflict'] or p['mode']!='EXACT_UNIQUE_PHYSICAL']
            z['exact_pair_ids']=' '.join(f"{p['left']}:{p['right']}" for p in pairs if p['mode']=='EXACT_UNIQUE_PHYSICAL')
            # Normal blocked events have no MP unblocked-attempt row.
            z['unmatched_right_counts']=dict(Counter(p['event'] for p in z['unmatched_right']))
            z['unmatched_right']=[p for p in z['unmatched_right'] if p['event']!='BLOCK' or p['candidates']]
            if label=='after':
                totals.update({k:summary[k] for k in ('exact','exact_regulation','exact_ot','near_suggestions','unmatched_left','unmatched_right','regulation_class_conflicts','ot_class_conflicts')})
                classes.update(p['left_class']+'_TO_'+p['right_class'] for p in z['exceptions'] if p['class_conflict'])
                unmatched.update(z['unmatched_right_counts'])
                exposure+=sum((Decimal(p['left_xg']) for p in z['exceptions'] if p['period']<=3 and p['class_conflict'] and p['left_xg'] is not None),Decimal(0))
    d['full_report_sha256']=hashlib.sha256(raw).hexdigest();d['nine_latest_totals']=dict(totals)
    d['nine_latest_class_directions']=dict(classes);d['nine_latest_unmatched_nhl']=dict(unmatched)
    d['nine_latest_class_conflict_xg_exposure']=str(exposure)
    return d
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('full',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    with a.out.open('x') as f:json.dump(run(a.full),f,indent=2,allow_nan=False);f.write('\n')
