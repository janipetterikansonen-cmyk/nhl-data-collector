"""Single-game exact heading diagnostic, frozen source only. No raw mutation."""
import collections as C, datetime as dt, re
from ot_so_adapter import REQ, MARK, bound_period, full, key, sec, clock, SHA
from shift_diagnostic import Table, PLAYER, SHIFT, norm
def _parse_single_heading(body,p,side):
    """Private parser; caller must verify exact receipt and game pins first."""
    REQ(type(body) is bytes and MARK not in body,'synthetic HTML prohibited')
    bounds,_=bound_period(p);g=p['id']
    REQ(g==2026020094 and side=='away' and p['awayTeam']['id']==55 and SHA(body)=='033207336b7f4c464e839d6b1e73747ffc9c4191151ad5a2ae909c394ed08e94','fixed game/side/HTML pin')
    used=0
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
            if not matches and line=='89 GAUDREAU, FREDDY':
                REQ(n==89 and len(roster[n])==1 and roster[n][0]['playerId']==8477919 and roster[n][0]['teamId']==55 and roster[n][0]['firstName']=={'default':'Frederick'} and roster[n][0]['lastName']=={'default':'Gaudreau'} and used==0,'exact roster identity')
                matches=roster[n];used+=1
            REQ(len(matches)==1,'unmapped/ambiguous player; no other aliases')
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
    REQ(used==1,'one fixed heading required')
    REQ(state=='outside' and len(seen)>=12 and {r['period'] for r in result}==set(bounds),'incomplete report')
    REQ(len(set(map(key,result)))==len(result),'duplicate shift key')
    result.sort(key=lambda r:(r['playerId'],r['shiftNumber']))
    return result,{'synthetic_only':False,'exact_diagnostic_heading_count':used,'teamId':team['id'],'rows':len(result),'players':len(seen),'ot_label':used_ot_label,'summary':summaries,'production_approved':False,'original_gate_unchanged':True}
