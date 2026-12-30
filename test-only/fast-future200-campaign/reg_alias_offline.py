"""Fixed TEST_ONLY two archived games; two exact HTML heading variants, zero NHL calls."""
import collections as C,json,pathlib,sys
import html_shift_adapter as ha
import name_map_audit as nm
import fehervary_comparison as fc
import reg_remaining_compare as bc
from reg_remaining_controls import SAMPLE as PRIOR_SAMPLE,TARGETS as PRIOR_TARGETS,EVENTS as PRIOR_EVENTS,MAP_SHA,url
from shift_diagnostic import verify,Table,PLAYER,norm
from encoding_gate import one
P=pathlib.Path;req=fc.req
ARCHIVE_SHA='88df72a4dcf4b8d022e3befc4a091a83a4e84f0672aa915424e6d93a1b7ba947'
PLAN_SHA='9ac8a61cabb7bd117348f540d76ad1a13a5fc364a19467ced2705ca1870d5d99'
EXPECTED={2026020132:{8478840},2026020136:{8478136}}
SAMPLE={g:PRIOR_SAMPLE[g] for g in EXPECTED};TARGETS={g:PRIOR_TARGETS[g] for g in EXPECTED};EVENTS={g:PRIOR_EVENTS[g] for g in EXPECTED}
FILENAMES={'pbp.json','fast-shift-source.json','fast-raw.json','direct-lineage.json','fast-events.json','home.raw','away.raw','home.receipt.json','away.receipt.json','home.headers','away.headers'}
def load(p):return json.loads(p.read_bytes())
def plan(path):
    req(ha.sha(path.read_bytes())==PLAN_SHA,'fixed approved plan SHA')
    p=load(path)
    req(p['scope']=='PROPOSED_TEST_ONLY_NOT_AUTHORIZED' and p['prior_archive_sha256']==ARCHIVE_SHA and p['prior_run']==52696919288 and p['prior_artifact']==18218292053 and p['production_approved'] is False and p['max_nhl_requests']==0 and p['odds_papi_credits']==0 and p['accepted_new_snapshots']==0 and p['original_gate_unchanged'] is True,'plan safety')
    req(p['expected_xg_events']==sum(EVENTS.values()),'event expectations')
    rows=p['rows'];req(len(rows)==2 and {(x['gameId'],x['playerId']) for x in rows}=={(g,i) for g,ids in EXPECTED.items() for i in ids},'exact two headings')
    req(all(x['expected_xg_events']==EVENTS[x['gameId']] and set(x['input_pins'])==FILENAMES and x['input_pins'][x['side']+'.raw']==x['html_sha256'] for x in rows),'scope/source pins')
    req(all(x['roster_first']['fi']+' '+x['roster_last']['default']==x['archived_shift_names'][0] and len(x['archived_shift_names'])==1 for x in rows),'localized PBP source name evidence')
    return p
def prepare(archive,out):
    req(not out.exists(),'refusing overwrite');pp=P(__file__).with_name('reg-alias-plan.json');pl=plan(pp)
    with ha.archive(archive,ARCHIVE_SHA) as z:
        a=json.loads(z.read('attempt-receipt.json'));q=json.loads(z.read('request-summary.json'));route=json.loads(z.read('route-receipt.json'))
        req(a['run_id']=='52696919288' and a['run_attempt']=='1' and a['head_sha']=='d1c562e525f84e6a2bbe361e529bcf6d36cfd655' and a['authorized_reg_remaining']==list(PRIOR_SAMPLE) and a['production_approved'] is False,'prior run')
        req(q['requests']==6 and q['stopped'] is None and q['production_approved'] is False and q['attempted']==[{'id':g,'side':side,'url':url(g,side)} for g in PRIOR_SAMPLE for side in ('home','away')],'prior source requests')
        req(route['original_gate']=='PASS' and route['route']=='ORIGINAL_SOURCE19_TEST_ONLY' and route['production_approved'] is False,'prior source gate')
        old=json.loads(z.read('expanded-adapter-report.json'))['games']
        req(len(old)==3 and {x['id'] for x in old}==set(PRIOR_SAMPLE) and all(x['status']=='HOLD' and x['reason']=='unmapped/ambiguous player' for x in old if x['id'] in EXPECTED) and next(x for x in old if x['id']==2026020123)['status']=='STRUCTURAL_CONTROL_EXACT','prior strict HOLD')
        heading=json.loads(z.read('heading-diagnostic.json'))['games']
        for x in pl['rows']:
            h=next(y for y in heading if y['id']==x['gameId']);t=h['target'];req(h['status']=='TARGET_CLOCK_EXACT_DIAGNOSTIC_ONLY' and len(h['unmapped_headings'])==1 and not t['strict_heading_match'] and all(t[k]==x[j] for k,j in [('playerId','playerId'),('teamId','teamId'),('jersey','jersey'),('heading','html_heading'),('html_sha256','html_sha256'),('shift_rows','shift_rows'),('side','side'),('firstName','roster_first'),('lastName','roster_last')]),'prior exact heading/clock evidence')
        req(ha.sha(z.read('name-map.json'))==MAP_SHA,'map pin')
        for x in pl['rows']:
            for n,h in x['input_pins'].items():req(ha.sha(z.read(f"{x['gameId']}/{n}"))==h,'source pin '+n)
        out.mkdir()
        (out/'name-map.json').write_bytes(z.read('name-map.json'))
        (out/'reg-alias-plan.json').write_bytes(pp.read_bytes())
        for g in SAMPLE:
            d=out/str(g);d.mkdir()
            for n in z.namelist():
                if n.startswith(f'{g}/') and len(P(n).parts)==2 and not n.endswith('/'):(d/P(n).name).write_bytes(z.read(n))
            req(not (d/'derived-shifts.json').exists(),'no prior derived shifts')
        ha.emit(out/'archive-proof.json',{'scope':'TEST_ONLY','production_approved':False,'original_gate_unchanged':True,'prior_archive_sha256':ARCHIVE_SHA,'prior_manifest_files':len(z.namelist())-1,'prior_run':a,'prior_request_summary':q,'plan_sha256':PLAN_SHA,'nhl_calls':0,'odds_papi_credits':0,'real_locks':0})
