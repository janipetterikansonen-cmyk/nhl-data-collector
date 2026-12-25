"""Read-only NHL schedule source receipt adapter, TEST_ONLY.
No odds, no forecasts, no production writes. Replay checks the exact archived bytes."""
import argparse, collections, datetime as dt, email.utils, hashlib, json, pathlib, time, urllib.request
UTC=dt.timezone.utc
TEAMS="ANA BOS BUF CAR CBJ CGY CHI COL DAL DET EDM FLA LAK MIN MTL NJD NSH NYI NYR OTT PHI PIT SEA SJS STL TBL TOR UTA VAN VGK WPG WSH".split()
SEASON=20262027
CACHE_SHA="e64e67d9497f26aaf936ad297a8065e153f1ea80e4b44ad45870169be443aa8f"
def sha(b):return hashlib.sha256(b).hexdigest()
def now():return dt.datetime.now(UTC)
def instant(s):
 t=dt.datetime.fromisoformat(s.replace("Z","+00:00"))
 if t.tzinfo is None:raise ValueError("naive time")
 return t.astimezone(UTC)
def require(x,m):
 if not x:raise ValueError(m)
def url(t):return f"https://api-web.nhle.com/v1/club-schedule-season/{t}/{SEASON}"
def collect(root):
 root.mkdir(parents=True,exist_ok=False)
 cutoff=now();receipts=[]
 for t in TEAMS:
  started=now()
  req=urllib.request.Request(url(t),headers={"User-Agent":"FastFuture200-ResearchAudit/1","Accept":"application/json","Cache-Control":"no-cache"})
  with urllib.request.urlopen(req,timeout=45) as r:
   b=r.read();header=r.headers.get("Date");status=r.status;age=r.headers.get("Age")
   require(r.geturl()==url(t) and status==200,"unexpected NHL response")
  ended=now();(root/f"{t}.json").write_bytes(b)
  server=email.utils.parsedate_to_datetime(header).astimezone(UTC) if header else None
  receipts.append({"team":t,"url":url(t),"status":status,"bytes":len(b),"sha256":sha(b),"fetch_started_at":started.isoformat(),"fetched_at":ended.isoformat(),"http_date":header,"server_utc":server.isoformat() if server else None,"http_age":age})
  time.sleep(1)
 (root/"receipts.json").write_text(json.dumps({"scope":"TEST_ONLY","cutoff":cutoff.isoformat(),"collection_finished":now().isoformat(),"receipts":receipts},sort_keys=True,indent=2)+"\n")
