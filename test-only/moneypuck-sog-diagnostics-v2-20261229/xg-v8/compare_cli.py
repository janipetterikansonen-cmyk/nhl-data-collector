"""One-shot offline TEST_ONLY comparison for future independent source receipts.

The CLI never fetches a network URL and never edits input files.
Receipt keys: sha256, bytes, status, utc, url (NHL additionally game/kind).
NHL directories optionally contain receipts.json and GAME-KIND.json.
"""
import argparse,json
from pathlib import Path
from collections import Counter
from detector import *
def nhl_dir(path):
    if path is None:return {}
    receipts=json.loads((path/'receipts.json').read_text());out={}
    for r in receipts:
        gid=r['game'];kind=r['kind'];require(type(gid)==int and kind in ('landing','play-by-play'),'NHL_RECEIPT_ID')
        key=(gid,kind);require(key not in out,'DUP_NHL_RECEIPT')
        out[key]=nhl_payload((path/f'{gid}-{kind}.json').read_bytes(),r)
    return out
def run(before,after,before_receipt,after_receipt,bnhl=None,anhl=None):
    a=mp_version(before.read_bytes(),json.loads(before_receipt.read_text()))
    b=mp_version(after.read_bytes(),json.loads(after_receipt.read_text()))
    changes=mp_delta(a,b);u,v=nhl_dir(bnhl),nhl_dir(anhl)
    all_games=set(changes)|{gid for gid,k in u.keys()|v.keys()}
    games=[]
    for gid in sorted(all_games):
        deltas={kind:official_delta(u[gid,kind],v[gid,kind]) if (gid,kind) in u and (gid,kind) in v else None for kind in ('landing','play-by-play')}
        comparable=[p for p in deltas.values() if p is not None]
        nhl_change=any(p['sog_changed'] for p in comparable) if comparable else None
        conflicts=[]
        for label,source in (('before',u),('after',v)):
            l,p=source.get((gid,'landing')),source.get((gid,'play-by-play'))
            if l and p:
                require(l['teams']==p['teams'],'NHL_ENDPOINT_TEAM_CONFLICT')
                if l['sog']!=p['sog']:conflicts.append(label)
        d=decision(changes.get(gid),nhl_change,endpoint_conflict=bool(conflicts))
        if len(comparable)!=2:d['labels'].append('INCOMPLETE_NHL_ENDPOINT_PAIR')
        # All official records must have same team orientation as MP if present.
        for source,label in ((u,'before'),(v,'after')):
            if gid in changes and changes[gid][label]:
                for kind in deltas:
                    if (gid,kind) in source:require(source[gid,kind]['teams']==changes[gid][label]['teams'],'CROSS_SOURCE_TEAM_CONFLICT')
        games.append(dict(game=gid,mp=changes.get(gid),nhl=deltas,endpoint_conflicts=conflicts,**d))
    return dict(scope='TEST_ONLY',before_receipt=a['receipt'],after_receipt=b['receipt'],games=games,diagnostic_label_counts=dict(Counter(l for g in games for l in g['labels'])),new_accepted=0,production_approved=False,odds_papi_credits=0)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('before-mp','after-mp','before-receipt','after-receipt','out'):p.add_argument('--'+arg,type=Path,required=True)
    p.add_argument('--before-nhl',type=Path);p.add_argument('--after-nhl',type=Path)
    a=p.parse_args();r=run(a.before_mp,a.after_mp,a.before_receipt,a.after_receipt,a.before_nhl,a.after_nhl)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k!='games'},indent=2))
