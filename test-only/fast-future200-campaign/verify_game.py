"""Independent, fail-closed source receipt and direct-ID sidecar verifier."""
import pathlib,json,sys,datetime as dt,email.utils,math,urllib.parse,os
from campaign import canon,req,sha,manifest,PIN
from sidecar import build,write_exclusive
P=pathlib.Path
HERE=P(__file__).resolve().parent
SIBLING=HERE.parent/"fast-future200-source"
if not SIBLING.exists():SIBLING=HERE.parent/"fast_future200_stage6"
sys.path.insert(0,str(SIBLING))
from verify_snapshot import compare_events,verify_receipt,validate_fast_identity,age_value,when,key,official
TOL=1e-10
SCHEMA="FAST_SOURCE_RECEIPT_V3_DIRECT_TRACE"
def read(p):return json.loads(p.read_bytes())
def valid_url(actual,expected):
    req(isinstance(actual,str),"response URL missing")
    a,b=urllib.parse.urlsplit(actual),urllib.parse.urlsplit(expected)
    req((a.scheme,a.hostname,a.port,a.path,a.fragment,a.username,a.password)==(b.scheme,b.hostname,b.port,b.path,b.fragment,b.username,b.password) and urllib.parse.parse_qsl(a.query)==urllib.parse.parse_qsl(b.query),"response final URL")
def common(r,raw,url):
    req(r["url"]==url and r["status"]==200,"HTTP source status/URL")
    valid_url(r["response_url"],url)
    req(len(raw)==r["bytes"] and sha(raw)==r["sha256"],"HTTP raw hash")
    a,b=when(r["started_at"]),when(r["fetched_at"])
    req(a<=b and b-a<=dt.timedelta(minutes=3),"HTTP fetch clock")
    d=r.get("http_date");req(isinstance(d,str) and bool(d),"missing server Date")
    h=email.utils.parsedate_to_datetime(d)
    req(h.tzinfo is not None and a-dt.timedelta(minutes=15)<=h<=b+dt.timedelta(seconds=5),"server Date outside window")
    req("http_age" in r,"missing Age field");age_value(r["http_age"],False)
    return a,b
