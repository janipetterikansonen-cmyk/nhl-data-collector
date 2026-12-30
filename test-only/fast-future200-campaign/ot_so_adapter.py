"""TEST_ONLY candidate for regular-season OT/SO clocks. No network or live output.
The public parser accepts explicitly synthetic HTML fixtures ONLY.
Real same-game HTML and an independently authorized receipt gate are still required.
"""
import collections as C, datetime as dt, hashlib, html, json, pathlib as pl, re
import html_shift_adapter as ha
from shift_diagnostic import Table, PLAYER, SHIFT, norm
import name_map_audit as nm
import fehervary_comparison as fc
P=pl.Path
REQ=fc.req
SHA=fc.sha
MATRIX_SHA='0b492f6e3801c064dad9cc4bcb56a413b056aae8e5c412c5085b1d928b19b12e'
MAP_SHA='30de328dd5d67aef815cbef00a9f0aede1acca1e807ebe0d0178265ebe45ca9d'
GAMES={2026020094:('batch-01.zip','SO',300,798,35,72,{8477919}),
2026020111:('batch-01.zip','OT',127,779,20,85,{8477919,8479705}),
2026020112:('batch-01.zip','OT',143,762,20,81,{8482447,8483476}),
2026020114:('batch-01.zip','OT',97,751,15,85,{8482765}),
2026020147:('batch-02.zip','OT',232,699,26,65,{8478840}),
2026020149:('batch-02.zip','SO',300,789,36,86,{8477919})}
MARK=b'<meta name="test-only-fixture" content="SYNTHETIC_FROM_ARCHIVED_JSON_NOT_OFFICIAL_HTML">'
CLOCK=re.compile(r'^[0-9]{1,2}:[0-5][0-9]$')
def sec(x):
    REQ(type(x) is str and CLOCK.fullmatch(x) is not None,'clock format')
    a,b=map(int,x.split(':'));return a*60+b
def clock(x):
    REQ(type(x) is int and x>=0,'clock range');return f'{x//60:02d}:{x%60:02d}'
def key(r):
    return tuple(r[k] for k in ('gameId','teamId','playerId','period','shiftNumber','startTime','endTime','duration'))
def load(b):return json.loads(b)
def bound_period(p):
    g=p['id'];REQ(g in GAMES and p['gameState']=='OFF' and p['gameType']==2 and p['season']==20262027,'fixed regular-season final game')
    mode=p['gameOutcome']['lastPeriodType'];REQ(mode==GAMES[g][1],'fixed ending type')
    end_per=4 if mode=='OT' else 5
    REQ(p['periodDescriptor']=={'number':end_per,'periodType':mode,'maxRegulationPeriods':3},'final period descriptor')
    if mode=='OT':REQ(p['gameOutcome'].get('otPeriods')==1,'one regular-season OT only')
    plays=p['plays']; periods=C.defaultdict(list); seen=set()
    for x in plays:
        d=x['periodDescriptor'];n=d['number'];REQ(type(n) is int and n in range(1,end_per+1) and d['maxRegulationPeriods']==3 and d['periodType']==('REG' if n<=3 else 'OT' if n==4 else 'SO'),'PBP period type')
        REQ(x['eventId'] not in seen,'duplicate PBP event ID');seen.add(x['eventId'])
        a,b=sec(x['timeInPeriod']),sec(x['timeRemaining']);limit=1200 if n<=3 else 300 if n==4 else 0
        REQ(a+b==limit,'PBP period clock');periods[n].append((a,x['typeDescKey'],x))
    REQ(set(periods)==set(range(1,end_per+1)),'PBP period coverage')
    ends={}
    for n,rows in periods.items():
        starts=[a for a,t,_ in rows if t=='period-start'];finish=[a for a,t,_ in rows if t=='period-end']
        REQ(starts==[0] and len(finish)==1,'unique period endpoints')
        e=finish[0];REQ(all(0<=a<=e for a,t,x in rows),'PBP beyond played time')
        if n<=3:REQ(e==1200,'incomplete regulation')
        if n==4:
            goals=[a for a,t,_ in rows if t=='goal']
            REQ((mode=='OT' and 0<e<=300 and goals==[e]) or (mode=='SO' and e==300 and goals==[]),'OT terminal goal/end')
        if n==5:REQ(e==0 and sum(t=='shootout-complete' for _,t,_ in rows)==1,'SO terminal marker')
        ends[n]=e
    REQ(ends[4]==GAMES[g][2],'fixed archived OT end')
    REQ([(n,a) for n,rows in periods.items() for a,t,_ in rows if t=='game-end']==[(end_per,ends[end_per])],'unique final game end')
    # Regulation score from scoring events; no SO/OT goal included.
    rg=C.Counter(x['details']['eventOwnerTeamId'] for n in (1,2,3) for _,t,x in periods[n] if t=='goal')
    teams={p[s+'Team']['id'] for s in ('home','away')}
    REQ(set(rg)<=teams and len(teams)==2 and len({rg[i] for i in teams})==1,'regulation tied')
    return {1:1200,2:1200,3:1200,4:ends[4]},rg
