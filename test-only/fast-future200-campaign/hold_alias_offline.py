"""One fixed archived control: two exact HTML heading variants.
No NHL requests, no general alias rule, no production approval or mutation.
"""
import collections as C, json, pathlib, sys
import html_shift_adapter as ha
import name_map_audit as nm
import fehervary_comparison as fc
import name_batch1_compare as bc
from name_batch1_controls import url,MAP_SHA
from shift_diagnostic import verify,Table,PLAYER,norm
from encoding_gate import one
P=pathlib.Path
req=fc.req
G=2026020118; TEAM=20
ARCHIVE_SHA='855d49fa238cf02bb1e0943fce05315207b7fb42a51ef92f8d7fcc949e9e922a'
PINS={'home.raw':'d9f7bba828c12e13f30f126ad6a5ef8969952d83608a6d072ee883044d860c42','away.raw':'ad8331e608c55f680415f2bc65658f924bccffe054e0b7582796af4076132b86','pbp.json':'a4a7ced70fa495736fc9f2e8c7621dc60382419994ea9568be2e58ff814b2104','fast-shift-source.json':'830f1037b317e6431899481a2d65d05c9fd9903d767c5fac88a8ddd047e70299','fast-raw.json':'3a471322b1a2b936898fbccc33b510700d664e7d5c8030827170032ecc69a76c','direct-lineage.json':'c4c06bbb4a9e89a293bf7ea3a68e764d247dc19b633fcb0b477d4a94915b80ea','fast-events.json':'3699999fedfd5401136dc3807e26323bb859af9e008eb12628d676fb95d00c70'}
# jersey, exact HTML last/first, exact PBP default last/first, shift first, roster Finnish localized first
TARGETS={8478136:(55,'MIDDLETON','JACOB','Middleton','Jake','Jacob','Jacob'),8484958:(72,'TSYPLAKOV','MAKSIM','Tsyplakov','Maxim','Maksim','Maksim')}
def load(p):return json.loads(p.read_bytes())
def prepare(archive,out):
    req(not out.exists(),'refusing overwrite')
    with ha.archive(archive,ARCHIVE_SHA) as z:
        a=json.loads(z.read('attempt-receipt.json'));q=json.loads(z.read('request-summary.json'));route=json.loads(z.read('route-receipt.json'))
        req(a['run_id']=='52583148184' and a['run_attempt']=='1' and a['head_sha']=='72b30e64f2fe1fb19ef604fc6e6563358817cf6c' and a['production_approved'] is False,'prior run')
        req(q['requests']==6 and q['stopped'] is None and q['production_approved'] is False,'prior source requests')
        req(route['original_gate']=='PASS' and route['route']=='ORIGINAL_SOURCE19_TEST_ONLY' and route['production_approved'] is False,'prior source gate')
        old=next(x for x in json.loads(z.read('expanded-adapter-report.json'))['games'] if x['id']==G)
        req(old['status']=='HOLD' and old['reason']=='unmapped/ambiguous player','prior structural HOLD')
        req(ha.sha(z.read('name-map.json'))==MAP_SHA,'map pin')
        for n,h in PINS.items():req(ha.sha(z.read(f'{G}/{n}'))==h,'source pin '+n)
        out.mkdir();d=out/str(G);d.mkdir()
        (out/'name-map.json').write_bytes(z.read('name-map.json'))
        for n in z.namelist():
            if n.startswith(f'{G}/') and len(P(n).parts)==2 and not n.endswith('/'):
                (d/P(n).name).write_bytes(z.read(n))
        req(not (d/'derived-shifts.json').exists(),'no prior derived shifts')
        ha.emit(out/'archive-proof.json',{'scope':'TEST_ONLY','production_approved':False,'original_gate_unchanged':True,'prior_archive_sha256':ARCHIVE_SHA,'prior_manifest_files':len(z.namelist())-1,'prior_run':a,'prior_request_summary':q,'source_pins':PINS,'nhl_calls':0,'odds_papi_credits':0,'real_locks':0})
