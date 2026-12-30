"""TEST_ONLY: physical-event mapping, never a corrected xG or source approval."""
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'xg-v8' if (Path(__file__).resolve().parent.parent/'xg-v8').exists() else Path(__file__).resolve().parent.parent/'v8'))
from detector import checked_bytes, require, mp_version, mp_delta, nhl_payload, temporal, abbr

CLASS={'shot-on-goal':'SHOT','missed-shot':'MISS','goal':'GOAL','blocked-shot':'BLOCK'}
def stamp(period,clock):
    require(isinstance(clock,str) and len(clock)==5 and clock[2]==':' and clock[:2].isdigit() and clock[3:].isdigit(),'BAD_CLOCK')
    m,s=map(int,clock.split(':'))
    require(0<=s<60 and 60*m+s<=(1200 if period<=3 else 300),'BAD_CLOCK')
    return (period-1)*1200+60*m+s

def nhl_events(source):
    p=source['payload']; require(source['receipt']['kind']=='play-by-play','PBP_REQUIRED')
    tids={p[k]['id']:abbr(p[k]['abbrev']) for k in ('homeTeam','awayTeam')}
    roster={}
    for r in p['rosterSpots']:
        player=r['playerId']; team=r['teamId']
        require(team in tids and (player not in roster or roster[player]==team),'ROSTER_CONFLICT')
        roster[player]=team
    out={};excluded=0;seen=set()
    for e in p['plays']:
        k=e['typeDescKey']
        if k not in CLASS:continue
        n=e['periodDescriptor']['number'];typ=e['periodDescriptor']['periodType']
        if typ=='SO':
            excluded+=1;continue
        require((n in (1,2,3) and typ=='REG') or (n==4 and typ=='OT'),'PERIOD_TYPE')
        i=e['eventId'];require(type(i)==int and i not in seen,'DUP_OFFICIAL_EVENT');seen.add(i)
        d=e.get('details',{});player=d.get('scoringPlayerId') if k=='goal' else d.get('shootingPlayerId')
        require(player in roster,'MISSING_SHOOTER_ROSTER')
        team=roster[player];owner=d.get('eventOwnerTeamId')
        require(owner in tids and owner==team,'OWNER_ROSTER_CONFLICT')
        if k=='blocked-shot':
            reason=d.get('reason');blocker=d.get('blockingPlayerId')
            require(reason in ('blocked','teammate-blocked','other-block'),'UNKNOWN_BLOCK_REASON')
            if reason!='other-block':require(blocker in roster and (roster[blocker]==team)==(reason=='teammate-blocked'),'BLOCKER_ROSTER_CONFLICT')
        require(type(d.get('xCoord'))==int and type(d.get('yCoord'))==int,'MISSING_OFFICIAL_COORD')
        physical=(n,stamp(n,e['timeInPeriod']),tids[team],player,Decimal(d['xCoord']),Decimal(d['yCoord']))
        out[i]=dict(physical=physical,event=CLASS[k],xg=None,period=n,team=tids[team],teams=tuple(source['teams']))
    return out,excluded

def dec(v):return None if v is None else format(v.normalize(),'f')

