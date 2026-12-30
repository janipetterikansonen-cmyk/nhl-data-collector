"""Frozen OT/SO archived HTML replay, zero NHL calls, no acceptance or gate override."""
import collections as C,json,sys,pathlib as pl,socket,zipfile
from unittest.mock import patch
import ot_so_pilot as pilot
import ot_so_adapter as a
from ot_so_real_structure import _parse_real_body
from ot_so_exact_heading import _parse_single_heading
from shift_diagnostic import verify
import fehervary_comparison as fc
from encoding_gate import one
P=pl.Path;REQ=a.REQ;SHA=a.SHA
GAMES=(2026020094,2026020112)
TARGETS={2026020094:{8477919},2026020112:{8482447,8483476}}
PLAN='62b263a0103cdb8bf03bb7c48ee81a20e31f1f2d6abf037ab83bb9345caff11b'
ARCHIVE='97dc36cd1b7b9f5679cb2b8234f7cbee2259eb60f3b439a5cb5ed15dad1d5589'
STRUCTURE='64121d17047e98bd8df1f70ddaa000ac24684ee1958869052186e4eee990ee58'
FILES=set(pilot.FILES)|{'snapshot-verification.json','receipt.json','home.raw','away.raw','home.receipt.json','away.receipt.json','home.headers','away.headers'}
load=pilot.load;emit=pilot.emit
def plan(p):
    REQ(SHA(p.read_bytes())==PLAN,'offline proposal pin')
    x=load(p)
    REQ(x['scope']=='PROPOSED_TEST_ONLY_NOT_AUTHORIZED' and x['approval_required'] is True and x['production_approved'] is False and x['original_gate_unchanged'] is True and all(x[k]==0 for k in ('nhl_calls','odds_papi_credits','real_locks','accepted_new_snapshots')),'scope')
    REQ(x['prior_artifact_id']==18270847514 and x['prior_run_id']==52822106452 and x['prior_artifact_sha256']==ARCHIVE and x['prior_structure_sha256']==STRUCTURE and x['matrix_sha256']==a.MATRIX_SHA,'prior pins')
    r={g['gameId']:g for g in x['games']};REQ(set(r)==set(GAMES) and len(x['games'])==2 and all(set(t['input_pins'])==FILES for t in r.values()),'fixed game/file set')
    REQ(r[2026020112]['aliases']==[] and r[2026020112]['expected_rows']==762 and r[2026020112]['expected_regulation_xg']==81 and r[2026020094]['expected_rows']==798 and r[2026020094]['expected_regulation_xg']==72,'fixed counts')
    h=r[2026020094]['proposed_exact_heading_diagnostic_only']
    REQ(h=={'side':'away','teamId':55,'jersey':89,'playerId':8477919,'html_heading':'89 GAUDREAU, FREDDY','html_sha256':r[2026020094]['input_pins']['away.raw'],'source_name':'Freddy Gaudreau','roster_name':'Frederick Gaudreau','target_shift_rows':19,'target_regulation_shifts':19,'target_overtime_shifts':0,'target_change_refs':{'on':19,'off':19},'roster_default_only':True,'no_alias_inheritance':True},'exact one heading')
    return r
def prepare(archive,proposal,out):
    REQ(not out.exists(),'refusing overwrite');pp=plan(proposal)
    with a.ha.archive(archive,ARCHIVE) as z:
        ar=json.loads(z.read('attempt-receipt.json'));REQ(ar['run_id']=='52822106452' and ar['run_attempt']=='1' and ar['head_sha']=='57d40433dc5d89452b00efdd1ef44eb9e31c7976' and ar['authorized_ot_so_pilot']==list(GAMES) and ar['production_approved'] is False,'prior attempt')
        REQ(SHA(z.read('actual-structure.json'))==STRUCTURE,'prior structural report')
        for g in GAMES:
            for n,h in pp[g]['input_pins'].items():REQ(SHA(z.read(f'{g}/{n}'))==h,'source pin '+n)
        out.mkdir()
        for n in ('name-map.json','matrix-v3.json','proposed-pilot.json','preflight.json','request-summary.json','request-journal.jsonl','actual-structure.json'):
            (out/n).write_bytes(z.read(n))
        (out/'prior-attempt-receipt.json').write_bytes(z.read('attempt-receipt.json'))
        (out/'proposed-offline-replay.json').write_bytes(proposal.read_bytes())
        for g in GAMES:
            d=out/str(g);d.mkdir()
            for n in sorted(FILES|{'target.json'}):(d/n).write_bytes(z.read(f'{g}/{n}'))
            (d/'pbp.json').write_bytes((d/'fast-pbp-source.json').read_bytes())
        REQ(pilot.analyse(out)==load(out/'actual-structure.json'),'independent prior report reproduction')
        emit(out/'archive-proof.json',{'scope':'TEST_ONLY','production_approved':False,'original_gate_unchanged':True,'prior_archive_sha256':ARCHIVE,'prior_manifest_files':len(z.namelist())-1,'prior_run':ar,'proposal_sha256':PLAN,'nhl_calls':0,'odds_papi_credits':0,'real_locks':0})
