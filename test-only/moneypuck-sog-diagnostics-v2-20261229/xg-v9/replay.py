import argparse,json,hashlib
from pathlib import Path
from collections import Counter
from realign import *
# Import v8 comparison loader without colliding with this replay module.
from compare_cli import nhl_dir

def run(root):
    a=mp_version((root/'before.zip').read_bytes(),json.loads((root/'before.json').read_text()))
    b=mp_version((root/'after.zip').read_bytes(),json.loads((root/'after.json').read_text()))
    baseline=mp_delta(a,b)
    u,v=nhl_dir(root/'before'),nhl_dir(root/'after')
    require(u.keys()==v.keys(),'NHL_PAIR_COVERAGE')
    nine=sorted({g for g,k in u})
    require(len(nine)==9 and all((g,k) in u for g in nine for k in ('landing','play-by-play')),'NINE_SCOPE')
    totals=Counter();details={};version_changes={}
    for g in sorted(baseline):
        m=match(a['games'].get(g,{}),b['games'].get(g,{}));s=summarize(m)
        for k in ('exact','near_suggestions','unmatched_left','unmatched_right','renumbered_exact','exact_provider_xg_changes'):totals[k]+=s[k]
        totals['shotid_only_v8']+=baseline[g]['counts'].get('shotid_only',0)
        if s['near_suggestions'] or s['unmatched_left'] or s['unmatched_right'] or s['renumbered_exact'] or s['exact_provider_xg_changes']:version_changes[g]=dict(summary=s,unmatched_left=m['unmatched_left'] if g in a['games'] and g in b['games'] else None,unmatched_right=m['unmatched_right'] if g in a['games'] and g in b['games'] else None,whole_game_added=g not in a['games'])
        if g in nine:
            versions={}
            for name,src,mp in [('before',u,a),('after',v,b)]:
                l,p=src[g,'landing'],src[g,'play-by-play'];require(l['teams']==p['teams'],'ENDPOINT_TEAM')
                events,excluded=nhl_events(p)
                z=match(mp['games'][g],events);ss=summarize(z)
                sog=[sum(t['event'] in ('SHOT','GOAL') and t['team']==team for t in events.values()) for team in p['teams']]
                ss.update(official_pbp_counted_sog=sog,official_pbp_header_sog=p['sog'],official_landing_sog=l['sog'],excluded_so=excluded,
                    endpoint_sog_consistent=sog==p['sog']==l['sog'],mp_receipt=mp['receipt'],nhl_receipts=[l['receipt'],p['receipt']])
                versions[name]=dict(summary=ss,**z)
            temporal(u[g,'play-by-play']['receipt']['utc'],v[g,'play-by-play']['receipt']['utc'])
            # Compare pairs ignoring xG / evidence metadata, but never infer source history.
            same=versions['before']['pairs']==versions['after']['pairs'] and all(versions['before'][key]==versions['after'][key] for key in ('unmatched_left','unmatched_right'))
            details[g]=dict(mp_revision=s,versions=versions,alignment_unchanged=same)
    return dict(scope='TEST_ONLY',source_receipts=[a['receipt'],b['receipt']],games=len(baseline),season_mapping=dict(totals),version_changed_games=version_changes,nine=details,
                new_accepted=0,corrected_xg=None,production_approved=False,odds_papi_credits=0)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--inputs',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    r=run(a.inputs)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k!='nine'},indent=2))
    for g,d in r['nine'].items():
        s=d['versions']['after']['summary'];print(g,{k:s[k] for k in ('exact_regulation','exact_ot','near_suggestions','unmatched_left','unmatched_right','regulation_class_conflicts','ot_class_conflicts','endpoint_sog_consistent')},'same',d['alignment_unchanged'])
