"""Offline receipt and event identity verifier; no production enrollment."""
from inventory import canon,req,sha,when,official,key
import json,pathlib,math,datetime as dt,email.utils,collections,re
P=pathlib.Path
TOL=1e-10
def load(p):return json.loads(p.read_bytes())
LEGACY_RUN="51845171820"
LEGACY_HEAD="18c53b0e1e702cea9f2176980610f41d3df133c0"
SCHEMA="FAST_SOURCE_RECEIPT_V2"
def age_value(age,legacy=False):
    # Explicit absent header, not a fabricated zero. Only the pinned old
    # artifact may decode the jsonlite empty-object representation.
    if age is None or (legacy and type(age) is dict and not age):
        return None
    if type(age) is str:
        req(re.fullmatch(r"[0-9]{1,9}",age) is not None,"invalid Age")
        age=int(age)
    req(type(age) is int and 0<=age<=900,"invalid or stale Age")
    return age
def receipt_mode(r,run,head):
    if r.get("receipt_schema")==SCHEMA:
        return False
    req("receipt_schema" not in r and str(run)==LEGACY_RUN and head==LEGACY_HEAD,"unknown receipt schema")
    return True
def verify_receipt(r, raw, target, legacy=False):
    req(r["url"]==f"https://api-web.nhle.com/v1/gamecenter/{target['id']}/play-by-play" and r["status"]==200,"source URL/status")
    req(len(raw)==r["bytes"] and sha(raw)==r["sha256"],"official receipt hash")
    a,b=when(r["started_at"]),when(r["fetched_at"])
    req(a<=b and b-a<=dt.timedelta(minutes=3),"fetch clock")
    d=r.get("http_date")
    req(isinstance(d,str) and bool(d),"missing server Date")
    h=email.utils.parsedate_to_datetime(d)
    req(h.tzinfo is not None and a-dt.timedelta(minutes=15)<=h<=b+dt.timedelta(seconds=5),"server Date outside window")
    req("http_age" in r,"missing Age field")
    age_value(r["http_age"],legacy)
    req(when(target["start"])<a,"event before start")
    return official(raw,target)

def identity_rows(rows):
    req(all(None not in key(x) for x in rows),"missing event identity")
    req(len({x["event_id"] for x in rows})==len(rows),"duplicate event ID")
    req({x["period"] for x in rows}=={1,2,3},"regulation periods")
    return collections.Counter(key(x) for x in rows)
def compare_events(before,after,fast):
    b,a,f=map(identity_rows,(before,after,fast))
    req({x["event_id"]:key(x) for x in before}=={x["event_id"]:key(x) for x in after},"official event revision")
    req(b==a==f,"event multisets differ")
    unique=len(a)==len(after) and len(f)==len(fast)
    exact_id={x["event_id"]:key(x) for x in after}=={x["event_id"]:key(x) for x in fast}
    req(unique or exact_id,"ambiguous duplicate full event key")
    return "UNIQUE_KEY" if unique else "EXACT_EVENT_ID_KEY"

def validate_fast_identity(rows,t):
    req(bool(rows) and all((x["game_id"]==t["id"] or x["game_id"] is None and x["event_type"]=="CHANGE") and x["home_abbr"]==t["home"] and x["away_abbr"]==t["away"] for x in rows),"fast game identity")
    # No ID imputation. Only CHANGE may be null; every scored attempt must have actual target ID.

