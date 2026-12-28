"""Non-mutating, research-only provenance adapter. Direct captured IDs, never guessed."""
import pathlib,collections,math
from campaign import sha,canon,req
PRIORITY={"SHOT":1,"MISSED_SHOT":1,"BLOCKED_SHOT":1,"HIT":1,"GIVEAWAY":1,"TAKEAWAY":1,"GOAL":2,"STOP":3,"PENALTY":4,"CHANGE":5,"PERIOD_END":6,"GAME_END":7,"FACEOFF":8}
KEYS=("event_type","period","period_type","period_time","event_team_abbr","event_player_1_id","event_goalie_id","secondary_type","x","y","game_id")
ATTEMPTS={"SHOT","MISSED_SHOT","GOAL"}
def as_type(x):return {"shot-on-goal":"SHOT","stoppage":"STOP"}.get(x,x.upper().replace("-","_"))
def sec(p,t):
    m,s=map(int,t.split(":"));req(m>=0 and 0<=s<60,"invalid time");return 1200*(p-1)+60*m+s
def official_order(p):
    period=p["periodDescriptor"]["number"];t=as_type(p["typeDescKey"])
    return (period,sec(period,p["timeInPeriod"]),PRIORITY.get(t,9))
def raw_order(f):
    return (f["period"],sec(f["period"],f["period_time"]),PRIORITY.get(f["event_type"],9))
def is_attempt(f):return f["period"] in (1,2,3) and f["event_type"] in ATTEMPTS
def ask(f):return (f["period"],f["event_type"],f["event_team_abbr"],f["period_time"],f["event_player_1_id"],f["x"],f["y"])
def okey(x,teams):
    d=x["details"];t=x["typeDescKey"]
    return (x["periodDescriptor"]["number"],as_type(t),teams[d["eventOwnerTeamId"]],x["timeInPeriod"],d.get("scoringPlayerId" if t=="goal" else "shootingPlayerId"),d.get("xCoord"),d.get("yCoord"))
def build(official,raw,trace,bindings):
    req(official["gameState"]=="OFF" and official["gameType"]==2,"OFF regular")
    plays=official["plays"];ids=[p["eventId"] for p in plays];sort=[p["sortOrder"] for p in plays]
    req(all(type(x) is int for x in ids+sort) and len(ids)==len(set(ids)) and len(sort)==len(set(sort)) and all(a<b for a,b in zip(sort,sort[1:])),"official ID/order")
    req(all(as_type(x["typeDescKey"])!="CHANGE" for x in plays),"official CHANGE unsupported")
    req(len(raw)==len(trace)>0,"trace length")
    req(all(type(f["event_id"]) is int and f["event_id"]==f["event_idx"]==i for i,f in enumerate(raw)),"fast row index")
    oi={p["eventId"]:p for p in plays};tm={official["homeTeam"]["id"]:official["homeTeam"]["abbrev"],official["awayTeam"]["id"]:official["awayTeam"]["abbrev"]}
    # Independent stable order of raw official source IDs; append archived observed CHANGE rows.
    # No event_id is supplied for any CHANGE; ties between CHANGE rows don't affect official indices.
    schedule=[(official_order(p),p["eventId"]) for p in plays]+[(raw_order(f),None) for f in raw if f["event_type"]=="CHANGE"]
    schedule=sorted(schedule,key=lambda a:a[0])
    req(len(schedule)==len(raw),"independent full schedule size")
    mapping=[];attempts=[]
    for i,(f,c,(order,ev)) in enumerate(zip(raw,trace,schedule)):
        req(c["event_id"]==c["event_idx"]==i and all(c[k]==f[k] for k in KEYS),f"direct trace raw row {i}")
        req(raw_order(f)==order and f["game_seconds"]==order[1],f"independent order {i}")
        if f["event_type"]=="CHANGE":
            req(ev is None and c["eventId"] is None and c["sortOrder"] is None,"invented source ID for shift");continue
        req(ev is not None and c["eventId"]==ev and c["sortOrder"]==oi[ev]["sortOrder"],f"trace official ID/sortOrder row {i}")
        p=oi[ev]
        req(as_type(p["typeDescKey"])==f["event_type"] and p["periodDescriptor"]["number"]==f["period"] and p["timeInPeriod"]==f["period_time"],"official type/time")
        r={"fast_event_idx":i,"official_event_id":ev,"official_sort_order":p["sortOrder"],"event_type":f["event_type"]}
        mapping.append(r)
        if is_attempt(f):
            k=ask(f);req(None not in k and k==okey(p,tm) and p["periodDescriptor"]["periodType"]=="REG","exact attempt ID+key")
            attempts.append(dict(r,full_key=list(k)))
    req(len(mapping)==len(plays) and {r["official_event_id"] for r in mapping}==set(ids),"complete official ID mapping")
    expected={p["eventId"] for p in plays if p["periodDescriptor"]["number"] in (1,2,3) and p["periodDescriptor"]["periodType"]=="REG" and as_type(p["typeDescKey"]) in ATTEMPTS}
    req({x["official_event_id"] for x in attempts}==expected and len(attempts)==len(expected) and {x["full_key"][0] for x in attempts}=={1,2,3},"all regulation attempts")
    return {"schema":"NHL_OFFICIAL_ID_PROVENANCE_V1","scope":"TEST_ONLY_DERIVED_PROVENANCE","production_approved":False,"game_id":official["id"],"bindings":bindings,"raw_unchanged":True,"official_events":len(mapping),"fast_rows":len(raw),"change_rows":len(raw)-len(mapping),"attempt_ids":len(attempts),"mapping":mapping,"attempts":attempts,"identity_mode":"EXACT_OFFICIAL_ID_KEY_DIRECT_TRACE_AND_INDEPENDENT_ORDER"}
def write_exclusive(path,content):
    b=canon(content);path=pathlib.Path(path)
    with path.open("xb") as f:f.write(b)
    req(path.read_bytes()==b,"sidecar readback")
    return sha(b)
