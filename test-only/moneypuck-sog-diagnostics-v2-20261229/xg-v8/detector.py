"""TEST_ONLY source revision detection; no decisions, writes or xG recalculation."""
import csv, io, json, zipfile, hashlib, re
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from email.utils import parsedate_to_datetime
from pathlib import Path
KEYS=('game_id','id','period','time','teamCode','shooterPlayerId','xCord','yCord')
REQ=set(KEYS)|{'season','homeTeamCode','awayTeamCode','shotID','event','xGoal','goal','shotType'}
EVENTS={'SHOT','MISS','GOAL'}
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def iso(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'));require(t.tzinfo is not None,'TIMEZONE_REQUIRED');return t
def temporal(a,b):
    require(iso(a)<iso(b),'NON_INCREASING_SOURCE_TIME')
def checked_bytes(blob,receipt):
    require(re.fullmatch('[a-f0-9]{64}',receipt['sha256']) is not None,'INVALID_SHA')
    require(sha(blob)==receipt['sha256'] and len(blob)==receipt['bytes'],'SOURCE_SHA_OR_SIZE')
    require(receipt['status']==200,'SOURCE_HTTP_STATUS')
    iso(receipt['utc'])
    return blob
def abbr(t):return {'NJ':'NJD','LA':'LAK','SJ':'SJS','TB':'TBL','MON':'MTL'}.get(t,t)
def mp_row(r):
    require(REQ<=r.keys() and all(r[k] not in ('',None) for k in KEYS),'MISSING_IDENTITY')
    season=int(r['season']);raw=int(r['game_id']);gid=raw+season*1000000 if raw<1000000 else raw
    require(str(gid).startswith(str(season)+'02') and len(str(gid))==10,'SEASON_REGULAR_GAME')
    period=int(r['period']);require(period in (1,2,3,4),'NON_REG_OT_PERIOD')
    require(r['event'] in EVENTS and r['goal'] in ('0','0.0','1','1.0'),'INVALID_CLASS')
    require(Decimal(r['goal'])==int(r['event']=='GOAL'),'GOAL_CLASS')
    x=Decimal(r['xGoal']);require(x.is_finite() and 0<=x<=1,'INVALID_XG')
    h,a,t=map(abbr,(r['homeTeamCode'],r['awayTeamCode'],r['teamCode']))
    require(h!=a and t in (h,a),'TEAM_MISMATCH')
    require(r['shotID'] not in ('',None),'MISSING_SHOT_ID')
    identity=(period,int(r['time']),t,int(r['shooterPlayerId']),Decimal(r['xCord']),Decimal(r['yCord']))
    require(all(v.is_finite() for v in identity[-2:]),'NONFINITE_COORDINATE')
    return (gid,int(r['id'])),dict(physical=identity,shotID=r['shotID'],digest=sha(canonical({k:v for k,v in r.items() if k!='shotID'})),xg=x,event=r['event'],team=t,teams=(h,a),period=period)
def mp_version(blob,receipt):
    checked_bytes(blob,receipt);require(re.fullmatch(r'https://peter-tanner\.com/moneypuck/downloads/shots_\d{4}\.zip',receipt['url']) is not None,'MP_SOURCE_URL');data={};games=defaultdict(dict);ids=set();dups=0
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        require(z.testzip() is None and len(z.namelist())==1,'SHOT_ZIP')
        with z.open(z.namelist()[0]) as f:
            reader=csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig'))
            names=reader.fieldnames or [];require(len(names)==len(set(names))==124 and REQ<=set(names),'SCHEMA')
            for raw in reader:
                require(None not in raw and all(v is not None for v in raw.values()),'BAD_CSV_ROW')
                k,v=mp_row(raw);require(str(k[0])[:4]==receipt['url'][-8:-4],'MP_SOURCE_SEASON');require(k not in data,'AMBIGUOUS_GAME_EVENT_ID')
                if v['shotID'] in ids:dups+=1
                ids.add(v['shotID']);data[k]=v;games[k[0]][k[1]]=v
    require(data,'EMPTY_SOURCE')
    return dict(receipt=receipt,rows=data,games=games,fields=names,global_shot_id_repeats=dups)
def aggregate(rows):
    if not rows:return None
    teams={v['teams'] for v in rows.values()};require(len(teams)==1,'MIXED_GAME_TEAMS')
    teams=next(iter(teams));xg=[Decimal(0),Decimal(0)];sog=[0,0];attempts=[0,0];ot_sog=[0,0]
    for v in rows.values():
        idx=teams.index(v['team']);on=int(v['event'] in ('SHOT','GOAL'))
        if v['period']<=3:xg[idx]+=v['xg'];attempts[idx]+=1;sog[idx]+=on
        else:ot_sog[idx]+=on
    return dict(teams=list(teams),regulation_xg=[format(x.normalize(),'f') for x in xg],regulation_attempts=attempts,regulation_sog=sog,ot_sog=ot_sog,full_sog=[a+b for a,b in zip(sog,ot_sog)],rows=len(rows))
def mp_game_delta(a,b):
    counts=Counter();reg=Counter();ot=Counter()
    def inc(cat,p):counts[cat]+=1;(reg if p<=3 else ot)[cat]+=1
    for i in sorted(a.keys()-b.keys()):inc('removed',a[i]['period'])
    for i in sorted(b.keys()-a.keys()):inc('added',b[i]['period'])
    for i in sorted(a.keys()&b.keys()):
        u,v=a[i],b[i]
        if u['physical']!=v['physical'] or u['teams']!=v['teams']:
            inc('identity_conflict',min(u['period'],v['period']));continue
        if u['digest']==v['digest']:
            inc('unchanged' if u['shotID']==v['shotID'] else 'shotid_only',u['period'])
        else:
            inc('row_content_changed',u['period'])
            if u['xg']!=v['xg']:inc('xg_value_changed',u['period'])
            if u['event']!=v['event']:inc('event_class_changed',u['period'])
    oa,ob=aggregate(a),aggregate(b)
    labels=[]
    if not a or not b:labels.append('SOURCE_GAME_MISSING_ON_ONE_SIDE')
    if any(counts[k] for k in ('removed','added','identity_conflict')):labels.append('ROW_COVERAGE_OR_IDENTITY_CHANGE')
    if counts['shotid_only']:labels.append('SHOTID_REASSIGNED_WITH_OTHER_FIELDS_IDENTICAL')
    if counts['row_content_changed']:labels.append('PROVIDER_ROW_CONTENT_CHANGE')
    if reg['xg_value_changed']:labels.append('REGULATION_PROVIDER_XG_VALUE_CHANGED')
    if ot['xg_value_changed']:labels.append('OT_PROVIDER_XG_VALUE_CHANGED')
    if counts['event_class_changed']:labels.append('PROVIDER_EVENT_CLASS_CHANGED')
    if not labels:labels=['NO_OBSERVED_MP_ROW_CHANGE']
    return dict(counts=dict(counts),regulation_counts=dict(reg),ot_counts=dict(ot),before=oa,after=ob,labels=labels,corrected_xg=None)
def mp_delta(old,new):
    temporal(old['receipt']['utc'],new['receipt']['utc']);require(old['receipt']['url']==new['receipt']['url'],'MP_SOURCE_CHANGE');require(old['fields']==new['fields'],'SCHEMA_CHANGE')
    return {i:mp_game_delta(old['games'].get(i,{}),new['games'].get(i,{})) for i in sorted(old['games'].keys()|new['games'].keys())}
def nhl_payload(blob,receipt):
    checked_bytes(blob,receipt);p=json.loads(blob);gid=receipt['game'];kind=receipt['kind'];require(kind in ('landing','play-by-play') and receipt['url']==f'https://api-web.nhle.com/v1/gamecenter/{gid}/{kind}','NHL_SOURCE_URL')
    require(p['id']==gid and p['gameType']==2 and p['gameState']=='OFF' and p['periodDescriptor']['periodType'] in ('REG','OT','SO'),'NHL_GAME_STATE')
    h,a=p['homeTeam'],p['awayTeam'];teams=[abbr(h['abbrev']),abbr(a['abbrev'])]
    sog=[h['sog'],a['sog']];require(teams[0]!=teams[1] and all(type(x)==int and x>=0 for x in sog),'NHL_SOG_TEAMS')
    return dict(game=gid,teams=teams,sog=sog,period_type=p['periodDescriptor']['periodType'],receipt=receipt,payload=p)
def official_delta(a,b):
    temporal(a['receipt']['utc'],b['receipt']['utc'])
    require(a['game']==b['game'] and a['teams']==b['teams'] and a['receipt']['kind']==b['receipt']['kind'],'NHL_ID_KIND_CHANGE')
    return dict(before=a['sog'],after=b['sog'],sog_changed=a['sog']!=b['sog'],raw_hash_changed=a['receipt']['sha256']!=b['receipt']['sha256'],semantic_payload_changed=a['payload']!=b['payload'])
def official_transition(a,b):
    require(a['game']==b['game'] and a['teams']==b['teams'],'HISTORY_IDENTITY')
    temporal(a['utc'],b['utc'])
    require(all(type(x)==int and x>=0 for x in a['sog']+b['sog']),'HISTORY_SOG')
    return a['sog']!=b['sog']
def decision(mp,nhl,prior_gate=False,historical=False,endpoint_conflict=False):
    # Diagnostic labels only; never grant acceptance or claim recalculation.
    labels=[] if mp is None else list(mp['labels'])
    if mp is None:labels.append('RAW_MP_REVISION_UNAVAILABLE')
    if nhl is None:labels.append('NHL_REVISION_UNAVAILABLE')
    elif nhl:labels.append('OFFICIAL_SOG_REVISION_OBSERVED')
    else:labels.append('NO_OFFICIAL_SOG_REVISION_IN_COMPARED_VERSIONS')
    if prior_gate:labels.append('HISTORICAL_SOG_GATE_TRANSITION_EVIDENCED')
    if historical:labels.append('HISTORICAL_AGGREGATE_EVIDENCE_NOT_RAW_ROW_PROOF')
    if endpoint_conflict:labels.append('OFFICIAL_ENDPOINT_DISAGREEMENT')
    return dict(labels=labels,status='HOLD_TEST_ONLY',corrected_xg=None,production_approved=False)
