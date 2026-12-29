"""OFFLINE TEST_ONLY. Evidence labels only; never returns an accepted game or corrected xG."""
from collections import defaultdict, Counter
import math
from decimal import Decimal
from baseline import team

def require(ok,msg):
    if not ok: raise ValueError(msg)
def integer(x):
    v=float(x)
    require(math.isfinite(v) and v.is_integer(),"BAD_INTEGER")
    return int(v)
def key(e):
    return tuple(e[k] for k in ("period","time","team","player","x","y"))
def identity(e):
    return tuple(e[k] for k in ("period","team","player","x","y","event"))
def valid(e):
    require(all(e.get(k) is not None for k in ("uid","order","period","time","team","player","jersey","x","y","event")),"MISSING_EVENT_FIELD")
    require(e["period"] in (1,2,3) and (e["period"]-1)*1200<=e["time"]<=e["period"]*1200,"BAD_PERIOD_TIME")
    require(e["event"] in ("SHOT","MISS","GOAL","BLOCK"),"BAD_EVENT")
    require(e["player"]>0 and e["team"] and abs(e["x"])<=100 and abs(e["y"])<=50,"BAD_IDENTITY")
def parse_mp(rows):
    out=[]
    for r in rows:
        p=integer(r["period"])
        if p>3:continue
        e=dict(uid=r["shotID"],order=integer(r["id"]),period=p,time=integer(r["time"]),team=team(r["teamCode"]),
               player=integer(r["shooterPlayerId"]),jersey=integer(r["playerNumThatDidEvent"]),
               x=integer(r["xCord"]),y=integer(r["yCord"]),event=r["event"],xg=Decimal(r["xGoal"]),
               shot_type=r["shotType"],empty_net=r["shotOnEmptyNet"])
        valid(e)
        require(e["event"]!="BLOCK" and e["xg"].is_finite() and 0<=e["xg"]<=1 and integer(r["goal"])==int(e["event"]=="GOAL"),"BAD_MP_EVENT")
        out.append(e)
    check_unique(out)
    return out
def parse_nhl(j,gid,coverage=None):
    require(j["id"]==gid and j["gameType"]==2 and j["gameState"] in ("OFF","FINAL"),"BAD_NHL_GAME")
    ts={j[x]["id"]:team(j[x]["abbrev"]) for x in ("homeTeam","awayTeam")}
    roster={r["playerId"]:r for r in j["rosterSpots"]}
    out=[]
    skipped_blocks=0
    reg_blocks=0
    for r in j["plays"]:
        p=r["periodDescriptor"]["number"]
        typ=r["typeDescKey"]
        if p>3 or typ not in ("shot-on-goal","missed-shot","goal","blocked-shot"):continue
        if typ=="blocked-shot":reg_blocks+=1
        d=r["details"];mm,ss=map(int,r["timeInPeriod"].split(":"))
        require(0<=ss<60 and 0<=mm<=20,"BAD_NHL_CLOCK")
        player=d.get("shootingPlayerId",d.get("scoringPlayerId"))
        if player is None and typ=="blocked-shot":
            # Official payload without shooting actor is not safe for a pairing.
            skipped_blocks+=1
            continue
        ro=roster[player]
        owner=ts[d["eventOwnerTeamId"]]
        shooting=ts[ro["teamId"]] if typ=="blocked-shot" else owner
        # Some unrelated BLOCK events have missing coordinates. They cannot establish an identity.
        if typ=="blocked-shot" and (d.get("xCoord") is None or d.get("yCoord") is None):
            skipped_blocks+=1
            continue
        e=dict(uid=r["eventId"],order=r["sortOrder"],period=p,time=(p-1)*1200+mm*60+ss,
               team=shooting,player=player,jersey=ro["sweaterNumber"],x=d.get("xCoord"),y=d.get("yCoord"),
               event={"shot-on-goal":"SHOT","missed-shot":"MISS","goal":"GOAL","blocked-shot":"BLOCK"}[typ],
               shot_type=d.get("shotType"),owner=owner)
        valid(e);out.append(e)
    check_unique(out)
    if coverage is not None:coverage.update(reg_block_rows=reg_blocks,unusable_block_rows=skipped_blocks)
    return out
def check_unique(xs):
    require(len({e["uid"] for e in xs})==len(xs),"DUPLICATE_ID")
    require(len({e["order"] for e in xs})==len(xs),"DUPLICATE_SEQUENCE")