def checked_shifts(p,s,bounds):
    g=p['id'];roster=fc.roster(p);rows=s['data'];REQ(type(rows) is list and s['total']==len(rows),'shift source shape')
    groups=C.defaultdict(list);markers=C.Counter()
    for r in rows:
        i=r['playerId'];n=r['period'];team=r['teamId']
        REQ(r['gameId']==g and team in (p['homeTeam']['id'],p['awayTeam']['id']),'shift source game/team')
        if r['typeCode']!=517:
            # Known archived goal markers; never create shift rows for them.
            REQ(r['typeCode']==505 and r['detailCode'] in (801,802,803,804,805,806),'unknown nonshift marker')
            REQ(n in bounds or (n==5 and p['gameOutcome']['lastPeriodType']=='SO'),'marker period')
            markers[(n,r['typeCode'],r['detailCode'])]+=1
            continue
        REQ(r['detailCode']==0 and i in roster and team==roster[i][0] and type(n) is int and n in bounds,'shift type, identity or period')
        a,b,d=map(sec,(r['startTime'],r['endTime'],r['duration']))
        REQ(0<=a<b<=bounds[n] and b-a==d,'shift clock beyond played period')
        REQ(type(r['shiftNumber']) is int and r['shiftNumber']>=1,'shift sequence type')
        groups[i].append(r)
    valid=[r for r in rows if r['typeCode']==517]
    REQ(len(set(map(key,valid)))==len(valid) and valid==sorted(valid,key=lambda r:(r['playerId'],r['shiftNumber'])),'duplicate/order shift source')
    for i,rs in groups.items():
        last={};p0=0
        for j,r in enumerate(rs,1):
            n=r['period'];a,b=sec(r['startTime']),sec(r['endTime'])
            REQ(r['shiftNumber']==j and n>=p0 and a>=last.get(n,0),'shift sequence/overlap')
            last[n]=b;p0=n
    for team in (p['homeTeam']['id'],p['awayTeam']['id']):
        REQ({r['period'] for r in valid if r['teamId']==team}==set(bounds),'both teams all played periods')
    return valid,markers
def verify_raw(p,valid,raw,lineage,events,bounds):
    g=p['id'];rmap={};lmap={};names={r['playerId']:fc.sm(r) for r in valid};pbp={x['eventId']:x for x in p['plays']}
    for r,l in zip(raw,lineage):
        eid=r['event_id'];REQ(eid not in rmap and r['event_idx']==l['event_idx'] and eid==l['event_id'] and r['period']==l['period'] and r['period_time']==l['period_time'] and r['event_type']==l['event_type'],'raw/lineage identity')
        rmap[eid]=r;lmap[eid]=l
        if r['event_type']=='CHANGE':
            REQ(r['game_id'] is None and l['game_id'] is None and l['eventId'] is None and l['sortOrder'] is None,'archived generated CHANGE provenance')
        else:
            o=pbp.get(l['eventId'])
            REQ(r['game_id']==l['game_id']==g and o is not None and o['sortOrder']==l['sortOrder'] and o['periodDescriptor']['number']==r['period'] and o['timeInPeriod']==r['period_time'],'official raw event provenance')
        n=r['period'];REQ(((n in bounds and 0<=r['period_seconds']<=bounds[n]) or (n==5 and p['gameOutcome']['lastPeriodType']=='SO' and r['period_seconds']==0)),'raw period/clock')
        if n==5:REQ(r['event_type']!='CHANGE','SO is not shift time')
    REQ(len(raw)==len(lineage)==len(rmap),'raw/lineage row count')
    result={}
    for side,field in [('on','startTime'),('off','endTime')]:
        want=C.Counter((r['playerId'],r['period'],sec(r[field])) for r in valid)
        got=C.Counter()
        for r in raw:
            if r['event_type']!='CHANGE':continue
            REQ(r['description']==fc.description(r),'CHANGE description')
            for i,n in fc.tokens(r,side):
                REQ(i in names and n==names[i],'CHANGE identity/name');got[(i,r['period'],r['period_seconds'])]+=1
        REQ(got==want,'all-player CHANGE references')
        result[side]=sum(got.values())
    seen=set()
    for x in events:
        eid=x['event_id'];REQ(eid in rmap and eid not in seen and x['period'] in (1,2,3),'xG must be regulation-only and unique')
        seen.add(eid);r=rmap[eid];l=lmap[eid];o=pbp.get(l['eventId'])
        REQ(o is not None and o['sortOrder']==l['sortOrder'] and o['periodDescriptor']['number']==x['period'] and o['timeInPeriod']==x['time'],'xG direct official event lineage')
        REQ((x['period'],x['event_type'],x['team'],x['time'],x['player'],x['x'],x['y'])==(r['period'],r['event_type'],r['event_team_abbr'],r['period_time'],r['event_player_1_id'],r['x'],r['y']),'xG raw event identity')
    return result
