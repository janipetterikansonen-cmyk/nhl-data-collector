"""One fixed read-only actual HTML diagnostic, four NHL GETs maximum.
No aliases, no source modification, no live data acceptance, no R/xG replay.
"""
import collections as C, json, os, pathlib as pl, re, sys
from unittest.mock import patch
import socket
import ot_so_adapter as a
from ot_so_real_structure import _parse_real_body
from shift_diagnostic import fetch,verify,Table,PLAYER,SHIFT,norm
P=pl.Path
REQ=a.REQ;SHA=a.SHA
PLAN_SHA='583f7c0270ec76074810a3435862dd73f689c191cfea801d352cc9a4ddae6f88'
GAMES=(2026020094,2026020112)
FILES=('fast-pbp-source.json','fast-shift-source.json','fast-raw.json','direct-lineage.json','fast-events.json')
def load(p):return json.loads(p.read_bytes())
def emit(p,o):
    REQ(not p.exists(),'refusing overwrite '+p.name)
    p.write_text(json.dumps(o,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
def url(g,s):
    REQ(g in GAMES and s in ('home','away'),'fixed scope')
    return f'https://www.nhl.com/scores/htmlreports/20262027/T{"H" if s=="home" else "V"}{str(g)[4:]}.HTM'
def plan(p):
    REQ(SHA(p.read_bytes())==PLAN_SHA,'fixed prior proposal pin')
    x=load(p)
    REQ(x['scope']=='PROPOSED_TEST_ONLY_NOT_AUTHORIZED' and x['approval_required'] is True and x['proposed_max_nhl_requests']==4 and x['approved_nhl_requests']==0 and x['proposed_odds_papi_credits']==0 and x['original_gate_unchanged'] is True and x['production_approved'] is False,'proposal scope')
    REQ(x['matrix_sha256']==a.MATRIX_SHA and x['no_new_aliases'] and x['no_retries'] and x['no_pbp_or_shift_api'] and x['no_xg_replay_until_real_structure_verified'],'proposal guards')
    REQ([r['gameId'] for r in x['games']]==list(GAMES) and all(r['proposed_urls']==[{'side':s,'url':url(r['gameId'],s)} for s in ('home','away')] for r in x['games']),'fixed request list')
    return {r['gameId']:r for r in x['games']}
def out_sources(out,g):
    row=plan(out/'proposed-pilot.json')[g];d=out/str(g)
    REQ(SHA((out/'matrix-v3.json').read_bytes())==a.MATRIX_SHA and SHA((out/'name-map.json').read_bytes())==a.MAP_SHA,'matrix/map pin')
    REQ(set(row['source_pins'])==set(FILES),'source pin names')
    for n,h in row['source_pins'].items():REQ(SHA((d/n).read_bytes())==h,'source pin '+n)
    p,s,raw,ln,ev=(load(d/n) for n in FILES)
    REQ(p['id']==g and p['awayTeam']['abbrev']+'@'+p['homeTeam']['abbrev']==row['match'] and p['gameOutcome']['lastPeriodType']==row['last_period_type'],'game/type/teams')
    bounds,_=a.bound_period(p);valid,markers=a.checked_shifts(p,s,bounds);refs=a.verify_raw(p,valid,raw,ln,ev,bounds)
    REQ(bounds[4]==row['ot_played_seconds'] and len(valid)==row['all_shift_rows'] and sum(r['period']==4 for r in valid)==row['ot_shift_rows'] and len(ev)==row['archived_regulation_xg_events'],'fixed archived expectations')
    v=load(d/'snapshot-verification.json');rc=load(d/'receipt.json')
    REQ(v['id']==g and v['status']=='RESEARCH_SOURCE_SNAPSHOT_VERIFIED' and v['production_approved'] is False and v['fast_events_sha256']==row['source_pins']['fast-events.json'] and rc['id']==g and rc['scope']=='TEST_ONLY' and rc['production_approved'] is False and rc['fast_raw_sha256']==row['source_pins']['fast-raw.json'] and rc['direct_lineage_sha256']==row['source_pins']['direct-lineage.json'],'snapshot/receipt scope')
    for t in row['targets']:
        e=a.nm.target_entry(p,s,raw,t['playerId'])
        REQ(all(e[k]==t[k] for k in t),'archived identity')
    return row,p,valid
def preflight(base,matrix,proposal,out):
    REQ(not out.exists(),'refusing overwrite')
    pp=plan(proposal)
    with patch.object(socket,'socket',side_effect=AssertionError('network prohibited')):
        c=a.load_controls(base,matrix)
        for g in GAMES:
            r=c[g]['report'];q=pp[g]
            REQ(all(r[k]==q[k] for k in ('source_pins','archive_sha256','targets','all_shift_rows','ot_shift_rows','last_period_type','ot_played_seconds','archived_regulation_xg_events','match')),'prior audit scope')
        out.mkdir()
        (out/'proposed-pilot.json').write_bytes(proposal.read_bytes())
        (out/'matrix-v3.json').write_bytes(matrix.read_bytes())
        (out/'name-map.json').write_bytes((base/'fast_future200_stage16/name-map.json').read_bytes())
        with a.nm.open_pinned(base/'fast_future200_stage8/batch-01.zip') as z:
            for g in GAMES:
                d=out/str(g);d.mkdir()
                for n in FILES+('snapshot-verification.json','receipt.json','target.json'):
                    (d/n).write_bytes(z.read(f'{g}/{n}'))
                out_sources(out,g)
        emit(out/'preflight.json',{'scope':'TEST_ONLY','production_approved':False,'original_gate_unchanged':True,'proposal_sha256':PLAN_SHA,'source_approved_for_diagnostic_only':True,'max_nhl_requests':4,'odds_papi_credits':0,'accepted_new_snapshots':0,'real_locks':0,'games':list(GAMES),'source_archive_sha256':a.nm.PIN['batch-01.zip'],'request_urls':[url(g,s) for g in GAMES for s in ('home','away')]})
def collect(out):
    gate=load(P('route-receipt.json'));REQ(gate['original_gate']=='PASS' and gate['route']=='ORIGINAL_SOURCE19_TEST_ONLY' and gate['production_approved'] is False,'original source gate')
    REQ(os.environ.get('GITHUB_REF')=='refs/heads/test-only/xg-replay59-20261225' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1','execution guard')
    pf=load(out/'preflight.json');REQ(pf['proposal_sha256']==PLAN_SHA and pf['source_approved_for_diagnostic_only'] is True and pf['max_nhl_requests']==4 and pf['request_urls']==[url(g,s) for g in GAMES for s in ('home','away')],'authorized fixed scope')
    for g in GAMES:out_sources(out,g)
    j=out/'request-journal.jsonl'
    REQ(not j.exists() and not (out/'request-summary.json').exists() and not any((out/str(g)/(s+'.'+n)).exists() for g in GAMES for s in ('home','away') for n in ('receipt.json','raw','headers')),'source attempt already begun')
    attempted=[];failure=None
    for g in GAMES:
        for s in ('home','away'):
            try:
                target={'id':g,'side':s,'url':url(g,s)}
                with j.open('a') as f:f.write(json.dumps(target,sort_keys=True)+'\n');f.flush();os.fsync(f.fileno())
                attempted.append(target)
                fetch(out/str(g),s,url(g,s))
                r,b,err=verify(out/str(g),s,url(g,s));REQ(not err,'source receipt: '+','.join(err))
                REQ(a.MARK not in b,'synthetic source response')
            except Exception as e:failure={'id':g,'side':s,'reason':str(e)};break
        if failure:break
    emit(out/'request-summary.json',{'scope':'TEST_ONLY','production_approved':False,'attempted':attempted,'requests':len(attempted),'stopped':failure,'accepted_new_snapshots':0,'odds_papi_credits':0,'real_locks':0})
    REQ(not failure and len(attempted)==4,'diagnostic source HOLD')
def complete(out):
    q=load(out/'request-summary.json')
    expect=[{'id':g,'side':s,'url':url(g,s)} for g in GAMES for s in ('home','away')]
    REQ(q['requests']==4 and q['attempted']==expect and q['stopped'] is None and q['production_approved'] is False and q['accepted_new_snapshots']==q['real_locks']==q['odds_papi_credits']==0,'complete four-source gate')
    REQ([json.loads(l) for l in (out/'request-journal.jsonl').read_text().splitlines()]==expect,'request journal')
def heading_observation(b,p,valid,side,targets):
    """Report source headings and clocks only. Never resolves a mismatch or emits shifts."""
    g=p['id'];bounds,_=a.bound_period(p);team=p[side+'Team'];other=p['awayTeam' if side=='home' else 'homeTeam']
    t=Table();t.feed(b.decode('utf-8',errors='strict'));w=norm(' '.join(t.all))
    import datetime as dt
    d=dt.date.fromisoformat(p['gameDate'])
    REQ('TOISHIFTREPORT' in w and 'GAME'+str(g)[-4:] in w and 'FINAL' in w and norm(d.strftime('%B')+' '+str(d.day)+', '+str(d.year)) in w and norm(a.full(team)) in w and norm(a.full(other)) in w,'HTML game/date/teams')
    REQ([norm(r[0]) for r in t.rows if len(r)==1 and norm(r[0]) in {norm(a.full(team)),norm(a.full(other))}]==[norm(a.full(team))],'HTML side')
    roster={r['sweaterNumber']:[x for x in p['rosterSpots'] if x['teamId']==team['id'] and x['sweaterNumber']==r['sweaterNumber']] for r in p['rosterSpots'] if r['teamId']==team['id']}
    observations=[];summary_labels=C.Counter();shift_labels=C.Counter();cur=None;rows_by_jersey=C.defaultdict(list);head_count=C.Counter();unexpected=[]
    for cells in t.rows:
        line=' '.join(cells).strip();m=PLAYER.fullmatch(line)
        if m:
            n,last,first=m.groups();j=int(n);cur=j;head_count[j]+=1
            r=roster.get(j,[]);strict=len(r)==1 and norm(last)==norm(r[0]['lastName']['default']) and norm(first)==norm(r[0]['firstName']['default'])
            observations.append({'jersey':j,'heading':line,'strict_heading_match':strict,'roster_candidates':len(r),'roster_candidate_id':r[0]['playerId'] if len(r)==1 else None,'roster_name':a.fc.nm(r[0]) if len(r)==1 else None})
            continue
        m=SHIFT.fullmatch(line)
        if m:
            n,per,start,left1,end,left2,dur=m.groups();shift_labels[per]+=1
            try:
                per=4 if per=='OT' else int(per);aa,bb,l1,l2,dd=map(a.sec,(start,end,left1,left2,dur))
                limit=1200 if per<=3 else 300
                REQ(cur is not None and per in bounds and 0<=aa<bb<=bounds[per] and bb-aa==dd and l1==limit-aa and l2==limit-bb,'clock/period')
                rows_by_jersey[cur].append((int(n),per,aa,bb,dd))
            except Exception as e:unexpected.append({'row':line[:120],'reason':str(e)})
        elif len(cells)==7 and cells[1].isdigit():summary_labels[cells[0]]+=1
        elif re.match(r'^\d+\s+(?:SO|5|OT)\s+\d+:',line):unexpected.append({'row':line[:120],'reason':'unrecognized shift row'})
    targets_out=[]
    for x in targets:
        if x['teamId']!=team['id']:continue
        j=x['jersey'];rr=roster.get(j,[])
        headers=[o for o in observations if o['jersey']==j];REQ(len(rr)==1 and rr[0]['playerId']==x['playerId'],'archived target identity')
        want=[(r['shiftNumber'],r['period'],a.sec(r['startTime']),a.sec(r['endTime']),a.sec(r['duration'])) for r in valid if r['playerId']==x['playerId']]
        # This is a clock observation at a jersey heading, not a name alias acceptance.
        targets_out.append({'playerId':x['playerId'],'teamId':x['teamId'],'jersey':j,'heading_observations':headers,'observed_rows':len(rows_by_jersey[j]),'expected_rows':len(want),'target_jersey_clock_order_exact':head_count[j]==1 and rows_by_jersey[j]==want,'scope':'HEADING_CLOCK_OBSERVATION_ONLY'})
    return {'shift_labels':dict(shift_labels),'summary_labels':dict(summary_labels),'headings':len(observations),'unmapped_headings':[o for o in observations if not o['strict_heading_match']],'duplicate_jerseys':[j for j,n in head_count.items() if n!=1],'unexpected_shift_rows':unexpected,'target_observations':targets_out,'html_sha256':SHA(b)}
def analyse(out):
    complete(out)
    result={'scope':'TEST_ONLY_ACTUAL_HTML_DIAGNOSTIC','production_approved':False,'accepted_new_snapshots':0,'real_locks':0,'odds_papi_credits':0,'original_gate_unchanged':True,'new_xg_replays':0,'games':[]}
    with patch.object(socket,'socket',side_effect=AssertionError('network prohibited')):
        for g in GAMES:
            row,p,valid=out_sources(out,g);game={'gameId':g,'match':row['match'],'status':'HOLD','raw_gate':'UNCHANGED_HOLD','sides':{},'expected_shift_rows':len(valid)}
            for side in ('home','away'):
                sr={'status':'HOLD'};game['sides'][side]=sr
                try:
                    _,body,err=verify(out/str(g),side,url(g,side));REQ(not err,'receipt verified')
                    REQ(a.MARK not in body,'synthetic source prohibited')
                    sr['format']=heading_observation(body,p,valid,side,row['targets'])
                    derived,stats=_parse_real_body(body,p,side)
                    baseline=[r for r in valid if r['teamId']==p[side+'Team']['id']]
                    REQ(list(map(a.key,derived))==list(map(a.key,baseline)),'whole-side shift identity/order mismatch')
                    sr.update(status='STRUCTURAL_SIDE_EXACT_DIAGNOSTIC_ONLY',rows=len(derived),stats=stats)
                except Exception as e:sr['reason']=str(e)
            if all(x['status']=='STRUCTURAL_SIDE_EXACT_DIAGNOSTIC_ONLY' for x in game['sides'].values()):
                REQ(sum(x['rows'] for x in game['sides'].values())==len(valid),'whole game row count')
                game['status']='STRUCTURAL_GAME_EXACT_DIAGNOSTIC_ONLY'
            result['games'].append(game)
    return result
if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='preflight':preflight(*map(P,sys.argv[2:]))
    elif cmd=='collect':collect(P(sys.argv[2]))
    elif cmd=='analyse':emit(P(sys.argv[2])/'actual-structure.json',analyse(P(sys.argv[2])))
    elif cmd=='verify-local':print(json.dumps(analyse(P(sys.argv[2])),ensure_ascii=False,indent=2,sort_keys=True))
    else:raise SystemExit('invalid command')