def exact(m,n):
    ma,na=defaultdict(list),defaultdict(list)
    for e in m:ma[key(e)].append(e)
    for e in n:na[key(e)].append(e)
    pairs=[];amb=[]
    for k in sorted(ma.keys()&na.keys()):
        if len(ma[k])==len(na[k])==1:pairs.append((ma[k][0],na[k][0]))
        else:amb.append((ma[k],na[k]))
    ml={a["uid"] for a,b in pairs};nl={b["uid"] for a,b in pairs}
    mo=[e for e in m if e["uid"] not in ml];no=[e for e in n if e["uid"] not in nl]
    return pairs,mo,no,amb
def anchor_context(a,b,pairs):
    # Only unique, class-identical exact links are anchors. Respect actual event ordering.
    links=[(i,x,y) for i,(x,y) in enumerate(pairs) if x["event"]==y["event"] and x["period"]==a["period"]]
    def bounds(e,j):
        other=[(p[j]["order"],p[0]) for p in links]
        before=[v for v in other if v[0]<e["order"]]
        after=[v for v in other if v[0]>e["order"]]
        return (max(before)[1] if before else None,min(after)[1] if after else None)
    a0,b0=bounds(a,1),bounds(b,2)
    same=a0==b0
    def ids(bounds):
        return [None if i is None else {"mp_shot_id":pairs[i][0]["uid"],"nhl_event_id":pairs[i][1]["uid"]} for i in bounds]
    return {"mp_bracketing_links":ids(a0),"nhl_bracketing_links":ids(b0),"same_bracket":same,
            "two_sided":same and all(x is not None for x in a0)}
def predicate(rule,a,b,window=10):
    if a["period"]!=b["period"] or a["team"]!=b["team"]:return False
    if rule=="BLOCK":
        return b["event"]=="BLOCK" and a["event"]!="GOAL" and a["player"]==b["player"] and a["time"]==b["time"]
    if a["event"]!=b["event"] or a["event"]=="GOAL":return False
    if rule=="TIME":return identity(a)==identity(b) and 0<abs(a["time"]-b["time"])<=window
    if rule=="SHOOTER":return a["time"]==b["time"] and a["x"]==b["x"] and a["y"]==b["y"] and a["player"]!=b["player"]
    if rule=="COORDINATE":return a["time"]==b["time"] and a["player"]==b["player"] and (a["x"],a["y"])!=(b["x"],b["y"])
    raise ValueError("BAD_RULE")
def old_sig(row):
    # Archived HTML/MP comparison tracks jersey, not the full player/coordinate identity.
    return (row[1],row[2],row[3],row[4],row[5])
def sig(e):return (e["period"],e["time"],e["team"],e["jersey"],e["event"])
def historic(old,a,b=None):
    if old is None:return "UNAVAILABLE"
    if b is not None:
        exact=[p for p in old["classification_diffs"] if old_sig(p[0])==sig(a) and old_sig(p[1])==sig(b)]
        if len(exact)==1:return "PRIOR_CLASS_CONFLICT_RECORDED"
    ma=[];na=[];amb=False
    for _,m,n in old["unmatched"]:
        ma+=m;na+=n
    for _,m,n in old["ambiguous"]:
        if any(old_sig(x)==sig(a) for x in m) or (b and any(old_sig(x)==sig(b) for x in n)):amb=True
    if amb:return "PRIOR_AMBIGUOUS_KEY"
    if sum(old_sig(x)==sig(a) for x in ma)==1 and (b is None or sum(old_sig(x)==sig(b) for x in na)==1):
        return "PRIOR_UNMATCHED_SIGNATURE_RECORDED"
    return "NOT_CORROBORATED"
def export(e):
    return {k:str(v) if isinstance(v,Decimal) else v for k,v in e.items()}
