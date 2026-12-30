"""TEST_ONLY cross-source diagnostic for a fixed 34+7 cohort; no acceptance."""
import argparse,csv,io,json,sys,zipfile
from pathlib import Path
from decimal import Decimal as D
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v10' if (HERE.parent/'xg-v10').exists() else 'v10')))
from feature_audit import type_status,successor_link,observed_sog,SOG,FIELDS
from realign import match,nhl_events,dec
from detector import checked_bytes,mp_row,mp_version,require,sha,canonical,nhl_payload
from prepare import OLD,normal
def pinned(path):
    b=path.read_bytes();require(sha(b)==OLD,'ARCHIVE_SHA')
    z=zipfile.ZipFile(io.BytesIO(b));require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'ARCHIVE_CRC')
    return z
def load(path):
    with pinned(path) as z:
        a=json.loads(z.read('fresh/audit-detail.json'));cohort={int(x['game']):x['cohort'] for x in a}
        require(len(a)==len(cohort)==41 and Counter(cohort.values())=={'original_rejected':34,'recent_verified_control':7},'COHORT')
        mr=json.loads(z.read('fresh/mp-receipt.json'));require('status' not in mr,'EXPECTED_ARCHIVED_RECEIPT_SCHEMA')
        mr['status']=200;mr=normal(mr);blob=checked_bytes(z.read('fresh/shots_2026.zip'),mr)
        v=mp_version(blob,mr);raw=defaultdict(dict)
        with zipfile.ZipFile(io.BytesIO(blob)) as zz:
            with zz.open(zz.namelist()[0]) as f:
                reader=csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig'));require(FIELDS<=set(reader.fieldnames),'MP_FEATURE_SCHEMA')
                for r in reader:
                    g=mp_row(r)[0]
                    if g[0] in cohort:raw[g[0]][g[1]]=r
        require(set(raw)==set(cohort),'COHORT_MP')
        src={}
        for rr in json.loads(z.read('fresh/nhl-receipts.json')):
            r=normal(rr,True);g,k=r['game'],r['kind'];require((g,k) not in src and g in cohort,'NHL_SCOPE')
            src[g,k]=nhl_payload(z.read(f'fresh/{g}-{k}.json'),r)
        require(set(src)=={(g,k) for g in cohort for k in ('landing','play-by-play')},'NHL_SCOPE')
    return cohort,v,raw,src
def classify(raw,mp,landing,pbp):
    require(landing['teams']==pbp['teams'],'TEAM_CONFLICT')
    events,_=nhl_events(pbp);m=match(mp,events)
    ordered=pbp['payload']['plays'];indices={e['eventId']:i for i,e in enumerate(ordered)}
    require(len(indices)==len(ordered) and all(ordered[i]['sortOrder']<ordered[i+1]['sortOrder'] for i in range(len(ordered)-1)),'PBP_ORDER')
    byid={e['eventId']:e for e in ordered};home,away=pbp['teams']
    exact={p['left']:p for p in m['pairs'] if p['mode']=='EXACT_UNIQUE_PHYSICAL'}
    require(set(raw)==set(mp),'RAW_BIND')
    order=sorted(raw);nxt=dict(zip(order,order[1:]));flags=defaultdict(set);details=defaultdict(list);counts=Counter()
    def tag(i,reason):
        if mp[i]['period']<=3:flags[i].add(reason)
    for i,r in raw.items():observed_sog(r)
    for i,p in exact.items():
        r=raw[i];e=byid[p['right']];k=p['period'];counts['exact_reg' if k<=3 else 'exact_ot']+=1
        if p['class_conflict']:
            reason='exact_shot_miss_conflict' if {p['left_class'],p['right_class']}=={'SHOT','MISS'} else 'exact_other_class_conflict'
            tag(i,reason);details[reason].append(p)
            j=nxt.get(i)
            if j in exact:
                s=successor_link(r,raw[j],e,byid[exact[j]['right']],ordered,indices,home,away);s.update(prior_id=i,prior_official_id=p['right'])
                details['successor_checks'].append(s)
                if s['status']=='VERIFIED_PREDECESSOR_FEATURE_CONFLICT':tag(j,'verified_previous_event_conflict')
            else:details['successor_unproved'].append(dict(prior_id=i,next_mp_id=j,reason='NO_EXACT_SUCCESSOR'))
        if p['right_class']!='BLOCK':
            t=type_status(r['shotType'],e['details'].get('shotType'));counts['type_'+t]+=1
            if t!='AGREE':
                tag(i,'shot_type_gap');details['shot_type_gap'].append(dict(id=i,official_id=p['right'],period=k,team=p['team'],mp_type=r['shotType'],nhl_type=e['details'].get('shotType'),status=t,published_xg=r['xGoal']))
    for p in m['pairs']:
        if p['mode']!='EXACT_UNIQUE_PHYSICAL':
            tag(p['left'],'near_suggestion_not_exact');details['near_suggestions'].append(p)
    for p in m['unmatched_left']:
        tag(p['id'],'unmatched_mp');details['unmatched_mp'].append(p)
    for p in m['unmatched_right']:
        if p['event']=='BLOCK':counts['unmatched_nhl_block']+=1
        else:details['unmatched_nhl_unblocked'].append(p)
    sog={}
    for i,t in enumerate((home,away)):
        s=Counter()
        for p in mp.values():
            if p['team']==t:s['mp_reg' if p['period']<=3 else 'mp_ot']+=int(p['event'] in SOG)
        for p in events.values():
            if p['team']==t:s['nhl_reg' if p['period']<=3 else 'nhl_ot']+=int(p['event'] in SOG)
        # Replacing exact SHOT/MISS labels only: not a re-score; no attempt insertion/deletion.
        delta=sum(int(p['right_class'] in SOG)-int(p['left_class'] in SOG) for p in exact.values() if p['team']==t and p['period']<=3 and {p['left_class'],p['right_class']}=={'SHOT','MISS'})
        s['shadow_reg_exact_label_only']=s['mp_reg']+delta;s['shadow_reg_residual']=s['shadow_reg_exact_label_only']-s['nhl_reg']
        s['landing_full']=landing['sog'][i];s['pbp_header_full']=pbp['sog'][i];s['pbp_counted_full']=s['nhl_reg']+s['nhl_ot'];s['official_endpoint_agree']=s['landing_full']==s['pbp_header_full']==s['pbp_counted_full']
        sog[t]=dict(s)
    groups=defaultdict(D);group_n=Counter()
    exposure=[]
    for i,tags in sorted(flags.items()):
        r=raw[i];x=D(r['xGoal']);exposure.append(dict(id=i,team=mp[i]['team'],xg=dec(x),reasons=sorted(tags)))
        for k in sorted(tags):groups[k]+=x;group_n[k]+=1
    complete=all(p['period']>3 or p['mode']=='EXACT_UNIQUE_PHYSICAL' and p['right_class'] in ('SHOT','MISS','GOAL') and (p['left_class']==p['right_class'] or {p['left_class'],p['right_class']}=={'SHOT','MISS'}) for p in m['pairs']) and not any(p['period']<=3 for p in m['unmatched_left']) and not any(p['period']<=3 and p['event']!='BLOCK' for p in m['unmatched_right'])
    endpoint=all(t['official_endpoint_agree'] for t in sog.values());shadow=all(t['shadow_reg_residual']==0 for t in sog.values())
    xg={t:dec(sum((p['xg'] for p in mp.values() if p['period']<=3 and p['team']==t),D(0))) for t in (home,away)}
    return dict(teams=[home,away],counts=dict(counts),reg_mp_rows=sum(p['period']<=3 for p in mp.values()),reg_nhl_unblocked=sum(p['period']<=3 and p['event']!='BLOCK' for p in events.values()),sog=sog,
      complete_reg_exact_unblocked_mapping=complete,all_official_full_sog_agree=endpoint,shadow_reg_sog_matches=shadow,
      label_only_structural_candidate=bool(complete and endpoint and shadow),details=dict(details),exposure=exposure,exposure_counts=dict(group_n),exposure_xg={k:dec(v) for k,v in sorted(groups.items())},union_exposure_xg=dec(sum((D(p['xg']) for p in exposure),D(0))),published_reg_xg=xg,corrected_xg=None,status='HOLD_TEST_ONLY',production_approved=False)
