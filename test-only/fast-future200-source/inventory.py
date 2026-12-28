"""Audit 493 archived official PBP receipts without inventing timestamps."""
import pathlib,json,hashlib,collections,datetime as dt
P=pathlib.Path
ROOT=P("..")
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(o):return json.dumps(o,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def req(x,m):
    if not x:raise ValueError(m)
def when(x):return dt.datetime.fromisoformat(x.replace("Z","+00:00"))
def official(raw,fixture):
    j=json.loads(raw)
    req(j["id"]==fixture["id"] and j["gameType"]==2 and j["gameState"]=="OFF","identity/state")
    req(j["homeTeam"]["abbrev"]==fixture["home"] and j["awayTeam"]["abbrev"]==fixture["away"],"home/away")
    req(when(j["startTimeUTC"])==when(fixture["start"]),"start")
    tm={j[k]["id"]:j[k]["abbrev"] for k in ("homeTeam","awayTeam")}
    types={"shot-on-goal":"SHOT","missed-shot":"MISSED_SHOT","goal":"GOAL"}
    rows=[]
    for p in j["plays"]:
        pd=p["periodDescriptor"]; tp=p["typeDescKey"]
        if pd["number"] not in (1,2,3) or pd["periodType"]!="REG" or tp not in types:continue
        d=p["details"]
        x={"event_id":p["eventId"],"period":pd["number"],"event_type":types[tp],"team":tm[d["eventOwnerTeamId"]],"time":p["timeInPeriod"],"player":d.get("scoringPlayerId" if tp=="goal" else "shootingPlayerId"),"x":d.get("xCoord"),"y":d.get("yCoord")}
        rows.append(x)
    req(set(x["period"] for x in rows)=={1,2,3},"reg periods")
    req(len({x["event_id"] for x in rows})==len(rows),"duplicate official event ID")
    return rows
def key(q):return tuple(q[k] for k in ("period","event_type","team","time","player","x","y"))
def main():
    cpath=ROOT/"fast_future200/fast_cache.json";b=cpath.read_bytes()
    req(sha(b)=="e64e67d9497f26aaf936ad297a8065e153f1ea80e4b44ad45870169be443aa8f","cache")
    cache=json.loads(b);games={g["id"]:g for g in cache["games"]};windows={t["team"]:t["ids"] for t in cache["teams"]};ids=set(i for v in windows.values() for i in v)
    req(len(ids)==493 and len(windows)==32,"coverage")
    sr=ROOT/"fast_future200_stage3/schedule/artifact";report=json.loads((sr/"report.json").read_bytes());req(report["latest_windows"]==windows,"schedule")
    receipt=json.loads((sr/"receipts.json").read_bytes())
    fixtures=collections.defaultdict(list)
    for r in receipt["receipts"]:
        raw=(sr/(r["team"]+".json")).read_bytes();req(sha(raw)==r["sha256"] and len(raw)==r["bytes"],"schedule raw receipt")
        for g in json.loads(raw)["games"]:
            if g["id"] in ids:
                req(g["gameState"]=="OFF" and g["gameType"]==2,"schedule OFF")
                x={"id":g["id"],"home":g["homeTeam"]["abbrev"],"away":g["awayTeam"]["abbrev"],"start":g["startTimeUTC"],"date":g["gameDate"]}
                fixtures[g["id"]].append(x)
    req(set(fixtures)==ids and all(len(v)==2 and v[0]==v[1] for v in fixtures.values()),"reciprocal identity")
    sources={}
    for root in ("mp_replay59","mp_replay106","mp_replay328"):
        for dr in sorted((ROOT/root).glob("evidence*/pbp")):
            rep=json.loads((dr.parent/"report.json").read_bytes())
            byid={r["id"]:r for r in rep["official_receipts"]}
            for p in dr.glob("*.receipt.json"):
                r=json.loads(p.read_bytes());i=r["id"]
                req(i not in sources and r==byid[i],"archive duplicate or receipt mismatch")
                sources[i]=(dr,r)
    req(set(sources)==ids,"archive ID union")
    rows=[]
    for i in sorted(ids):
        dr,r=sources[i]; raw=(dr/(str(i)+".json")).read_bytes();f=fixtures[i][0]
        req(r["url"]==f"https://api-web.nhle.com/v1/gamecenter/{i}/play-by-play" and len(raw)==r["bytes"] and sha(raw)==r["sha256"],"archive PBP receipt")
        req(when(f["start"])<when(r["fetched_at"]),"fetch before game")
        events=official(raw,f)
        totals={t:{"attempts":sum(x["team"]==t for x in events),"goals":sum(x["team"]==t and x["event_type"]=="GOAL" for x in events)} for t in (f["home"],f["away"])}
        cg={t["team"]:t for t in games[i]["teams"]};req(set(cg)==set(totals),"cache team match")
        gm=all(totals[t]["goals"]==cg[t]["goals"] for t in totals)
        am=all(totals[t]["attempts"]==cg[t]["attempts"] for t in totals)
        rows.append(dict(f,official_receipt=r,archive=str(dr.relative_to(ROOT)),official_totals=totals,goal_match=gm,attempt_match=am,missing_event_identity_fields=sum(None in key(x) for x in events),unique_full_event_keys=len(set(key(x) for x in events))==len(events),event_count=len(events),windows=[t for t,v in windows.items() if i in v]))
    # Fixed deterministic pilot: correction 0586, then newest possible disjoint pair
    # coverage; backtracking finds a 16-game perfect matching if possible.
    picked=[next(r for r in rows if r["id"]==2026020586)]
    remaining=set(windows)-{picked[0]["home"],picked[0]["away"]}
    def matching(left):
        if not left:return []
        t=min(left)
        edges=[r for r in reversed(rows) if t in (r["home"],r["away"]) and {r["home"],r["away"]}<=left]
        for r in edges:
            sub=matching(left-{r["home"],r["away"]})
            if sub is not None:return [r]+sub
        return None
    mat=matching(remaining);req(mat is not None,"perfect matching unavailable")
    picked+=mat
    for extra in [rows[0],rows[-1]]+[r for r in rows if not r["unique_full_event_keys"]]:
        if extra["id"] not in {r["id"] for r in picked}:picked.append(extra)
    picked.sort(key=lambda r:r["id"])
    req(len({t for r in picked for t in (r["home"],r["away"])})==32,"pilot teams")
    targets={"scope":"TEST_ONLY","production_approved":False,"cache_sha256":sha(b),"schedule_report_sha256":sha((sr/"report.json").read_bytes()),"selection":"mandatory corrected 0586; deterministic disjoint coverage of all 32 teams, then earliest and latest ID and all archived duplicate full event key cases; no model performance selection","fixtures":[{k:r[k] for k in ("id","home","away","start","date","official_receipt","official_totals","goal_match","attempt_match")} for r in picked]}
    res={"scope":"TEST_ONLY_READINESS","production_approved":False,"games":len(rows),"archived_official_raw_verified":len(rows),"goals_match":sum(r["goal_match"] for r in rows),"attempts_match":sum(r["attempt_match"] for r in rows),"attempt_mismatch_ids":[r["id"] for r in rows if not r["attempt_match"]],"null_identity_games":sum(r["missing_event_identity_fields"]>0 for r in rows),"nonunique_key_games":sum(not r["unique_full_event_keys"] for r in rows),"window_observations":sum(len(r["windows"]) for r in rows),"historical_observed_not_first_published":True,"fresh_fast_receipts_missing":len(rows),"rows":rows}
    P("inventory493.json").write_bytes(canon(res));P("targets.json").write_bytes(canon(targets))
    print({k:v for k,v in res.items() if k!="rows"})
    print("pilot",len(picked),[r["id"] for r in picked])
if __name__=="__main__":main()
