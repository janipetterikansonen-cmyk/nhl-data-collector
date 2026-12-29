"""Fixed TEST_ONLY read-only four-control expansion; exactly 8 possible HTML GETs.
No PBP/shift API requests, no new enrollment, no retries. Original source gate only.
"""
import json,pathlib,sys,collections,os
from html_shift_adapter import archive,parse,key,emit,sha,require
from shift_diagnostic import fetch,verify
P=pathlib.Path
OLD_SHA='ee400ddce85f93ba84ff8c1d48482553546c49fb415b1f477e8f8683dc592e15'
PRIOR_SHA='9dc64d4d64f0af82962961a7dc9cbd09895238584f2ba054f2fdf910c6d3a71a'
SAMPLE={
2026020086:('clean_control','58656ed6711e64f3d304566f7fe833a1f1f5d25f78db0ba555cc9fab1b00a1c6'),
2026020106:('mixed_reversible_and_nonreversible','f793db5af392e2ca99ceaa7642e5c021d325eaef39c73635da5662a32b7a560e'),
2026020113:('different_mojibake','d4a54b68ea88e9d127b89806fc8e00ac125dbd88538a70e72655920a319a6e88'),
2026020128:('same_player_new_game','fefe5dd1904f1d7de565cd33ec5b97a69cf193b76e0beffe907b2a241cf34261')}
def url(g,side):return f'https://www.nhl.com/scores/htmlreports/20262027/T{"H" if side=="home" else "V"}{str(g)[4:]}.HTM'
def preflight(old,prior,out):
    require(not out.exists(),'refusing overwrite')
    # Authenticate both complete predecessor archives before any GET.
    with archive(old,OLD_SHA) as z,archive(prior,PRIOR_SHA) as p:
        for g,(reason,pin) in SAMPLE.items():
            raw=z.read(f'{g}/official-before.json');require(sha(raw)==pin,'PBP SHA')
            data=json.loads(raw)
            require(data['id']==g and data['gameState']=='OFF' and data['gameType']==2 and all(r.get('periodDescriptor',{}).get('number',0)<=3 for r in data['plays']),'control identity/regulation')
            require(json.loads(z.read(f'{g}/snapshot-verification.json'))['status']=='RESEARCH_SOURCE_SNAPSHOT_VERIFIED','prior snapshot acceptance')
        require(json.loads(p.read('comparison.json'))['games'][0]['status']=='CONTROL_EXACT','prior strict control status')
        out.mkdir()
        (out/'prior').mkdir();p.extractall(out/'prior')
        for g,(reason,pin) in SAMPLE.items():
            d=out/str(g);d.mkdir()
            (d/'pbp.json').write_bytes(z.read(f'{g}/official-before.json'))
            for n in ['fast-raw.json','fast-events.json','direct-lineage.json','fast-shift-source.json','snapshot-verification.json','target.json']:
                (d/n).write_bytes(z.read(f'{g}/{n}'))
    emit(out/'sample-plan.json',{'scope':'TEST_ONLY','production_approved':False,'accepted_new_snapshots':0,'max_nhl_requests':8,'request_urls':[url(g,s) for g in SAMPLE for s in ('home','away')],'sample':SAMPLE,'selection':'purposive: clean, mixed reversible/non-reversible, distinct mojibake, repeat player in another game; not random or population estimate'})
def collect(out):
    gate=json.loads(P('route-receipt.json').read_bytes())
    require(gate.get('original_gate')=='PASS' and gate.get('route')=='ORIGINAL_SOURCE19_TEST_ONLY' and gate.get('production_approved') is False,'original source gate')
    require(os.environ.get('GITHUB_REF')=='refs/heads/test-only/xg-replay59-20261225' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1','execution guard')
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
    require(not failure and len(attempted)==8,'diagnostic source HOLD')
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
        # Structural HOLDs must remain explicit, but four fixed independent controls may still be inspected.
    elif cmd=='verify-local':print(json.dumps(analyse(P(sys.argv[2]),False),ensure_ascii=False,sort_keys=True,indent=2))
    else:raise SystemExit('invalid command')