def resolve(m,n,old=None):
    check_unique(m);check_unique(n)
    shots=[e for e in n if e["event"]!="BLOCK"]
    blocks=[e for e in n if e["event"]=="BLOCK"]
    pairs,mo,no,amb=exact(m,shots)
    cls=[{"mp":export(a),"nhl":export(b),"prior":historic(old,a,b),"status":"EXACT_IDENTITY_CLASS_CONFLICT_HOLD"} for a,b in pairs if a["event"]!=b["event"]]
    mo_ids={e["uid"] for e in mo};no_ids={e["uid"] for e in no}
    candidates=[]
    # Enumerate on the full population, not just unmatched events: no stealing existing matches.
    for rule in ("TIME","SHOOTER","COORDINATE","BLOCK"):
        pool=blocks if rule=="BLOCK" else shots
        edges=[(a,b) for a in m for b in pool if predicate(rule,a,b)]
        left=Counter(a["uid"] for a,b in edges);right=Counter(b["uid"] for a,b in edges)
        for a,b in edges:
            if a["uid"] not in mo_ids or (rule!="BLOCK" and b["uid"] not in no_ids):continue
            ctx=anchor_context(a,b,pairs)
            unique=left[a["uid"]]==right[b["uid"]]==1
            near=abs(a["time"]-b["time"])
            status="HOLD_CONTEXT_CANDIDATE"
            if not unique:status="HOLD_COMPETING_EVENT"
            elif not ctx["two_sided"]:status="HOLD_UNCONFIRMED_CONTEXT"
            elif rule=="TIME" and near>1:status="HOLD_EXTENDED_TIME_SENSITIVITY"
            elif rule=="BLOCK":status="HOLD_BLOCK_CLASSIFICATION"
            elif rule=="SHOOTER":status="HOLD_SHOOTER_IDENTITY"
            elif rule=="COORDINATE":status="HOLD_COORDINATE_CHANGE"
            candidates.append({"rule":rule,"mp":export(a),"nhl":export(b),"reciprocal_unique_full_population":unique,
                "mp_competitors":left[a["uid"]],"nhl_competitors":right[b["uid"]],"seconds":near,
                "context":ctx,"prior":historic(old,a,b if rule!="BLOCK" else None),"status":status,
                "accepted":False,"xg_correction":None})
    # Multiple rules/candidates touching one event are not multiple observations.
    touched_m=Counter(x["mp"]["uid"] for x in candidates);touched_n=Counter(x["nhl"]["uid"] for x in candidates)
    for c in candidates:
        if touched_m[c["mp"]["uid"]]>1 or touched_n[c["nhl"]["uid"]]>1:
            c["status"]="HOLD_OVERLAPPING_HYPOTHESES"
    # Counterfactual SOG accounting, NOT a source edit or xG estimate.
    # Only the exact-pair class differences enter this arithmetic. All unmatched rows remain.
    teams=sorted({e["team"] for e in m+shots})
    is_sog=lambda e:int(e["event"] in ("SHOT","GOAL"))
    mp_sog={t:sum(is_sog(e) for e in m if e["team"]==t) for t in teams}
    nhl_sog={t:sum(is_sog(e) for e in shots if e["team"]==t) for t in teams}
    class_delta={t:sum(is_sog(b)-is_sog(a) for a,b in pairs if a["team"]==t) for t in teams}
    hypothetical={t:mp_sog[t]+class_delta[t] for t in teams}
    remaining={t:nhl_sog[t]-hypothetical[t] for t in teams}
    unmatched_delta={t:sum(is_sog(e) for e in no if e["team"]==t)-sum(is_sog(e) for e in mo if e["team"]==t) for t in teams}
    require(remaining==unmatched_delta,"SOG_ACCOUNTING_DRIFT")
    class_only=bool(cls) and not mo and not no and not amb
    # All unresolved events remain unresolved, regardless of candidate evidence.
    risk=sum((a["xg"] for a,b in pairs if a["event"]!=b["event"]),Decimal(0))+sum((e["xg"] for e in mo),Decimal(0))
    return {"exact_pairs":len(pairs),"same_class":len(pairs)-len(cls),"class_conflicts":cls,
            "mp_only":[export(e) for e in mo],"nhl_only":[export(e) for e in no],
            "ambiguous_groups":len(amb),"candidates":candidates,"original_mp_risk_xg":str(risk),
            "candidate_mp_xg_mass":str(sum((e["xg"] for e in mo if e["uid"] in touched_m),Decimal(0))),
            "unpaired_mp_without_candidate":len(mo_ids-set(touched_m)),
            "unpaired_nhl_without_candidate":len(no_ids-set(touched_n)),
            "sog_accounting":{"reg_mp":mp_sog,"reg_nhl_pbp":nhl_sog,"exact_class_delta":class_delta,
                "hypothetical_reg_mp_after_class_only":hypothetical,"residual":remaining,
                "class_only_explains_all_event_differences":class_only,"count_equal_not_event_proof":all(v==0 for v in remaining.values()) and bool(mo or no or amb)},
            "production_approved":False,"xg_correction":None,"nhl_only_xg":None}
