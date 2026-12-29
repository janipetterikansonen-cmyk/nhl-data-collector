"""Fixed TEST_ONLY read-only three-control expansion; exactly 6 possible HTML GETs.
No PBP/shift API requests, no new enrollment, no retries. Original source gate only.
"""
import json,pathlib,sys,collections,os
from html_shift_adapter import archive,parse,key,emit,sha,require
from shift_diagnostic import fetch,verify
P=pathlib.Path
OLD_SHA='ee400ddce85f93ba84ff8c1d48482553546c49fb415b1f477e8f8683dc592e15'
BATCH02_SHA='34dd48069cfc5fb14e3a64645e049f233b2e1bacd3156261e4d2e92d2f361eab'
SAMPLE={
2026020120:('BOS@ANA','cd745c8f3812f2ae42e6ec424b6f6e709154f10f8743f4ab28c8ec9e362997b7'),
2026020124:('SEA@FLA','465ace08a756a50e85e7e19eac384ea819843af3a60424a3536f6503336aa680'),
2026020151:('TBL@VGK','a29a59493fae671fed0eef7cb1e91ba2add1ccf6d7b437d7c77e1ca5ed2d2000')}
TARGETS={2026020120:{8478840},2026020124:{8477919},2026020151:{8479705}}
SHIFT_PINS={2026020120:'8c735cc756f2a33f8dd36893360b03c9ae0abca9f4ca2eb89c2f8cf5b2c83804',2026020124:'32462f8bf5ec5c0848b284d6c82ab047fdf17a4c8fa7a3348e463a76ae0e97b4',2026020151:'5cec7a2eb5553e017d795de38f943cdb148522cc386d495cae01dbff20c5340d'}
EVENTS={2026020120:87,2026020124:90,2026020151:87}
MAP_SHA='30de328dd5d67aef815cbef00a9f0aede1acca1e807ebe0d0178265ebe45ca9d'
def url(g,side):return f'https://www.nhl.com/scores/htmlreports/20262027/T{"H" if side=="home" else "V"}{str(g)[4:]}.HTM'
def preflight(old,batch02,out):
    import name_map_audit as nm
    import fehervary_comparison as fc
    require(not out.exists(),'refusing overwrite')
    mp=nm.load_frozen(P(__file__).with_name('name-map.json'),MAP_SHA)
    with archive(old,OLD_SHA) as z,archive(batch02,BATCH02_SHA) as p:
        for g,(reason,pin) in SAMPLE.items():
            src=p if g==2026020151 else z
            raw=src.read(f'{g}/official-before.json');require(sha(raw)==pin,'PBP SHA')
            data=json.loads(raw)
            require(data['id']==g and data['gameState']=='OFF' and data['gameType']==2 and data['gameOutcome']['lastPeriodType']=='REG' and all(r.get('periodDescriptor',{}).get('number',0)<=3 for r in data['plays']),'control identity/regulation')
            require(reason==data['awayTeam']['abbrev']+'@'+data['homeTeam']['abbrev'],'control teams')
            v=json.loads(src.read(f'{g}/snapshot-verification.json'));require(v['id']==g and v['status']=='RESEARCH_SOURCE_SNAPSHOT_VERIFIED' and v['production_approved'] is False,'prior snapshot acceptance')
            nm.receipt_check(src,g)
            require(sha(src.read(f'{g}/fast-shift-source.json'))==SHIFT_PINS[g] and len(json.loads(src.read(f'{g}/fast-events.json')))==EVENTS[g],'fixed shift SHA / xG event count')
            require(src.read(f'{g}/official-before.json')==src.read(f'{g}/official-after.json')==src.read(f'{g}/fast-pbp-source.json'),'prior PBP stability')
            s=json.loads(src.read(f'{g}/fast-shift-source.json'));rr=json.loads(src.read(f'{g}/fast-raw.json'));r=fc.roster(data);sm=fc.source_map(s,r,g)
            require({i for i,n in sm.items() if n!=r[i][2] and not fc.reversible(n,r[i][2])}==TARGETS[g],'all nonreversible target IDs')
            for i in TARGETS[g]:
                e=nm.target_entry(data,s,rr,i)
                e.update(pbp_sha256=pin,shift_sha256=sha(src.read(f'{g}/fast-shift-source.json')),raw_sha256=sha(src.read(f'{g}/fast-raw.json')),lineage_sha256=sha(src.read(f'{g}/direct-lineage.json')))
                require(nm.lookup(mp,{k:e[k] for k in nm.KEYS})['status']=='HOLD_ARCHIVED_SOURCE_ONLY','map candidate only')
                v=next(x for x in mp['entries'] if x['gameId']==g and x['playerId']==i)
                require(all(e[k]==v[k] for k in ('shifts','change_refs','shift_key_sha256','regulation_shifts','overtime_shifts')),'map shifts/clocks')
        out.mkdir()
        (out/'name-map.json').write_bytes(P(__file__).with_name('name-map.json').read_bytes())
        for g,(reason,pin) in SAMPLE.items():
            d=out/str(g);d.mkdir();src=p if g==2026020151 else z
            (d/'pbp.json').write_bytes(src.read(f'{g}/official-before.json'))
            for n in ['fast-raw.json','fast-events.json','direct-lineage.json','fast-shift-source.json','snapshot-verification.json','target.json','receipt.json']:
                (d/n).write_bytes(src.read(f'{g}/{n}'))
    emit(out/'sample-plan.json',{'scope':'TEST_ONLY','production_approved':False,'accepted_new_snapshots':0,'max_nhl_requests':6,'request_urls':[url(g,s) for g in SAMPLE for s in ('home','away')],'sample':SAMPLE,'targets':{g:sorted(s) for g,s in TARGETS.items()},'name_map_sha256':MAP_SHA,'selection':'fixed approved second batch of 3 REG-only games; three distinct exact ID-bound pairs; not random'})