def exact_inputs(root):
    d=root/str(G)
    for n,h in PINS.items():req(ha.sha((d/n).read_bytes())==h,'source pin '+n)
    p=load(d/'pbp.json');s=load(d/'fast-shift-source.json');raw=load(d/'fast-raw.json')
    req(p['id']==G and p['gameState']=='OFF' and p['gameOutcome']['lastPeriodType']=='REG' and p['awayTeam']['id']==TEAM,'fixed game/team/type')
    req(p['homeTeam']['id']==54 and p['awayTeam']['abbrev']=='CGY' and p['homeTeam']['abbrev']=='VGK','fixed teams')
    v=load(d/'snapshot-verification.json');req(v['id']==G and v['status']=='RESEARCH_SOURCE_SNAPSHOT_VERIFIED' and v['production_approved'] is False,'prior acceptance')
    mp=nm.load_frozen(root/'name-map.json',MAP_SHA);entries=[e for e in mp['entries'] if e['gameId']==G]
    req(len(entries)==2 and {e['playerId'] for e in entries}==set(TARGETS),'map scope')
    r=fc.roster(p);sm=fc.source_map(s,r,G)
    req({i for i,n in sm.items() if n!=r[i][2] and not fc.reversible(n,r[i][2])}==set(TARGETS),'exact all nonreversible target IDs')
    for e in entries:
        i=e['playerId'];ck=nm.target_entry(p,s,raw,i)
        ck.update(pbp_sha256=PINS['pbp.json'],shift_sha256=PINS['fast-shift-source.json'],raw_sha256=PINS['fast-raw.json'],lineage_sha256=PINS['direct-lineage.json'])
        req(nm.lookup(mp,{k:ck[k] for k in nm.KEYS})['status']=='HOLD_ARCHIVED_SOURCE_ONLY','candidate only')
        req(all(ck[k]==e[k] for k in ('shifts','change_refs','shift_key_sha256','regulation_shifts','overtime_shifts')),'map shifts')
    return d,p,s,entries
def exact_headings(body,p,side):
    req(side=='away' and p['id']==G and p['awayTeam']['id']==TEAM,'fixed away side')
    req(ha.sha(body)==PINS['away.raw'],'pinned HTML only')
    t=Table();t.feed(body.decode('utf-8',errors='strict'))
    seen=[]
    for cells in t.rows:
        m=PLAYER.fullmatch(' '.join(cells).strip())
        if m:seen.append(m.groups())
    proof={}
    for i,(jersey,last,first,roster_last,roster_first,source_first,localized) in TARGETS.items():
        rr=[r for r in p['rosterSpots'] if r['teamId']==TEAM and r['sweaterNumber']==jersey]
        req(len(rr)==1 and rr[0]['playerId']==i,'jersey ID unique')
        r=rr[0]
        req(r['firstName']['default']==roster_first and r['lastName']['default']==roster_last and r['firstName']['fi']==localized==source_first,'exact default and localized roster evidence')
        hh=[x for x in seen if int(x[0])==jersey]
        req(hh==[(str(jersey),last,first)],'exact unique HTML heading')
        proof[i]={'playerId':i,'teamId':TEAM,'jersey':jersey,'heading':f'{jersey} {last}, {first}','default_name':roster_first+' '+roster_last,'localized_fi_name':localized+' '+roster_last,'html_sha256':PINS['away.raw']}
    return proof
