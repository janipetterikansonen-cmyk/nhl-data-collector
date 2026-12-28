"""Diagnostic only: strict identity gate is never bypassed."""
import collections,json,math,pathlib,sys
from inventory import canon,req,sha,key,official
from verify_snapshot import load,verify_receipt,receipt_mode,validate_fast_identity,LEGACY_RUN,LEGACY_HEAD,TOL

def increasing(values):
    return all(type(x) is int for x in values) and len(values)==len(set(values)) and all(a<b for a,b in zip(values,values[1:]))
def sequence(official_rows,official_plays,fast_rows,fast_raw):
    req(increasing([x["sortOrder"] for x in official_plays]),"official order invalid")
    req(increasing([x["event_idx"] for x in fast_raw]),"fast order invalid")
    req(len({x["eventId"] for x in official_plays})==len(official_plays),"official duplicate ID")
    req(len({x["event_id"] for x in fast_raw})==len(fast_raw),"fast duplicate ID")
    req([x["event_id"] for x in official_rows]==[x["eventId"] for x in official_plays],"official normalized ID order")
    req([x["event_id"] for x in fast_rows]==[x["event_id"] for x in fast_raw],"fast normalized ID order")
    oks=[key(x) for x in official_rows]; fks=[key(x) for x in fast_rows]
    req(oks==fks,"ordered full keys differ")
    counts=collections.Counter(oks);pairs=[]
    for k,n in counts.items():
        if n==1:continue
        pos=[i for i,x in enumerate(oks) if x==k]
        req(n==2 and pos[1]==pos[0]+1 and pos[0]>0 and pos[1]<len(oks)-1,"nonconsecutive collision or no anchors")
        req(counts[oks[pos[0]-1]]==counts[oks[pos[1]+1]]==1,"ambiguous anchors")
        i,j=pos
        a,b=[official_plays[x] for x in pos]; c,d=[fast_raw[x] for x in pos]
        req(a["typeDescKey"]==b["typeDescKey"]=="shot-on-goal","collision not two SOG")
        req(b["sortOrder"]==a["sortOrder"]+1 and d["event_idx"]==c["event_idx"]+1,"not consecutive source order")
        det1,det2=a["details"],b["details"]
        changes=[det2[n]-det1[n] for n in ("homeSOG","awaySOG")]
        req(sorted(changes)==[0,1],"SOG counter invalid")
        req(changes==([1,0] if c["event_team_type"]=="home" else [0,1]),"SOG side mismatch")
        mapped=[]
        for idx in pos:
            o=official_plays[idx];f=fast_raw[idx];fr=fast_rows[idx];det=o["details"]
            req(det["goalieInNetId"]==f["event_goalie_id"] and det["shotType"]==f["secondary_type"],"secondary shot identity")
            v=fr["xg_recalculated"]
            req(type(v) in (float,int) and math.isfinite(v) and 0<=v<=1,"bad xG")
            req(f["xg"] is not None and abs(v-f["xg"])<=TOL and abs(fr["xg_original"]-f["xg"])<=TOL,"xg mismatch")
            mapped.append({"official_event_id":o["eventId"],"official_sort_order":o["sortOrder"],"fast_event_id":f["event_id"],"fast_event_idx":f["event_idx"],"homeSOG":det["homeSOG"],"awaySOG":det["awaySOG"],"goalie_id":det["goalieInNetId"],"shot_type":det["shotType"],"xg":v})
        pairs.append({"key":k,"previous_unique_key":oks[i-1],"next_unique_key":oks[j+1],"candidate_mapping":mapped,"sum_xg":math.fsum(x["xg"] for x in mapped),"assignment_invariant_team_sum":True})
    return pairs
def live_game(dr,t):
    b1=(dr/"official-before.json").read_bytes();b2=(dr/"official-after.json").read_bytes()
    req(b1==b2,"official source revised")
    r=load(dr/"receipt.json");req(str(r["run_id"])==LEGACY_RUN and r["head_sha"]==LEGACY_HEAD,"wrong run")
    req(r["target"]==t and r["scope"]=="TEST_ONLY" and r["production_approved"] is False,"target scope")
    o=verify_receipt(r["before"],b1,t,receipt_mode(r,LEGACY_RUN,LEGACY_HEAD))
    verify_receipt(r["after"],b2,t,True)
    req(o==load(dr/"official-events.json"),"official normalized identity")
    op=[x for x in json.loads(b2)["plays"] if x["periodDescriptor"]["number"] in (1,2,3) and x["periodDescriptor"]["periodType"]=="REG" and x["typeDescKey"] in ("shot-on-goal","missed-shot","goal")]
    raw=(dr/"fast-raw.json").read_bytes();req(sha(raw)==r["fast_raw_sha256"],"fast raw hash")
    fraw=json.loads(raw);validate_fast_identity(fraw,t)
    fraw=[x for x in fraw if x["period"] in (1,2,3) and x["event_type"] in ("SHOT","MISSED_SHOT","GOAL")]
    f=load(dr/"fast-events.json")
    keys=[(x["period"],x["event_type"],x["event_team_abbr"],x["period_time"],x["event_player_1_id"],x["x"],x["y"]) for x in fraw]
    req(keys==[key(x) for x in f],"fast normalized raw identity")
    pairs=sequence(o,op,f,fraw)
    return {"id":t["id"],"regulation_attempts":len(f),"ordered_full_keys_equal":True,"official_raw_sha256":sha(b2),"fast_raw_sha256":sha(raw),"receipt_sha256":sha((dr/"receipt.json").read_bytes()),"collisions":pairs,"strict_status":"HOLD" if pairs else "UNIQUE_KEY","candidate_only":True}
def audit(root,targets):
    rows=[live_game(root/str(t["id"]),t) for t in load(targets)["fixtures"]]
    return {"scope":"TEST_ONLY_DIAGNOSTIC","production_approved":False,"policy_changed":False,"real_locks":0,"ordered_match_games":len(rows),"collision_ids":[x["id"] for x in rows if x["collisions"]],"direct_official_id_lineage_proven":False,"games":rows}
if __name__=="__main__":
    p=pathlib.Path
    a=audit(p(sys.argv[1]),p("targets.json"))
    p("collision-audit.json").write_bytes(canon(a))
    print("ordered match",a["ordered_match_games"],"strict HOLD",a["collision_ids"])
    for g in a["games"]:
        if g["collisions"]:print(g["id"],g["collisions"])