def collect(out):
    gate=json.loads(P('route-receipt.json').read_bytes())
    require(gate.get('original_gate')=='PASS' and gate.get('route')=='ORIGINAL_SOURCE19_TEST_ONLY' and gate.get('production_approved') is False,'original source gate')
    require(os.environ.get('GITHUB_REF')=='refs/heads/test-only/xg-replay59-20261225' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1','execution guard')
    require(sha((out/'name-map.json').read_bytes())==MAP_SHA,'map SHA')
    plan=json.loads((out/'sample-plan.json').read_bytes())
    require(plan['max_nhl_requests']==6 and plan['request_urls']==[url(g,s) for g in SAMPLE for s in ('home','away')],'fixed URL plan')
    require(not (out/'request-summary.json').exists(),'request summary exists')
    require(not any((out/str(g)/(s+'.receipt.json')).exists() or (out/str(g)/(s+'.raw')).exists() for g in SAMPLE for s in ('home','away')),'source attempt already begun')
    # Every request is independent and diagnostic, with fixed order, no redirects and no retry.
    # A transport/freshness error stops further requests (no new bulk collection).
    attempted=[];failure=None
    for g in SAMPLE:
        for s in ('home','away'):
            try:
                attempted.append({'id':g,'side':s,'url':url(g,s)});fetch(out/str(g),s,url(g,s))
                r,b,err=verify(out/str(g),s,url(g,s));require(not err,'source receipt: '+','.join(err))
            except Exception as e:failure={'id':g,'side':s,'reason':str(e)};break
        if failure:break
    emit(out/'request-summary.json',{'scope':'TEST_ONLY','production_approved':False,'attempted':attempted,'requests':len(attempted),'stopped':failure,'accepted_new_snapshots':0})
    require(not failure and len(attempted)==6,'diagnostic source HOLD')
def analyse(out,write=True):
    result={'scope':'TEST_ONLY_EXPANDED_CONTROL_ADAPTER','production_approved':False,'accepted_new_snapshots':0,'games':[]}
    for g,(reason,pin) in SAMPLE.items():
        d=out/str(g);raw=(d/'pbp.json').read_bytes();require(sha(raw)==pin,'PBP SHA')
        p=json.loads(raw);rec={'id':g,'match':p['awayTeam']['abbrev']+'@'+p['homeTeam']['abbrev'],'selection':reason,'status':'HOLD'}
        try:
            derived=[];rec['sides']={}
            for s in ('home','away'):
                _,b,err=verify(d,s,url(g,s));require(not err,'source receipt')
                rows,stats=parse(b,p,s,g,aliases=False);derived.extend(rows);rec['sides'][s]=stats
            derived.sort(key=lambda r:(r['playerId'],r['shiftNumber']))
            baseline=json.loads((d/'fast-shift-source.json').read_bytes())['data']
            valid=[r for r in baseline if r['typeCode']==517 and r['detailCode']==0 and r['period'] in (1,2,3) and r['duration'] is not None]
            rec['derived_rows']=len(derived);rec['baseline_rows']=len(valid)
            require(collections.Counter(map(key,derived))==collections.Counter(map(key,valid)),'control shift multiset mismatch')
            require([(key(r),r['shiftNumber']) for r in derived]==[(key(r),r['shiftNumber']) for r in valid],'shift order/number mismatch')
            rec['control_exact']=True;rec['status']='STRUCTURAL_CONTROL_EXACT';rec['api_nonshift_rows']=len(baseline)-len(valid)
            data={'data':derived,'total':len(derived)}
            if write:emit(d/'derived-shifts.json',data)
            else:require(json.loads((d/'derived-shifts.json').read_bytes())==data,'rederived output mismatch')
            rec['derived_sha256']=sha((d/'derived-shifts.json').read_bytes())
        except Exception as e:rec['reason']=str(e)
        result['games'].append(rec)
    if write:emit(out/'expanded-adapter-report.json',result)
    return result
if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='preflight':preflight(*map(P,sys.argv[2:]))
    elif cmd=='collect':collect(P(sys.argv[2]))
    elif cmd=='analyse':
        r=analyse(P(sys.argv[2]));print(json.dumps(r,ensure_ascii=False))
        # Structural HOLDs must remain explicit, but three fixed independent controls may still be inspected.
    elif cmd=='verify-local':print(json.dumps(analyse(P(sys.argv[2]),False),ensure_ascii=False,sort_keys=True,indent=2))
    else:raise SystemExit('invalid command')