def audit(root,cachepath):
 raw=cachepath.read_bytes();require(sha(raw)==CACHE_SHA,"pinned cache")
 cache=json.loads(raw);require(cache["production_approved"] is False,"cache scope")
 windows={t["team"]:t["ids"] for t in cache["teams"]};require(set(windows)==set(TEAMS),"cache teams")
 rec=json.loads((root/"receipts.json").read_text());require(rec["scope"]=="TEST_ONLY","scope")
 cutoff=instant(rec["cutoff"]);finished=instant(rec["collection_finished"]);require(cutoff<=finished and finished-cutoff<=dt.timedelta(minutes=15),"snapshot too slow")
 require([r["team"] for r in rec["receipts"]]==TEAMS,"missing/duplicate receipts")
 by_id=collections.defaultdict(list);counts={};latest={};holds=[];clock_issues=[]
 for rr in rec["receipts"]:
  t=rr["team"];b=(root/f"{t}.json").read_bytes()
  require(rr["url"]==url(t) and rr["status"]==200 and len(b)==rr["bytes"] and sha(b)==rr["sha256"],"receipt mismatch")
  a,z=instant(rr["fetch_started_at"]),instant(rr["fetched_at"]);require(cutoff<=a<=z<=finished,"fetch interval")
  if not rr["http_date"] or not rr["server_utc"]:clock_issues.append({"team":t,"reason":"no_http_date"})
  else:
   ht=email.utils.parsedate_to_datetime(rr["http_date"]).astimezone(UTC)
   require(ht==instant(rr["server_utc"]),"server Date parse")
   if not a-dt.timedelta(minutes=15)<=ht<=z+dt.timedelta(seconds=5):clock_issues.append({"team":t,"reason":"http_date_outside_window"})
   try:
    if rr["http_age"] is not None and int(rr["http_age"])>900:clock_issues.append({"team":t,"reason":"cached_age_gt_15m"})
   except ValueError:clock_issues.append({"team":t,"reason":"invalid_age"})
  j=json.loads(b);games=j["games"];seen=set();regular=[]
  for g in games:
   if g["gameType"]!=2:continue
   require(g["season"]==SEASON,"season")
   i=g["id"];require(type(i) is int and i not in seen,"duplicate per-team ID");seen.add(i)
   h,a=g["homeTeam"]["abbrev"],g["awayTeam"]["abbrev"];require(h!=a and t in (h,a) and h in TEAMS and a in TEAMS,"team identity")
   x={"id":i,"home":h,"away":a,"start":g["startTimeUTC"],"state":g["gameState"],"schedule_state":g.get("gameScheduleState"),"date":g["gameDate"]}
   instant(x["start"]);regular.append(x);by_id[i].append((t,x))
  counts[t]=len(regular);require(len(regular)>=30,"incomplete season schedule")
  past=[g for g in regular if instant(g["start"])<cutoff]
  unresolved=[g["id"] for g in past if g["state"]!="OFF" and g["schedule_state"] not in ("PPD","CNCL","CANCELLED")]
  if unresolved:holds.append({"team":t,"reason":"unresolved_past","ids":unresolved})
  official=[g for g in past if g["state"]=="OFF" and g["schedule_state"] not in ("PPD","CNCL","CANCELLED")]
  ids=[g["id"] for g in sorted(official,key=lambda g:(instant(g["start"]),g["id"]))[-30:]]
  if len(ids)!=30 or ids!=windows[t]:holds.append({"team":t,"reason":"window_difference","cache":windows[t],"latest":ids})
  latest[t]=ids
 for i,v in sorted(by_id.items()):
  require(len(v)==2 and len({t for t,g in v})==2,"reciprocal schedule missing")
  if v[0][1]!=v[1][1]:holds.append({"id":i,"reason":"cross_team_schedule_conflict"})
 require(sum(counts.values())==2*len(by_id),"league count mismatch")
 league=[v[0][1] for v in by_id.values()]
 today=cutoff.date().isoformat()
 future=sorted([g for g in league if cutoff<=instant(g["start"])<cutoff+dt.timedelta(hours=48) and g["state"]=="FUT" and g["schedule_state"]=="OK"],key=lambda g:(instant(g["start"]),g["id"]))
 return {"scope":"TEST_ONLY_READINESS","production_approved":False,"real_locks":0,"cutoff":rec["cutoff"],"collection_finished":rec["collection_finished"],"cache_asof":cache["as_of"],"cache_sha256":CACHE_SHA,"teams":len(counts),"regular_counts":counts,"unique_regular_fixtures":len(league),"latest30_matches":sum(latest[t]==windows[t] for t in TEAMS),"unique_window_ids":len(set(i for ids in latest.values() for i in ids)),"window_holds":holds,"clock_issues":clock_issues,"future_48h_count":len(future),"next_fixture":future[0] if future else None,"latest_windows":latest,"status":"SCHEDULE_RECONCILED_RESEARCH_ONLY" if not holds and not clock_issues else "HOLD","limitations":"No proof of event-level xG release time or pre-match production readiness; OFF receipt observed now, never backdated. 32 reciprocal season schedules checked; source omission shared by both teams remains possible."}
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("--root",type=pathlib.Path,required=True);p.add_argument("--cache",type=pathlib.Path,required=True);p.add_argument("--collect",action="store_true");a=p.parse_args()
 if a.collect:collect(a.root)
 result=audit(a.root,a.cache);(a.root/"report.json").write_text(json.dumps(result,sort_keys=True,indent=2)+"\n")
 print(json.dumps({k:v for k,v in result.items() if k not in ("latest_windows","regular_counts")},indent=2))