def load_controls(base,matrix_path):
    b=matrix_path.read_bytes();REQ(SHA(b)==MATRIX_SHA,'V3 pin');matrix=load(b)
    REQ(matrix['schema']=='TEST_ONLY_GAME_BOUND_EVIDENCE_MATRIX_V3' and matrix['original_gate_unchanged'] is True and matrix['production_approved'] is False,'matrix scope')
    REQ(SHA((base/'fast_future200_stage16/name-map.json').read_bytes())==MAP_SHA,'original map pin')
    holds=[e for e in matrix['entries'] if e['html_xg_proof'] is None]
    REQ(len(holds)==8 and {e['gameId'] for e in holds}==set(GAMES),'exact 8 HOLD')
    result={}
    for arc in sorted({v[0] for v in GAMES.values()}):
        with nm.open_pinned(base/'fast_future200_stage8'/arc) as z:
            for g,(a,kind,terminal,total,ot,xg,ids) in GAMES.items():
                if a!=arc:continue
                nm.receipt_check(z,g)
                es=[e for e in holds if e['gameId']==g]
                REQ({e['playerId'] for e in es}==ids,'exact HOLD players')
                v=load(z.read(f'{g}/snapshot-verification.json'));REQ(v['id']==g and v['status']=='RESEARCH_SOURCE_SNAPSHOT_VERIFIED' and v['production_approved'] is False,'archived snapshot receipt')
                names=('fast-pbp-source.json','fast-shift-source.json','fast-raw.json','direct-lineage.json','fast-events.json')
                data={n:z.read(f'{g}/{n}') for n in names}
                REQ(data[names[0]]==z.read(f'{g}/official-before.json')==z.read(f'{g}/official-after.json'),'stable PBP')
                for e in es:
                    for n,k in zip(names[:4],('pbp_sha256','shift_sha256','raw_sha256','lineage_sha256')):
                        REQ(SHA(data[n])==e[k],'map source pin '+n)
                REQ(SHA(data[names[4]])==v['fast_events_sha256'],'original event SHA')
                p,s,raw,lineage,events=(load(data[n]) for n in names)
                bounds,score=bound_period(p);valid,markers=checked_shifts(p,s,bounds)
                refs=verify_raw(p,valid,raw,lineage,events,bounds)
                REQ(len(valid)==total and sum(r['period']==4 for r in valid)==ot and len(events)==xg,'fixed archived expectations')
                for e in es:
                    ck=nm.target_entry(p,s,raw,e['playerId'])
                    REQ(all(ck[k]==e[k] for k in ck if k not in ('evidence_tier','strict_raw_gate')),'target map recomputation')
                result[g]={'pbp':p,'source':s,'valid':valid,'bounds':bounds,'events':events,'raw':raw,'lineage':lineage,'entries':es,
                    'report':{'gameId':g,'match':p['awayTeam']['abbrev']+'@'+p['homeTeam']['abbrev'],'last_period_type':kind,'ot_played_seconds':terminal,
                    'regulation_score':{'away':score[p['awayTeam']['id']],'home':score[p['homeTeam']['id']]},'regulation_shift_rows':total-ot,'ot_shift_rows':ot,'so_shift_rows':0,
                    'all_shift_rows':total,'raw_change_refs':refs,'nonshift_markers':sum(markers.values()),'so_markers':sum(c for (n,t,d),c in markers.items() if n==5),
                    'archived_regulation_xg_events':xg,'new_xg_replays':0,'raw_gate':'UNCHANGED_HOLD','status':'ARCHIVED_BASELINE_ONLY_HOLD',
                    'source_pins':{n:SHA(b) for n,b in data.items()},'archive_sha256':nm.PIN[arc],'targets':[{'playerId':e['playerId'],'teamId':e['teamId'],'jersey':e['jersey'],'source_name':e['source_name'],'roster_name':e['roster_name'],'regulation_shifts':e['regulation_shifts'],'overtime_shifts':e['overtime_shifts'],'change_refs':e['change_refs']} for e in es]}}
    REQ(set(result)==set(GAMES),'all games loaded')
    return result