def run(path):
    cohort,mp,raw,src=load(path);games={};summary={}
    for g,c in sorted(cohort.items()):
        l,p=src[g,'landing'],src[g,'play-by-play']
        try:a=classify(raw[g],mp['games'][g],l,p)
        except (ValueError,KeyError,ArithmeticError,TypeError) as e:
            a=dict(status='HOLD_TEST_ONLY',error=type(e).__name__+': '+str(e),corrected_xg=None,production_approved=False)
        games[g]=dict(cohort=c,mp_raw_sha=sha(canonical(raw[g])),nhl_receipts=[l['receipt'],p['receipt']],**a)
    for c in sorted(set(cohort.values())):
        gs=[g for g in games.values() if g['cohort']==c];ok=[g for g in gs if 'error' not in g];n=Counter();xs=defaultdict(D);cat=Counter()
        for g in ok:
            n.update(g['exposure_counts']);cat.update(g['counts'])
            for k,x in g['exposure_xg'].items():xs[k]+=D(x)
        summary[c]=dict(games=len(gs),diagnostic_completed=len(ok),diagnostic_held_on_error=len(gs)-len(ok),reg_mp_rows=sum(g['reg_mp_rows'] for g in ok),reg_nhl_unblocked=sum(g['reg_nhl_unblocked'] for g in ok),complete_reg_exact_unblocked_mapping=sum(g['complete_reg_exact_unblocked_mapping'] for g in ok),all_official_full_sog_agree=sum(g['all_official_full_sog_agree'] for g in ok),shadow_reg_sog_matches=sum(g['shadow_reg_sog_matches'] for g in ok),label_only_structural_candidate=sum(g['label_only_structural_candidate'] for g in ok),counts=dict(cat),exposure_counts=dict(n),exposure_xg={k:dec(v) for k,v in sorted(xs.items())},union_exposed_rows=sum(len(g['exposure']) for g in ok),union_exposure_xg=dec(sum((D(g['union_exposure_xg']) for g in ok),D(0))))
    return dict(scope='TEST_ONLY',archive_sha256=OLD,mp_receipt=mp['receipt'],summary=summary,games=games,corrected_xg=None,new_accepted=0,production_approved=False,odds_papi_credits=0)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=run(a.archive)
    with a.out.open('x') as f:json.dump(r,f,separators=(',',':'),allow_nan=False);f.write('\n')
    print(json.dumps(r['summary'],indent=2))
    print('HELD ERRORS',[(k,v['error']) for k,v in r['games'].items() if 'error' in v])