def exact_inputs(root,g):
    req(g in EXPECTED,'fixed game');pl=plan(root/'reg-alias-plan.json')
    targets=[x for x in pl['rows'] if x['gameId']==g];d=root/str(g)
    for x in targets:
        for n,h in x['input_pins'].items():req(ha.sha((d/n).read_bytes())==h,'source pin '+n)
    p=load(d/'pbp.json');s=load(d/'fast-shift-source.json');raw=load(d/'fast-raw.json')
    req(p['id']==g and p['gameState']=='OFF' and p['gameType']==2 and p['gameOutcome']['lastPeriodType']=='REG' and p['awayTeam']['abbrev']+'@'+p['homeTeam']['abbrev']==SAMPLE[g][0],'fixed game/teams/type')
    v=load(d/'snapshot-verification.json');req(v['id']==g and v['status']=='RESEARCH_SOURCE_SNAPSHOT_VERIFIED' and v['production_approved'] is False,'prior acceptance')
    mp=nm.load_frozen(root/'name-map.json',MAP_SHA);entries=[e for e in mp['entries'] if e['gameId']==g]
    req({e['playerId'] for e in entries}==TARGETS[g] and len(entries)==len(TARGETS[g]),'map scope')
    r=fc.roster(p);sm=fc.source_map(s,r,g)
    req({i for i,n in sm.items() if n!=r[i][2] and not fc.reversible(n,r[i][2])}==TARGETS[g],'all nonreversible target IDs')
    pin=targets[0]['input_pins']
    for e in entries:
        i=e['playerId'];ck=nm.target_entry(p,s,raw,i)
        ck.update(pbp_sha256=pin['pbp.json'],shift_sha256=pin['fast-shift-source.json'],raw_sha256=pin['fast-raw.json'],lineage_sha256=pin['direct-lineage.json'])
        req(nm.lookup(mp,{k:ck[k] for k in nm.KEYS})['status']=='HOLD_ARCHIVED_SOURCE_ONLY','candidate only')
        req(all(ck[k]==e[k] for k in ('shifts','change_refs','shift_key_sha256','regulation_shifts','overtime_shifts')),'map shifts')
    for x in targets:
        i=x['playerId'];req(sm[i] in x['archived_shift_names'] and len(x['archived_shift_names'])==1,'exact shift name')
        rows=[z for z in s['data'] if z['typeCode']==517 and z['playerId']==i]
        req(len(rows)==x['shift_rows'] and all(z['teamId']==x['teamId'] and z['period'] in (1,2,3) for z in rows),'target shift count/team')
        req(x['roster_first']['fi']+' '+x['roster_last']['default']==sm[i],'localized name evidence')
    return d,p,s,entries,targets
def exact_headings(body,p,side,g,targets):
    req(g in EXPECTED and p['id']==g and side in ('home','away'),'fixed game/side')
    here=[x for x in targets if x['side']==side]
    req(targets and ha.sha(body)==targets[0]['input_pins'][side+'.raw'],'pinned HTML only')
    t=Table();t.feed(body.decode('utf-8',errors='strict'))
    seen=[]
    for cells in t.rows:
        m=PLAYER.fullmatch(' '.join(cells).strip())
        if m:seen.append(m.groups())
    proof={};allowed=set()
    for x in here:
        i=x['playerId'];j=x['jersey'];team=x['teamId']
        req(team==p[side+'Team']['id'],'target team/side')
        rr=[r for r in p['rosterSpots'] if r['teamId']==team and r['sweaterNumber']==j]
        req(len(rr)==1 and rr[0]['playerId']==i,'jersey ID unique')
        r=rr[0];req(r['firstName']==x['roster_first'] and r['lastName']==x['roster_last'],'pinned roster names')
        hh=[t for t in seen if int(t[0])==j];req(len(hh)==1,'unique heading')
        number,last,first=hh[0];req(f'{number} {last}, {first}'==x['html_heading'] and ha.sha(body)==x['html_sha256'],'exact heading')
        req(norm(last)==norm(r['lastName']['default']) and norm(first)!=norm(r['firstName']['default']) and norm(first)==norm(r['firstName']['fi']),'specific first-name mismatch')
        allowed.add((g,side,j,i,norm(last),norm(first),norm(r['firstName']['default'])))
        proof[i]={'playerId':i,'teamId':team,'jersey':j,'heading':x['html_heading'],'roster_first':r['firstName'],'roster_last':r['lastName'],'archived_shift_names':x['archived_shift_names'],'html_sha256':x['html_sha256'],'side':side}
    return proof,allowed