def match(left,right):
    """IDs, outcome class and xG not used to select pairs.
    Exact unique physical keys first; mutually unique near candidate only as
    suggestion. Any candidate around an exact anchor blocks a near suggestion.
    """
    invalid=[]
    for rows in (left,right):
        bad=set();invalid.append(bad)
        for i,v in rows.items():
            p,t,team,player,x,y=v['physical']
            require(p in (1,2,3,4) and (p-1)*1200<=t<=(p-1)*1200+(1200 if p<=3 else 300),'EVENT_TIME')
            require(team==v['team'] and p==v['period'] and team in v['teams'] and x.is_finite() and y.is_finite(),'EVENT_IDENTITY')
            if player<=0 or abs(x)>100 or abs(y)>50:bad.add(i)
    teams={v['teams'] for v in list(left.values())+list(right.values())}
    require(len(teams)<=1,'CROSS_SOURCE_TEAMS')
    groups=defaultdict(list)
    for j,b in right.items():
        if j not in invalid[1]:groups[b['physical'][:1]+b['physical'][2:4]].append((j,b))
    exact_l=defaultdict(list);exact_r=defaultdict(list);near_l=defaultdict(list);near_r=defaultdict(list)
    for i,a in sorted(left.items()):
        if i in invalid[0]:continue
        p=a['physical']
        for j,b in groups[p[:1]+p[2:4]]:
            q=b['physical']
            dt=abs(p[1]-q[1]);dx=abs(p[4]-q[4]);dy=abs(p[5]-q[5])
            if dt<=2 and dx<=3 and dy<=3:
                near_l[i].append(j);near_r[j].append(i)
                if dt==dx==dy==0:exact_l[i].append(j);exact_r[j].append(i)
    pairs=[];used_l=set();used_r=set()
    def add(i,j,mode):
        a,b=left[i],right[j];p,q=a['physical'],b['physical']
        pairs.append(dict(left=i,right=j,mode=mode,period=p[0],team=p[2],player=p[3],time_before=p[1],time_after=q[1],
          coordinates_before=[dec(p[4]),dec(p[5])],coordinates_after=[dec(q[4]),dec(q[5])],
          left_class=a['event'],right_class=b['event'],class_conflict=a['event']!=b['event'],
          left_xg=dec(a['xg']),right_xg=dec(b['xg']),provider_xg_delta=dec(b['xg']-a['xg']) if a['xg'] is not None and b['xg'] is not None else None,
          corrected_xg=None))
        used_l.add(i);used_r.add(j)
    for i,js in sorted(exact_l.items()):
        if len(js)==1 and len(exact_r[js[0]])==1:add(i,js[0],'EXACT_UNIQUE_PHYSICAL')
    for i,js in sorted(near_l.items()):
        if i not in used_l and len(js)==1 and js[0] not in used_r and len(near_r[js[0]])==1:
            add(i,js[0],'NEAR_UNIQUE_SUGGESTION_ONLY')
    def unresolved(rows,used,near,bad):
        return [dict(id=i,period=v['period'],team=v['team'],event=v['event'],xg=dec(v['xg']),candidates=sorted(near[i]),reason='INVALID_PHYSICAL_IDENTITY' if i in bad else 'AMBIGUOUS_OR_COMPETING' if near[i] else 'NO_PHYSICAL_CANDIDATE') for i,v in sorted(rows.items()) if i not in used]
    ul=unresolved(left,used_l,near_l,invalid[0]);ur=unresolved(right,used_r,near_r,invalid[1])
    require(len(pairs)+len(ul)==len(left) and len(pairs)+len(ur)==len(right),'COVERAGE')
    return dict(pairs=pairs,unmatched_left=ul,unmatched_right=ur)

def summarize(m):
    p=m['pairs']; exact=[x for x in p if x['mode']=='EXACT_UNIQUE_PHYSICAL'];reg=[x for x in exact if x['period']<=3];ot=[x for x in exact if x['period']==4]
    conflicts=[x for x in reg if x['class_conflict']]
    exposure=defaultdict(Decimal)
    for x in conflicts:
        if x['left_xg'] is not None:exposure[x['team']]+=Decimal(x['left_xg'])
    return dict(exact=len(exact),exact_regulation=len(reg),exact_ot=len(ot),renumbered_exact=sum(x['left']!=x['right'] for x in exact),
      near_suggestions=len(p)-len(exact),unmatched_left=len(m['unmatched_left']),unmatched_right=len(m['unmatched_right']),
      regulation_class_conflicts=len(conflicts),ot_class_conflicts=sum(x['class_conflict'] for x in ot),
      regulation_class_conflict_left_xg_exposure={k:dec(v) for k,v in sorted(exposure.items())},
      exact_provider_xg_changes=sum(x['provider_xg_delta'] not in (None,'0') for x in exact),
      corrected_xg=None,status='HOLD_TEST_ONLY',production_approved=False)