def verify_one(dr,t,run,head):
    r=load(dr/"receipt.json");p=load(dr/"report.json")
    req(r["scope"]==p["scope"]=="TEST_ONLY" and r["production_approved"] is p["production_approved"] is False,"scope")
    req(r["target"]==t and r["id"]==p["id"]==t["id"],"target")
    req(str(r["run_id"])==str(run) and r["head_sha"]==head and r["package_version"]=="1.0.0","runner version")
    b1=(dr/"official-before.json").read_bytes();b2=(dr/"official-after.json").read_bytes()
    legacy=receipt_mode(r,run,head)
    o1=verify_receipt(r["before"],b1,t,legacy);o2=verify_receipt(r["after"],b2,t,legacy)
    req(b1==b2,"official raw revision")
    t1=when(r["before"]["fetched_at"]);fs=when(r["fast_started_at"]);fe=when(r["fast_finished_at"]);t2=when(r["after"]["started_at"]);end=when(r["after"]["fetched_at"])
    req(t1<=fs<=fe<=t2<=end and end-t1<=dt.timedelta(minutes=5),"bracket timing")
    raw=(dr/"fast-raw.json").read_bytes();req(sha(raw)==r["fast_raw_sha256"],"fast raw receipt hash")
    allraw=json.loads(raw)
    validate_fast_identity(allraw,t)
    fraw=[]
    for x in allraw:
        if x["period"] in (1,2,3) and x["event_type"] in ("SHOT","MISSED_SHOT","GOAL"):
            req(x["period_type"]=="REGULAR","fast period type")
            fraw.append({"event_id":x["event_id"],"period":x["period"],"event_type":x["event_type"],"team":x["event_team_abbr"],"time":x["period_time"],"player":x["event_player_1_id"],"x":x["x"],"y":x["y"],"xg_original":x["xg"]})
    fast=load(dr/"fast-events.json");official_rows=load(dr/"official-events.json")
    req({x["event_id"]:key(x) for x in o2}=={x["event_id"]:key(x) for x in official_rows} and len(o2)==len(official_rows),"official normalized table")
    req(len(fraw)==len(fast) and len({x["event_id"] for x in fraw})==len(fraw),"fast normalized length")
    fx={x["event_id"]:x for x in fraw}
    for x in fast:
        a=fx[x["event_id"]];req(key(a)==key(x),"fast normalized event")
        v=x["xg_recalculated"];old=a["xg_original"];o=x["xg_original"]
        req(isinstance(v,(int,float)) and math.isfinite(v) and 0<=v<=1,"new xg")
        req((old is None and o is None) or (old is not None and o is not None and abs(old-o)<=TOL and abs(old-v)<=TOL),"existing xg changed")
    mode=compare_events(o1,o2,fast)
    req(p["eligible_event_identity"] and p["official_stable"] and p["exact_event_match"] and p["xg_ok"],"runner HOLD")
    teams=[]
    for tname in sorted((t["home"],t["away"])):
        s=[x for x in fast if x["team"]==tname];q=[x for x in o2 if x["team"]==tname]
        row={"team":tname,"attempts":len(s),"goals":sum(x["event_type"]=="GOAL" for x in s),"xg":math.fsum(x["xg_recalculated"] for x in s)}
        v=next(x for x in p["teams"] if x["team"]==tname)
        req(row["attempts"]==len(q)==v["official_attempts"]==v["fast_attempts"] and row["goals"]==sum(x["event_type"]=="GOAL" for x in q)==v["official_goals"]==v["fast_goals"] and abs(row["xg"]-v["fast_xg"])<1e-10,"team total")
        teams.append(row)
    req(sum(x["attempts"] for x in teams)==len(fast),"team total coverage")
    return {"id":t["id"],"status":"RESEARCH_SOURCE_RECEIPTS_VERIFIED","scope":"TEST_ONLY","mode":mode,"receipt_mode":"PINNED_LEGACY" if legacy else SCHEMA,"receipt_sha256":sha((dr/"receipt.json").read_bytes()),"age_absent_count":sum(age_value(r[k]["http_age"],legacy) is None for k in ("before","after")),"official_pbp_sha256":sha(b2),"fast_raw_sha256":sha(raw),"fast_events_sha256":sha((dr/"fast-events.json").read_bytes()),"official_off_observed_at":r["before"]["fetched_at"],"fast_data_observed_at":r["fast_finished_at"],"bracket_completed_at":r["after"]["fetched_at"],"archived_off_observed_at":t["official_receipt"]["fetched_at"],"published_at":None,"first_provider_publication_known":False,"archived_raw_same":sha(b2)==t["official_receipt"]["sha256"],"teams":teams,"recovered_xg":sum(x["xg_original"] is None for x in fast)}
def audit(root,targets,inventory,run,head):
    env=load(root/"environment-audit.json");os=load(root/"os-verification.json")
    req(env["baseline_match"] and env["observed_match"] and env["packages"]["fastRhockey"]=="1.0.0","environment")
    req(len(os["checks"])==8 and all(x["match"] for x in os["checks"].values()),"OS")
    summary=load(root/"summary.json");req(summary["scope"]=="TEST_ONLY" and summary["production_approved"] is False and str(summary["started_run_id"])==str(run),"summary")
    req(summary["target_sha256"]==sha(targets.read_bytes()),"target digest")
    ts=load(targets)["fixtures"];req([r["id"] for r in summary["results"]]==[t["id"] for t in ts],"attempted target order")
    records=[]
    for t in ts:
        try:records.append(verify_one(root/str(t["id"]),t,run,head))
        except (ValueError,KeyError,FileNotFoundError,TypeError,StopIteration) as e:
            records.append({"id":t["id"],"status":"HOLD","reason":str(e)})
    accepted={x["id"] for x in records if x["status"]=="RESEARCH_SOURCE_RECEIPTS_VERIFIED"}
    rows=load(inventory)["rows"];counts=collections.Counter()
    for row in rows:
        if row["id"] in accepted:counts.update(row["windows"])
    allteams=sorted({t for r in rows for t in r["windows"]})
    return {"scope":"TEST_ONLY","production_approved":False,"real_locks":0,"run":str(run),"head":head,"attempted":len(ts),"verified":len(accepted),"held":len(ts)-len(accepted),"records":records,"coverage_from_current_pilot":{"unique":len(accepted),"of_493":493,"window_observations":sum(counts.values()),"of_960":960,"teams":{t:counts[t] for t in allteams},"full30":sum(counts[t]==30 for t in allteams)},"first_publication_unknown":True,"production_status":"HOLD"}
if __name__=="__main__":
    import sys
    p=pathlib.Path
    a=audit(p(sys.argv[1]),p("targets.json"),p("inventory493.json"),sys.argv[2],sys.argv[3])
    p("pilot-verification.json").write_bytes(canon(a))
    print({k:v for k,v in a.items() if k!="records"})
    print([(x["id"],x["status"],x.get("reason",x.get("mode"))) for x in a["records"]])