def analyse_game(root,g,write):
    d,p,s,entries,targets=exact_inputs(root,g);derived=[];sides={};headings={}
    for side in ('home','away'):
        rc,body,err=verify(d,side,url(g,side));req(not err,'prior receipt')
        proof,allowed=exact_headings(body,p,side,g,targets);headings.update(proof)
        if allowed:
            try:ha.parse(body,p,side,g,aliases=False)
            except ValueError as e:req(str(e)=='unmapped/ambiguous player','unexpected strict HOLD')
            else:raise ValueError('original strict parser must not pass')
            old=ha.ALIASES
            try:
                ha.ALIASES=allowed
                rows,stats=ha.parse(body,p,side,g,aliases=True)
            finally:ha.ALIASES=old
            req(sorted(stats['alias_player_ids'])==sorted(proof),'exact heading aliases only')
        else:
            rows,stats=ha.parse(body,p,side,g,aliases=False)
            req(not stats['alias_player_ids'],'no aliases on unaffected side')
        derived+=rows;sides[side]=stats
    req(set(headings)==EXPECTED[g],'all headings')
    derived.sort(key=lambda r:(r['playerId'],r['shiftNumber']))
    valid=[r for r in s['data'] if r['typeCode']==517 and r['detailCode']==0 and r['period'] in (1,2,3) and r['duration'] is not None]
    req(C.Counter(map(ha.key,derived))==C.Counter(map(ha.key,valid)),'all shift keys exact')
    req([(ha.key(r),r['shiftNumber']) for r in derived]==[(ha.key(r),r['shiftNumber']) for r in valid],'all shift order/numbers exact')
    candidate={'data':derived,'total':len(derived)}
    if write:ha.emit(d/'derived-shifts.json',candidate)
    else:req(load(d/'derived-shifts.json')==candidate,'derived structure exact')
    return {'gameId':g,'match':SAMPLE[g][0],'status':'STRUCTURAL_CONTROL_EXACT_DIAGNOSTIC_ONLY','original_strict_parser':'HOLD','headings':headings,'sides':sides,'all_shift_rows':len(derived),'baseline_shift_rows':len(valid),'api_nonshift_rows':len(s['data'])-len(valid),'derived_sha256':ha.sha((d/'derived-shifts.json').read_bytes())}
def analyse(root,write=True):
    rec={'scope':'TEST_ONLY','production_approved':False,'accepted_new_snapshots':0,'nhl_calls':0,'odds_papi_credits':0,'games':[]}
    for g in SAMPLE:
        rec['games'].append(analyse_game(root,g,write))
    if write:ha.emit(root/'alias-structure.json',rec)
    return rec
def compare(root):
    rec={'scope':'TEST_ONLY','production_approved':False,'accepted_new_snapshots':0,'nhl_calls':0,'odds_papi_credits':0,'games':[]}
    for g in SAMPLE:
        d,p,s,entries,targets=exact_inputs(root,g);structure=analyse_game(root,g,False);strict=one(root,g)
        req(strict['original_raw_gate']=='HOLD' and strict['status']=='HOLD','strict raw HOLD remains')
        for k in ('baseline_raw_exact','baseline_lineage_exact','baseline_events_exact','html_lineage_exact','html_features_exact','html_events_exact'):req(strict[k],k)
        req(strict['max_abs_xg_error']==0.0 and strict['events']==EVENTS[g],'xG exact')
        a=root/'replay'/f'{g}-archived-json';b=root/'replay'/f'{g}-html-derived'
        left=load(a/'fast-raw.json');right=load(b/'fast-raw.json');derived=load(d/'derived-shifts.json')
        diag=bc.compare_raw(left,right,p,s,derived,entries)
        cnt=C.Counter(x.get('playerId') for x in strict['violations'])
        req(all(x.get('reason')=='not reversible UTF-8 misdecoding' for x in strict['violations']) and cnt==C.Counter(diag['target_tokens']),'strict violations only exact targets')
        rec['games'].append({'gameId':g,'status':diag['status'],'strict':strict,'diagnostic':diag,'structure':structure,'original_raw_gate':'HOLD'})
    return rec
if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='prepare':prepare(P(sys.argv[2]),P(sys.argv[3]))
    elif cmd in ('analyse','verify-local'):print(json.dumps(analyse(P(sys.argv[2]),cmd=='analyse'),ensure_ascii=False,indent=2,sort_keys=True))
    elif cmd=='compare':print(json.dumps(compare(P(sys.argv[2])),ensure_ascii=False,indent=2,sort_keys=True))
    else:raise SystemExit('invalid command')