def exact_inputs(root,g):
    REQ(g in GAMES,'fixed game');d=root/str(g);r=plan(root/'proposed-offline-replay.json')[g]
    for n,h in r['input_pins'].items():REQ(SHA((d/n).read_bytes())==h,'source pin '+n)
    REQ((d/'pbp.json').read_bytes()==(d/'fast-pbp-source.json').read_bytes(),'PBP copy exact')
    row,p,valid=pilot.out_sources(root,g)
    s=load(d/'fast-shift-source.json');raw=load(d/'fast-raw.json');sm=fc.source_map(s,fc.roster(p),g)
    entries=[e for e in load(root/'matrix-v3.json')['entries'] if e['gameId']==g]
    REQ({e['playerId'] for e in entries}==TARGETS[g] and all(e['html_xg_proof'] is None for e in entries),'fixed HOLD map')
    roster=fc.roster(p);REQ({i for i,n in sm.items() if n!=roster[i][2] and not fc.reversible(n,roster[i][2])}==TARGETS[g],'all nonreversible target IDs')
    if g==2026020094:REQ(sm[8477919]=='Freddy Gaudreau' and roster[8477919]==(55,89,'Frederick Gaudreau'),'exact source and roster names')
    return d,r,p,s,valid,entries
def derive(root,g,write):
    d,r,p,s,valid,entries=exact_inputs(root,g);sides={};allrows=[]
    for side in ('home','away'):
        _,body,err=verify(d,side,pilot.url(g,side));REQ(not err,'prior receipt')
        if g==2026020094 and side=='away':
            try:_parse_real_body(body,p,side)
            except ValueError as ex:REQ(str(ex)=='unmapped/ambiguous player; no aliases','unexpected strict HOLD')
            else:raise ValueError('original strict parser must not pass')
            observation=pilot.heading_observation(body,p,valid,side,pilot.plan(root/'proposed-pilot.json')[g]['targets'])
            REQ(len(observation['unmapped_headings'])==1 and observation['unmapped_headings'][0]['heading']=='89 GAUDREAU, FREDDY' and observation['target_observations'][0]['target_jersey_clock_order_exact'] is True and observation['target_observations'][0]['observed_rows']==19,'prior exact heading/clocks')
            rows,stats=_parse_single_heading(body,p,side)
            stats['original_strict_parser']='HOLD'
        else:
            rows,stats=_parse_real_body(body,p,side);stats['original_strict_parser']='STRUCTURAL_EXACT'
        baseline=[x for x in valid if x['teamId']==p[side+'Team']['id']]
        REQ(list(map(a.key,rows))==list(map(a.key,baseline)),'whole-side key/order mismatch')
        sides[side]=stats;allrows+=rows
    allrows.sort(key=lambda t:(t['playerId'],t['shiftNumber']))
    REQ(list(map(a.key,allrows))==list(map(a.key,valid)) and len(allrows)==r['expected_rows'] and not any(x['period']==5 for x in allrows),'whole-game shift keys')
    roster={x['playerId']:x for x in p['rosterSpots']};teams={p[z+'Team']['id']:p[z+'Team'] for z in ('home','away')}
    built=[]
    for x in allrows:
        y=roster[x['playerId']];t=teams[x['teamId']]
        REQ(y['teamId']==x['teamId'],'team roster')
        built.append(dict(x,id=None,detailCode=0,eventDescription=None,eventDetails=None,eventNumber=None,firstName=y['firstName']['default'],lastName=y['lastName']['default'],hexValue=None,teamAbbrev=t['abbrev'],teamName=a.full(t),typeCode=517))
    candidate={'data':built,'total':len(built)}
    if write:emit(d/'derived-shifts.json',candidate)
    else:REQ(load(d/'derived-shifts.json')==candidate,'derived mismatch')
    return {'gameId':g,'match':p['awayTeam']['abbrev']+'@'+p['homeTeam']['abbrev'],'status':'STRUCTURAL_EXACT_DIAGNOSTIC_ONLY','sides':sides,'all_shift_rows':len(allrows),'reg_shift_rows':sum(x['period']<=3 for x in allrows),'ot_shift_rows':sum(x['period']==4 for x in allrows),'so_shift_rows':0,'nonshift_rows':len(s['data'])-len(valid),'derived_sha256':SHA((d/'derived-shifts.json').read_bytes())}
