"""Diagnostic-only verification for three exact pairs. No raw mutation or gate override."""
import collections as C, json, pathlib, sys
import fehervary_comparison as fc
import name_map_audit as nm
from reg_remaining_controls import TARGETS,SAMPLE,MAP_SHA,EVENTS,url,source_pins
from shift_diagnostic import verify,Table,PLAYER,norm
from encoding_gate import one
P=pathlib.Path
req=fc.req
def load(p):return json.loads(p.read_bytes())
def headings(body,p,side,g,entries):
    """Report exact HTML heading and ID/jersey match for each target without remapping."""
    t=Table();t.feed(body.decode('utf-8',errors='strict'))
    res={}
    for e in entries:
        if e['teamId']!=p[side+'Team']['id']:continue
        i=e['playerId'];r=next(x for x in p['rosterSpots'] if x['playerId']==i)
        candidates=[]
        for cells in t.rows:
            m=PLAYER.fullmatch(' '.join(cells).strip())
            if m and int(m.group(1))==e['jersey']:candidates.append(m.groups())
        req(len(candidates)==1,'target HTML heading nonunique or missing')
        number,last,first=candidates[0]
        req(norm(last)==norm(r['lastName']['default']) and norm(first)==norm(r['firstName']['default']),'target HTML heading requires unapproved alias')
        res[i]={'playerId':i,'teamId':e['teamId'],'jersey':e['jersey'],'html_heading':f'{number} {last}, {first}','html_sha256':fc.sha(body),'side':side}
    return res
def compare_raw(left,right,p,s,derived,entries):
    g=p['id'];r=fc.roster(p);sm0=fc.source_map(s,r,g);sm1=fc.source_map(derived,r,g)
    want={e['playerId']:e for e in entries}
    req(set(want)==TARGETS[g] and len(want)==len(entries),'target IDs')
    for i,e in want.items():
        check=nm.target_entry(p,s,left,i)
        req(all(check[k]==e[k] for k in ('gameId','playerId','teamId','jersey','source_name','roster_name','shifts','change_refs','shift_key_sha256','last_period_type')),'archived identity')
        req(e['last_period_type']=='REG' and sm1[i]==e['roster_name'],'derived identity')
        a=[x for x in s['data'] if x['typeCode']==517 and x['playerId']==i]
        b=[x for x in derived['data'] if x['typeCode']==517 and x['playerId']==i]
        req(C.Counter(map(fc.key,a))==C.Counter(map(fc.key,b)),'derived target shift keys')
    req(len(left)==len(right),'raw length'); counts=C.Counter(); rev=C.Counter(); rows=0
    refs={i:{'on':C.Counter(),'off':C.Counter()} for i in want}
    for ix,(x,y) in enumerate(zip(left,right)):
        if x==y:continue
        rows+=1;req(set(x)==set(y),'raw schema');delta={k for k in x if x[k]!=y[k]}
        req(x['event_type']==y['event_type']=='CHANGE' and delta<=fc.DISPLAY,'non-display or non-CHANGE difference')
        req(x['description']==fc.description(x) and y['description']==fc.description(y),'description mismatch')
        for side in ('on','off'):
            a,b=fc.tokens(x,side),fc.tokens(y,side)
            req([i for i,n in a]==[i for i,n in b],'player IDs/order changed')
            for (i,n),(ii,m) in zip(a,b):
                if n==m:continue
                req(i in sm0 and n==sm0[i] and m==r[i][2] and sm1[i]==m,'unbound display change')
                if i in want:
                    e=want[i];req((n,m)==(e['source_name'],e['roster_name']),'not exact target pair')
                    counts[i]+=1;refs[i][side][(y['period'],y['period_seconds'])]+=1
                else:
                    req(fc.reversible(n,m),'unapproved other nonreversible difference');rev[i]+=1
    for i,e in want.items():
        req(counts[i]==sum(e['change_refs'].values()),'target tokens not fully covered')
        a=[x for x in s['data'] if x['typeCode']==517 and x['playerId']==i]
        for side in ('on','off'):
            req(refs[i][side]==fc.event_keys(a,side),'derived target change clocks')
    return {'status':'NAME_PRESENTATION_EXPLAINED_DIAGNOSTIC_ONLY','original_raw_gate':'HOLD','raw_exact':left==right,'changed_rows':rows,'target_tokens':dict(counts),'reversible_tokens':dict(rev),'target_shifts':sum(e['shifts'] for e in entries)}
def comparison(root):
    mp=nm.load_frozen(root/'name-map.json',MAP_SHA)
    report={'scope':'TEST_ONLY','production_approved':False,'accepted_new_snapshots':0,'original_gate_unchanged':True,'games':[]}
    for g in SAMPLE:
        rec={'id':g,'match':SAMPLE[g][0],'status':'HOLD','original_raw_gate':'HOLD','targets':sorted(TARGETS[g])}
        try:
            d=root/str(g);source_pins(root,g);p=load(d/'pbp.json');s=load(d/'fast-shift-source.json')
            entries=[e for e in mp['entries'] if e['gameId']==g]
            req({e['playerId'] for e in entries}==TARGETS[g],'all exact map targets')
            for e in entries:
                for k,fn in [('pbp_sha256','pbp.json'),('shift_sha256','fast-shift-source.json'),('raw_sha256','fast-raw.json'),('lineage_sha256','direct-lineage.json')]:
                    req(fc.sha((d/fn).read_bytes())==e[k],'pinned '+fn)
            proof={}
            for side in ('home','away'):
                _,html,err=verify(d,side,url(g,side));req(not err,'HTML receipt failure')
                proof.update(headings(html,p,side,g,entries))
            rec['html_headings']=proof
            req(set(proof)==TARGETS[g],'all target heading proof')
            strict=one(root,g);rec['strict']=strict
            req(strict['original_raw_gate']=='HOLD' and strict['status']=='HOLD','strict raw gate unchanged')
            for k in ('baseline_raw_exact','baseline_lineage_exact','baseline_events_exact','html_lineage_exact','html_features_exact','html_events_exact'):req(strict[k],k)
            req(strict['max_abs_xg_error']==0.0 and strict['events']==EVENTS[g],'xG mismatch')
            a=root/'replay'/f'{g}-archived-json';b=root/'replay'/f'{g}-html-derived'
            diag=compare_raw(load(a/'fast-raw.json'),load(b/'fast-raw.json'),p,s,load(d/'derived-shifts.json'),entries)
            cnt=C.Counter(x.get('playerId') for x in strict['violations'])
            req(all(x.get('reason')=='not reversible UTF-8 misdecoding' for x in strict['violations']) and cnt==C.Counter(diag['target_tokens']),'unexpected strict violation')
            rec.update(status=diag['status'],diagnostic=diag)
        except Exception as e:rec['reason']=str(e)
        report['games'].append(rec)
    return report
if __name__=='__main__':print(json.dumps(comparison(P(sys.argv[1])),ensure_ascii=False,indent=2,sort_keys=True))