def analyse(root,write=True):
    d,p,s,entries=exact_inputs(root)
    body={}
    for side in ('home','away'):
        r,b,err=verify(d,side,url(G,side));req(not err and ha.sha(b)==PINS[side+'.raw'],'archived receipt')
        body[side]=b
    proof=exact_headings(body['away'],p,'away')
    rows,home=ha.parse(body['home'],p,'home',G,aliases=False)
    try:ha.parse(body['away'],p,'away',G,aliases=False)
    except ValueError as e:req(str(e)=='unmapped/ambiguous player','unexpected strict HOLD')
    else:raise ValueError('original strict parser must not pass')
    # Only for this exact pinned input, temporarily supply the two exact test aliases.
    original=ha.ALIASES
    allowed={(G,'away',jersey,i,norm(last),norm(first),norm(roster_first)) for i,(jersey,last,first,roster_last,roster_first,source_first,localized) in TARGETS.items()}
    try:
        ha.ALIASES=allowed
        more,away=ha.parse(body['away'],p,'away',G,aliases=True)
    finally:ha.ALIASES=original
    req(sorted(away['alias_player_ids'])==sorted(TARGETS) and not home['alias_player_ids'],'exact two aliases only')
    rows+=more;rows.sort(key=lambda r:(r['playerId'],r['shiftNumber']))
    valid=[r for r in s['data'] if r['typeCode']==517 and r['detailCode']==0 and r['period'] in (1,2,3) and r['duration'] is not None]
    req(C.Counter(map(ha.key,rows))==C.Counter(map(ha.key,valid)),'all shift keys exact')
    req([(ha.key(r),r['shiftNumber']) for r in rows]==[(ha.key(r),r['shiftNumber']) for r in valid],'all shift order/numbers exact')
    candidate={'data':rows,'total':len(rows)}
    if write:ha.emit(d/'derived-shifts.json',candidate)
    else:req(load(d/'derived-shifts.json')==candidate,'derived byte-equivalent structure')
    report={'scope':'TEST_ONLY','gameId':G,'status':'STRUCTURAL_CONTROL_EXACT_DIAGNOSTIC_ONLY','original_strict_parser':'HOLD','production_approved':False,'accepted_new_snapshots':0,'nhl_calls':0,'odds_papi_credits':0,'headings':proof,'sides':{'home':home,'away':away},'all_shift_rows':len(rows),'baseline_shift_rows':len(valid),'api_nonshift_rows':len(s['data'])-len(valid),'derived_sha256':ha.sha((d/'derived-shifts.json').read_bytes())}
    if write:ha.emit(root/'alias-structure.json',report)
    return report
def compare(root):
    d,p,s,entries=exact_inputs(root);structure=analyse(root,False)
    strict=one(root,G)
    req(strict['original_raw_gate']=='HOLD' and strict['status']=='HOLD','strict raw HOLD remains')
    for k in ('baseline_raw_exact','baseline_lineage_exact','baseline_events_exact','html_lineage_exact','html_features_exact','html_events_exact'):req(strict[k],k)
    req(strict['max_abs_xg_error']==0.0 and strict['events']==90,'xG exact')
    a=root/'replay'/f'{G}-archived-json';b=root/'replay'/f'{G}-html-derived'
    diag=bc.compare_raw(load(a/'fast-raw.json'),load(b/'fast-raw.json'),p,s,load(d/'derived-shifts.json'),entries)
    cnt=C.Counter(x.get('playerId') for x in strict['violations'])
    req(all(x.get('reason')=='not reversible UTF-8 misdecoding' for x in strict['violations']) and cnt==C.Counter(diag['target_tokens']),'strict violations only exact targets')
    return {'scope':'TEST_ONLY','gameId':G,'status':diag['status'],'strict':strict,'diagnostic':diag,'structure':structure,'original_raw_gate':'HOLD','production_approved':False,'accepted_new_snapshots':0,'nhl_calls':0,'odds_papi_credits':0}
if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='prepare':prepare(P(sys.argv[2]),P(sys.argv[3]))
    elif cmd in ('analyse','verify-local'):print(json.dumps(analyse(P(sys.argv[2]),cmd=='analyse'),ensure_ascii=False,indent=2,sort_keys=True))
    elif cmd=='compare':print(json.dumps(compare(P(sys.argv[2])),ensure_ascii=False,indent=2,sort_keys=True))
    else:raise SystemExit('invalid command')