def verify(dr,scope_run=None,scope_head=None):
    r=read(dr/"receipt.json");t=read(dr/"target.json");g=t["id"]
    m=manifest();req(m["targets"].get(str(g))==t,"target changed")
    req(g not in m["pilot_ids"],"pilot ID rerun")
    req(r["receipt_schema"]==SCHEMA and r["scope"]=="TEST_ONLY" and r["production_approved"] is False and r["id"]==g and r["target"]==t,"receipt scope/target")
    run=scope_run or os.environ["GITHUB_RUN_ID"];head=scope_head or os.environ["GITHUB_SHA"]
    req(str(r["run_id"])==str(run) and r["head_sha"]==head and str(r["run_attempt"])=="1" and r["package_version"]=="1.0.0","runner version")
    req(r["first_provider_publication_known"] is False and "published_at" in r and r["published_at"] is None,"invented publication time")
    base=f"https://api-web.nhle.com/v1/gamecenter/{g}/play-by-play";shift=f"https://api.nhle.com/stats/rest/en/shiftcharts?cayenneExp=gameId={g}"
    bs={};times={}
    for name,rkey,url in [("official-before","before",base),("fast-pbp-source","fast_pbp",base),("fast-shift-source","fast_shift",shift),("official-after","after",base)]:
        raw=(dr/(name+".json")).read_bytes();rec=read(dr/(name+"-http.json"))
        req(rec==r[rkey],"individual HTTP receipt differs")
        times[name]=common(rec,raw,url);bs[name]=raw
    before=bs["official-before"];after=bs["official-after"]
    req(before==bs["fast-pbp-source"]==after,"bracket raw identity revision")
    req(sha(before)==t["official_receipt"]["sha256"],"archived official source revised, review separately")
    o1=verify_receipt(r["before"],before,t,False);o2=verify_receipt(r["after"],after,t,False)
    a0,b0=times["official-before"];a1,b1=times["fast-pbp-source"];a2,b2=times["fast-shift-source"];a3,b3=times["official-after"]
    fs,fe=when(r["fast_started_at"]),when(r["fast_finished_at"])
    req(a0<=b0<=fs<=a1<=b1<=a2<=b2<=fe<=a3<=b3 and b3-b0<=dt.timedelta(minutes=5),"bracket ordering")
    off=json.loads(before);ss=json.loads(bs["fast-shift-source"])
    teamids={off["homeTeam"]["id"],off["awayTeam"]["id"]}
    req(isinstance(ss.get("data"),list) and len(ss["data"])>0 and all(x.get("gameId")==g and x.get("teamId") in teamids for x in ss["data"]),"shift source identity")
    rawbytes=(dr/"fast-raw.json").read_bytes();tracebytes=(dr/"direct-lineage.json").read_bytes()
    req(sha(rawbytes)==r["fast_raw_sha256"] and sha(tracebytes)==r["direct_lineage_sha256"],"fast trace receipt hashes")
    raw=json.loads(rawbytes);trace=json.loads(tracebytes);validate_fast_identity(raw,t)
    req(any(x["event_type"]=="CHANGE" for x in raw),"shift integration missing")
    bindings={"manifest_sha256":PIN,"receipt_sha256":sha((dr/"receipt.json").read_bytes()),"official_before_sha256":sha(before),"official_after_sha256":sha(after),"fast_pbp_source_sha256":sha(bs["fast-pbp-source"]),"fast_shift_source_sha256":sha(bs["fast-shift-source"]),"fast_raw_sha256":sha(rawbytes),"direct_trace_sha256":sha(tracebytes),"run_id":str(run),"head_sha":head}
    side=build(off,raw,trace,bindings)
    mapping={a["fast_event_idx"]:a["official_event_id"] for a in side["attempts"]}
    normalized=read(dr/"fast-events.json")
    req(len(normalized)==len(mapping) and {x["event_id"] for x in normalized}==set(mapping),"normalized attempt coverage")
    by={x["event_id"]:x for x in raw};derived=[]
    for n in normalized:
        f=by[n["event_id"]]
        fk=(f["period"],f["event_type"],f["event_team_abbr"],f["period_time"],f["event_player_1_id"],f["x"],f["y"])
        req(key(n)==fk,"normalized fast key")
        v=n["xg_recalculated"];old=f["xg"];o=n["xg_original"]
        req(type(v) in (float,int) and math.isfinite(v) and 0<=v<=1,"new xg")
        req((old is None and o is None) or (old is not None and type(o) in (int,float) and abs(old-o)<=TOL and abs(old-v)<=TOL),"existing xg changed")
        derived.append(dict(n,event_id=mapping[n["event_id"]]))
    # No relaxation: original full-key + exact official-ID comparison on separate copy.
    mode=compare_events(o1,o2,derived)
    req({x["event_id"]:key(x) for x in derived}=={x["event_id"]:key(x) for x in o2},"exact ID/full key regardless uniqueness")
    teams=[]
    for tname in sorted((t["home"],t["away"])):
        x=[n for n in normalized if n["team"]==tname];q=[v for v in o2 if v["team"]==tname]
        goals=sum(v["event_type"]=="GOAL" for v in x)
        req(len(x)==len(q)==t["official_totals"][tname]["attempts"] and goals==sum(v["event_type"]=="GOAL" for v in q)==t["official_totals"][tname]["goals"],"archive team totals differ")
        teams.append({"team":tname,"attempts":len(x),"goals":goals,"xg":math.fsum(v["xg_recalculated"] for v in x)})
    req(sum(x["attempts"] for x in teams)==len(normalized),"team coverage")
    out={"status":"RESEARCH_SOURCE_SNAPSHOT_VERIFIED","scope":"TEST_ONLY","production_approved":False,"real_locks":0,"id":g,"run_id":str(run),"head_sha":head,"sidecar_sha256":sha(canon(side)),"receipt_sha256":bindings["receipt_sha256"],"fast_events_sha256":sha((dr/"fast-events.json").read_bytes()),"identity_mode":mode,"exact_official_id_provenance":True,"official_events":side["official_events"],"attempts":side["attempt_ids"],"change_rows":side["change_rows"],"recovered_xg":sum(x["xg_original"] is None for x in normalized),"teams":teams,"windows":t["windows"],"first_provider_publication_known":False,"published_at":None,"observed_at":r["fast_finished_at"]}
    return side,out
if __name__=="__main__":
    dr=P(sys.argv[1])
    try:
        side,out=verify(dr)
        write_exclusive(dr/"official-id-provenance.json",side)
        write_exclusive(dr/"snapshot-verification.json",out)
        print("VERIFIED_RESEARCH",out["id"],out["official_events"],out["attempts"],out["change_rows"])
    except Exception as e:
        print("HOLD",dr.name,type(e).__name__,str(e),file=sys.stderr)
        if not (dr/"verification-error.json").exists():write_exclusive(dr/"verification-error.json",{"status":"HOLD","scope":"TEST_ONLY","production_approved":False,"reason":str(e)})
        sys.exit(2)