def full(team):return team['placeName']['default']+' '+team['commonName']['default']
def parse_fixture(body,p,side):
    """Only marked synthetic fixture; no receipt or real-source qualification."""
    REQ(type(body) is bytes and body.count(MARK)==1,'real/unmarked HTML prohibited in preparation')
    bounds,_=bound_period(p);g=p['id'];REQ(side in ('home','away'),'side')
    t=Table();t.feed(body.decode('utf-8',errors='strict'));w=norm(' '.join(t.all))
    date=dt.date.fromisoformat(p['gameDate'])
    REQ('TOISHIFTREPORT' in w and 'GAME'+str(g)[-4:] in w and 'FINAL' in w,'HTML game/Final')
    REQ(norm(date.strftime('%B')+' '+str(date.day)+', '+str(date.year)) in w,'HTML date')
    for k in ('homeTeam','awayTeam'):REQ(norm(full(p[k])) in w,'HTML teams')
    team=p[side+'Team'];other=p[('away' if side=='home' else 'home')+'Team']
    headings=[norm(r[0]) for r in t.rows if len(r)==1 and norm(r[0]) in {norm(full(team)),norm(full(other))}]
    REQ(headings==[norm(full(team))],'HTML side heading')
    roster=C.defaultdict(list)
    for x in p['rosterSpots']:
        if x['teamId']==team['id']:roster[x['sweaterNumber']].append(x)
    active=None;state='outside';result=[];seen=set();summaries=[];used_ot_label=None
    def period(label):
        nonlocal used_ot_label
        REQ(label in ('1','2','3','4','OT'),'unsupported period or shootout shift')
        if label in ('OT','4'):
            REQ(used_ot_label in (None,label),'mixed overtime labels')
            used_ot_label=label
            return 4
        return int(label)
    for cells in t.rows:
        line=' '.join(cells).strip();m=PLAYER.fullmatch(line)
        if m:
            REQ(state=='outside','missing preceding player summary')
            n,last,first=m.groups();n=int(n)
            matches=[x for x in roster[n] if norm(last)==norm(x['lastName']['default']) and norm(first)==norm(x['firstName']['default'])]
            REQ(len(matches)==1,'unmapped/ambiguous player; no aliases')
            active=matches[0];pid=active['playerId'];REQ(pid not in seen,'duplicate player heading');seen.add(pid)
            state='heading';rows=[];period_summaries={};last_end={};continue
        if cells and cells[0]=='Shift #':
            REQ(state=='heading' and len(cells)==6,'wrong shift header');state='shifts';continue
        if cells and cells[:2]==['Per','SHF']:
            REQ(state=='shifts' and rows,'missing shift rows');state='summary';continue
        if state=='shifts' and line:
            m=SHIFT.fullmatch(line);REQ(m is not None and len(cells)==6,'unexpected shift row')
            n,per,start,left1,end,left2,dur=m.groups();n=int(n);per=period(per)
            limit=1200 if per<=3 else 300
            a,b,l1,l2,d=map(sec,(start,end,left1,left2,dur))
            REQ(n==len(rows)+1 and 0<=a<b<=bounds[per] and b-a==d and l1==limit-a and l2==limit-b,'shift number/clock/duration')
            REQ(not rows or per>=rows[-1]['period'],'period order')
            REQ(a>=last_end.get(per,0),'overlapping or repeated shift');last_end[per]=b
            REQ(cells[5] in ('','G','P','GP'),'unexpected report marker')
            rows.append({'gameId':g,'teamId':team['id'],'playerId':pid,'period':per,'shiftNumber':n,'startTime':clock(a),'endTime':clock(b),'duration':clock(d)})
            continue
        if state=='summary' and line:
            REQ(len(cells)==7 and cells[1].isdigit(),'malformed summary')
            label='TOT' if cells[0]=='TOT' else period(cells[0])
            REQ(label not in period_summaries,'duplicate summary')
            subset=rows if label=='TOT' else [r for r in rows if r['period']==label]
            count=len(subset);dur=sum(sec(r['duration']) for r in subset)
            REQ(int(cells[1])==count and sec(cells[3])==dur,'summary count/TOI mismatch')
            REQ(sum(sec(cells[j]) for j in (4,5,6))==dur,'strength TOI sum mismatch')
            period_summaries[label]=(count,dur)
            if label=='TOT':
                REQ({r['period'] for r in rows}<=set(period_summaries)<=set(bounds)|{'TOT'},'missing played-period summary')
                result.extend(rows);summaries.append({'playerId':pid,'count':count,'duration_seconds':dur});state='outside';active=None
            continue
        if line and (SHIFT.fullmatch(line) or re.match(r'^\d+\s+(?:SO|5)\s+\d+:',line)):raise ValueError('orphan shift row')
    REQ(state=='outside' and len(seen)>=12 and {r['period'] for r in result}==set(bounds),'incomplete report')
    REQ(len(set(map(key,result)))==len(result),'duplicate shift key')
    result.sort(key=lambda r:(r['playerId'],r['shiftNumber']))
    return result,{'synthetic_only':True,'teamId':team['id'],'rows':len(result),'players':len(seen),'ot_label':used_ot_label,'summary':summaries,'production_approved':False,'original_gate_unchanged':True}