def analyse(root,write):
    with patch.object(socket,'socket',side_effect=AssertionError('network prohibited')):
        out={'scope':'TEST_ONLY','production_approved':False,'original_gate_unchanged':True,'nhl_calls':0,'odds_papi_credits':0,'accepted_new_snapshots':0,'games':[derive(root,g,write) for g in GAMES]}
    if write:emit(root/'offline-structure.json',out)
    return out
def compare_raw(left,right,p,s,derived,entries):
    g=p['id'];r=fc.roster(p);sm0=fc.source_map(s,r,g);sm1=fc.source_map(derived,r,g);want={e['playerId']:e for e in entries}
    REQ(set(want)==TARGETS[g] and len(left)==len(right),'target scope/raw length')
    counts=C.Counter();rev=C.Counter();refs={i:{'on':C.Counter(),'off':C.Counter()} for i in want};rows=0
    for x,y in zip(left,right):
        if x==y:continue
        rows+=1;REQ(set(x)==set(y) and x['event_type']==y['event_type']=='CHANGE' and {k for k in x if x[k]!=y[k]}<=fc.DISPLAY,'non-display or non-CHANGE difference')
        REQ(x['description']==fc.description(x) and y['description']==fc.description(y),'description mismatch')
        for side in ('on','off'):
            aa,bb=fc.tokens(x,side),fc.tokens(y,side);REQ([i for i,n in aa]==[i for i,n in bb],'raw ID/order')
            for (i,n),(ii,m) in zip(aa,bb):
                if n==m:continue
                REQ(i in sm0 and n==sm0[i] and m==r[i][2] and sm1[i]==m,'unbound raw display')
                if i in want:
                    e=want[i];REQ((n,m)==(e['source_name'],e['roster_name']),'exact pair')
                    counts[i]+=1;refs[i][side][(y['period'],y['period_seconds'])]+=1
                else:REQ(fc.reversible(n,m),'unapproved other nonreversible change');rev[i]+=1
    for i,e in want.items():
        aa=[x for x in s['data'] if x['typeCode']==517 and x['playerId']==i]
        bb=[x for x in derived['data'] if x['typeCode']==517 and x['playerId']==i]
        REQ(list(map(a.key,aa))==list(map(a.key,bb)) and sm1[i]==e['roster_name'],'target shifts')
        REQ(counts[i]==sum(e['change_refs'].values()),'all target raw refs')
        for side in refs[i]:REQ(refs[i][side]==fc.event_keys(aa,side),'target clock refs')
    return {'status':'NAME_PRESENTATION_EXPLAINED_DIAGNOSTIC_ONLY','original_raw_gate':'HOLD','raw_exact':left==right,'changed_rows':rows,'target_tokens':dict(counts),'reversible_tokens':dict(rev),'target_shifts':sum(e['shifts'] for e in entries)}
def compare(root):
    out={'scope':'TEST_ONLY','production_approved':False,'original_gate_unchanged':True,'nhl_calls':0,'odds_papi_credits':0,'accepted_new_snapshots':0,'games':[]}
    with patch.object(socket,'socket',side_effect=AssertionError('network prohibited')):
        REQ(analyse(root,False)==load(root/'offline-structure.json'),'structure repeat')
        for g in GAMES:
            d,r,p,s,valid,entries=exact_inputs(root,g);strict=one(root,g)
            REQ(strict['original_raw_gate']=='HOLD' and strict['status']=='HOLD','original strict raw HOLD')
            for k in ('baseline_raw_exact','baseline_lineage_exact','baseline_events_exact','html_lineage_exact','html_features_exact','html_events_exact'):REQ(strict[k],k)
            REQ(strict['max_abs_xg_error']==0.0 and strict['events']==r['expected_regulation_xg'],'xG exact')
            x=root/'replay'/f'{g}-archived-json';y=root/'replay'/f'{g}-html-derived'
            ev=load(x/'fast-events.json');REQ(all(e['period'] in (1,2,3) for e in ev),'regulation xG only')
            diag=compare_raw(load(x/'fast-raw.json'),load(y/'fast-raw.json'),p,s,load(d/'derived-shifts.json'),entries)
            c=C.Counter(v.get('playerId') for v in strict['violations'])
            REQ(all(v.get('reason')=='not reversible UTF-8 misdecoding' for v in strict['violations']) and c==C.Counter(diag['target_tokens']),'strict violations exact')
            out['games'].append({'gameId':g,'status':diag['status'],'strict':strict,'diagnostic':diag,'original_raw_gate':'HOLD'})
    return out
if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='prepare':prepare(*map(P,sys.argv[2:]))
    elif cmd in ('analyse','verify-local'):print(json.dumps(analyse(P(sys.argv[2]),cmd=='analyse'),ensure_ascii=False,indent=2,sort_keys=True))
    elif cmd=='compare':print(json.dumps(compare(P(sys.argv[2])),ensure_ascii=False,indent=2,sort_keys=True))
    else:raise SystemExit('invalid command')
