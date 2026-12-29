"""Fixed TEST_ONLY offline adapter; no HTML/JSON requests, no enrollment.
Derived dictionaries are an internal input to the original package, not NHL API responses.
"""
import pathlib as pl, json, zipfile, hashlib, sys, re, collections, datetime as dt
try:
    from shift_diagnostic import Table, PLAYER, SHIFT, norm, sec, sha, require, verify, SAMPLE, urls
except ImportError:
    from diagnostic import Table, PLAYER, SHIFT, norm, sec, sha, require, verify, SAMPLE, urls
P=pl.Path
DIAG_SHA='a2de44e4201599aa8e0671eeaf06df045c13f23f342bda0eacd708f536286f5f'
BATCH_SHA='34dd48069cfc5fb14e3a64645e049f233b2e1bacd3156261e4d2e92d2f361eab'
CONTROLS=(2026020152,2026020153)
ALIASES={(2026020154,'home',17,8478840,'BORGEN','WILLIAM','WILL'),(2026020357,'home',89,8477919,'GAUDREAU','FREDDY','FREDERICK')}
def emit(p,o):
    require(not p.exists(),'refusing overwrite')
    p.write_text(json.dumps(o,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
def archive(p,pin):
    require(sha(p.read_bytes())==pin,'archive digest')
    z=zipfile.ZipFile(p); ns=[x for x in z.namelist() if not x.endswith('/')]
    require(z.testzip() is None and len(ns)==len(set(ns)),'archive CRC/duplicates')
    pairs=[l.split('  ',1) for l in z.read('SHA256SUMS').decode().splitlines()]
    require(len(pairs)==len(ns)-1 and set(n for h,n in pairs)==set(ns)-{'SHA256SUMS'} and all(sha(z.read(n))==h for h,n in pairs),'archive manifest')
    require(all(not P(n).is_absolute() and '..' not in P(n).parts for n in ns),'unsafe member')
    return z
def clock(x):return f'{x//60:02d}:{x%60:02d}'
def key(r):return tuple(r[k] for k in ('teamId','playerId','period','startTime','endTime','duration'))
def parse(raw,p,side,g,aliases=False):
    require(p['id']==g and p['gameState']=='OFF' and p['gameType']==2,'PBP identity/status')
    require(not any(x.get('periodDescriptor',{}).get('number',0)>3 for x in p['plays']),'not a regulation-only game; separate research needed')
    t=Table();t.feed(raw.decode('utf-8',errors='strict')); w=norm(' '.join(t.all))
    date=dt.date.fromisoformat(p['gameDate'])
    require('TOISHIFTREPORT' in w and 'GAME'+str(g)[-4:] in w and 'FINAL' in w,'HTML game/Final')
    require(norm(date.strftime('%B')+' '+str(date.day)+', '+str(date.year)) in w,'HTML date')
    full=lambda e:e['placeName']['default']+' '+e['commonName']['default']
    for k in ('homeTeam','awayTeam'):require(norm(full(p[k])) in w,'HTML teams')
    team=p[side+'Team'];other=p[('away' if side=='home' else 'home')+'Team']
    headings=[norm(r[0]) for r in t.rows if len(r)==1 and norm(r[0]) in {norm(full(team)),norm(full(other))}]
    require(headings==[norm(full(team))],'HTML side heading')
    roster=collections.defaultdict(list)
    for x in p['rosterSpots']:
        if x['teamId']==team['id']:roster[x['sweaterNumber']].append(x)
    active=None;state='outside';result=[];seen=set();summaries=[];used_alias=[]
    for cells in t.rows:
        line=' '.join(cells).strip()
        m=PLAYER.fullmatch(line)
        if m:
            require(state=='outside','missing preceding player summary')
            n,last,first=m.groups();n=int(n)
            candidates=[]
            for x in roster[n]:
                if norm(last)!=norm(x['lastName']['default']):continue
                if norm(first)==norm(x['firstName']['default']):candidates.append(x)
                elif aliases and (g,side,n,x['playerId'],norm(last),norm(first),norm(x['firstName']['default'])) in ALIASES:
                    candidates.append(x);used_alias.append(x['playerId'])
            require(len(candidates)==1,'unmapped/ambiguous player')
            active=candidates[0];pid=active['playerId'];require(pid not in seen,'duplicate player heading');seen.add(pid)
            state='heading';rows=[];period_summaries={};last_end={};continue
        if cells and cells[0]=='Shift #':
            require(state=='heading' and len(cells)==6,'wrong shift header');state='shifts';continue
        if cells and cells[:2]==['Per','SHF']:
            require(state=='shifts' and rows,'missing shift rows');state='summary';continue
        if state=='shifts' and line:
            m=SHIFT.fullmatch(line)
            require(m is not None and len(cells)==6,'unexpected shift row '+line[:80])
            n,per,start,left1,end,left2,dur=m.groups();require(per in ('1','2','3'),'nonreg shift')
            n,per=int(n),int(per);a,b,l1,l2,d=map(sec,(start,end,left1,left2,dur))
            require(n==len(rows)+1 and 0<=a<b<=1200 and b-a==d and l1==1200-a and l2==1200-b,'shift number/clock/duration')
            require(not rows or per>=rows[-1]['period'],'period order')
            require(a>=last_end.get(per,0),'overlapping or repeated shift');last_end[per]=b
            require(cells[5] in ('','G','P','GP'),'unexpected report marker')
            # Do not invent provider row IDs, eventNumber or nonshift marker rows.
            rows.append({'id':None,'detailCode':0,'duration':clock(d),'endTime':clock(b),'eventDescription':None,'eventDetails':None,'eventNumber':None,'firstName':active['firstName']['default'],'gameId':g,'hexValue':None,'lastName':active['lastName']['default'],'period':per,'playerId':pid,'shiftNumber':n,'startTime':clock(a),'teamAbbrev':team['abbrev'],'teamId':team['id'],'teamName':full(team),'typeCode':517})
            continue
        if state=='summary' and line:
            require(len(cells)==7 and cells[0] in ('1','2','3','TOT') and cells[1].isdigit(),'malformed summary')
            label=cells[0];require(label not in period_summaries,'duplicate summary')
            subset=rows if label=='TOT' else [r for r in rows if r['period']==int(label)]
            count=len(subset);dur=sum(sec(r['duration']) for r in subset)
            require(int(cells[1])==count and sec(cells[3])==dur,'summary count/TOI mismatch')
            require(sum(sec(cells[j]) for j in (4,5,6))==dur,'strength TOI sum mismatch')
            period_summaries[label]=(count,dur)
            if label=='TOT':
                require({str(r['period']) for r in rows} <= set(period_summaries) <= {'1','2','3','TOT'},'missing played-period summary')
                result.extend(rows);summaries.append({'playerId':pid,'count':count,'duration_seconds':dur});state='outside';active=None
            continue
        if line and SHIFT.fullmatch(line):raise ValueError('orphan shift row')
    require(state=='outside' and len(seen)>=12 and {r['period'] for r in result}=={1,2,3},'incomplete report')
    require(len(set(key(r) for r in result))==len(result),'duplicate shift key')
    return result,{'teamId':team['id'],'players':len(seen),'rows':len(result),'alias_player_ids':used_alias,'summary':summaries}
def prep(diag,batch,out):
    require(not out.exists(),'existing output');out.mkdir()
    with archive(diag,DIAG_SHA) as z,archive(batch,BATCH_SHA) as old:
        # Fixed source package only; no live fetch.
        source=out/'source';source.mkdir();z.extractall(source)
        report={'scope':'TEST_ONLY_OFFLINE_ADAPTER','production_approved':False,'accepted_new_snapshots':0,'real_locks':0,'nhl_calls':0,'odds_papi_credits':0,'games':[]}
        for g,(kind,pin) in SAMPLE.items():
            d=source/str(g);gd=out/str(g);gd.mkdir()
            raw=(d/('archived-pbp.raw' if kind!='untouched' else 'pbp.raw')).read_bytes()
            require(sha(raw)==pin,'PBP pin')
            if kind=='untouched':
                _,_,err=verify(d,'pbp',urls(g,kind)['pbp']);require(not err,'PBP receipt')
            p=json.loads(raw);rec={'id':g,'group':kind,'pbp_sha256':sha(raw),'status':'HOLD'}
            try:
                derived=[];rec['sides']={}
                for side in ('home','away'):
                    _,body,err=verify(d,side,urls(g,kind)[side]);require(not err,'HTML source receipt')
                    rr,stat=parse(body,p,side,g,aliases=True);derived+=rr;rec['sides'][side]=stat
                derived.sort(key=lambda r:(r['playerId'],r['shiftNumber']))
                require(len(set(key(r) for r in derived))==len(derived),'duplicate merged')
                rec['derived_rows']=len(derived);rec['status']='STRUCTURAL_CANDIDATE'
                if g in CONTROLS:
                    b=old.read(f'{g}/fast-shift-source.json')
                    require(b==(d/'archived-shift.raw').read_bytes() and raw==old.read(f'{g}/official-before.json'),'control pin')
                    baseline=json.loads(b)['data'];valid=[r for r in baseline if r['typeCode']==517 and r['detailCode']==0 and r['period'] in (1,2,3) and r['duration'] is not None]
                    require(collections.Counter(map(key,derived))==collections.Counter(map(key,valid)),'control shift mismatch')
                    require([(key(r),r['shiftNumber']) for r in derived]==[(key(r),r['shiftNumber']) for r in valid],'control order/shift number mismatch')
                    rec['control_exact']=True;rec['api_nonshift_rows']=len(baseline)-len(valid)
                    for n in ['fast-raw.json','fast-events.json','direct-lineage.json','fast-shift-source.json','snapshot-verification.json','target.json']:
                        (gd/n).write_bytes(old.read(f'{g}/{n}'))
                    require(json.loads((gd/'snapshot-verification.json').read_bytes())['status']=='RESEARCH_SOURCE_SNAPSHOT_VERIFIED','control acceptance')
                (gd/'pbp.json').write_bytes(raw)
                emit(gd/'derived-shifts.json',{'data':derived,'total':len(derived)})
                rec['derived_sha256']=sha((gd/'derived-shifts.json').read_bytes())
            except Exception as e:rec['reason']=str(e)
            report['games'].append(rec)
        emit(out/'adapter-report.json',report)
        require(all(r['status']=='STRUCTURAL_CANDIDATE' and (r['group']!='control' or r['control_exact']) for r in report['games']),'one or more structural candidates HOLD')
if __name__=='__main__':prep(*map(P,sys.argv[1:]))