def synthetic_fixture(p,valid,side,label='OT'):
    """Build explicit fixture from one source. Not an independent observation.
    Strength fields are synthetic placeholders (all duration assigned EV).
    """
    REQ(label in ('OT','4'),'fixture label')
    bounds,_=bound_period(p);team=p[side+'Team'];g=p['id'];date=dt.date.fromisoformat(p['gameDate'])
    esc=lambda x:html.escape(str(x),quote=True)
    tr=lambda a:'<tr>'+''.join('<td>'+esc(x)+'</td>' for x in a)+'</tr>'
    parts=['<html><head>',MARK.decode(),'</head><body>',f'<p>TOI SHIFT REPORT GAME {str(g)[-4:]} FINAL {date.strftime("%B")} {date.day}, {date.year}</p>',f'<p>{esc(full(p["awayTeam"]))} {esc(full(p["homeTeam"]))}</p>','<table>',tr([full(team)])]
    rs={r['playerId']:r for r in p['rosterSpots'] if r['teamId']==team['id']}
    groups=C.defaultdict(list)
    for r in valid:
        if r['teamId']==team['id']:groups[r['playerId']].append(r)
    lab=lambda n:label if n==4 else str(n)
    for i,rows in sorted(groups.items()):
        r=rs[i];parts.append(tr([f"{r['sweaterNumber']} {r['lastName']['default'].upper()}, {r['firstName']['default'].upper()}"]))
        parts.append(tr(['Shift #','Per','Start of Shift','End of Shift','Duration','Event']))
        for x in rows:
            n=x['period'];limit=1200 if n<=3 else 300
            a,b=sec(x['startTime']),sec(x['endTime'])
            parts.append(tr([x['shiftNumber'],lab(n),clock(a)+' / '+clock(limit-a),clock(b)+' / '+clock(limit-b),x['duration'],'']))
        parts.append(tr(['Per','SHF','AVG','TOI','EV','PP','SH']))
        for n in sorted({r['period'] for r in rows})+['TOT']:
            subset=rows if n=='TOT' else [r for r in rows if r['period']==n]
            dur=sum(sec(r['duration']) for r in subset)
            parts.append(tr([n if n=='TOT' else lab(n),len(subset),clock(dur//len(subset)),clock(dur),clock(dur),'00:00','00:00']))
    parts+=['</table></body></html>']
    return ''.join(parts).encode('utf-8')
def match_fixture(body,control,side):
    rows,stat=parse_fixture(body,control['pbp'],side)
    baseline=[r for r in control['valid'] if r['teamId']==control['pbp'][side+'Team']['id']]
    REQ(list(map(key,rows))==list(map(key,baseline)),'whole-side shift identity/order does not match archived baseline')
    return stat
