"""Official NHL schedule and result adapter; no archive writes."""
import hashlib
import json
from datetime import timedelta
from nhl_general_results import get, regulation, norm, utc

def match_schedule(snapshot, now, schedules):
    start=utc(snapshot["start_utc"])
    matches={}
    for offset in (-1,0,1):
        day=(start+timedelta(days=offset)).date().isoformat()
        if day not in schedules:
            schedules[day]=get("/score/"+day)["games"]
        for g in schedules[day]:
            if (g["gameType"]==2
                and norm(g["homeTeam"]["abbrev"])==norm(snapshot["home"])
                and norm(g["awayTeam"]["abbrev"])==norm(snapshot["away"])
                and abs((utc(g["startTimeUTC"])-start).total_seconds())<=10800):
                matches[g["id"]]=g
    if len(matches)!=1:
        raise ValueError("No unique official match")
    g=next(iter(matches.values()))
    official=utc(g["startTimeUTC"])
    if g["gameState"]!="FUT" or not now<min(start,official):
        raise ValueError("Not confirmed future game")
    return {"nhl_game_id":g["id"],"official_start_utc":official.isoformat(),
            "official_schedule_payload":g}

def verify_result(lock, record):
    if record.get("status")!="verified":
        raise ValueError("Result not verified")
    d=record["official_payload"]
    digest=hashlib.sha256(json.dumps(d,sort_keys=True,separators=(",",":"),
                                    ensure_ascii=False).encode()).hexdigest()
    if digest!=record["source_sha256"]:
        raise ValueError("Result hash mismatch")
    if d["id"]!=lock["nhl_game_id"]:
        raise ValueError("Game ID mismatch")
    if (norm(d["homeTeam"]["abbrev"]),norm(d["awayTeam"]["abbrev"])) != (
            norm(lock["home"]),norm(lock["away"])):
        raise ValueError("Team mismatch")
    if utc(lock["locked_utc"])>=utc(d["startTimeUTC"]):
        raise ValueError("Late lock")
    h,a,periods=regulation(d)
    if (h,a)!=(record["home_60"],record["away_60"]):
        raise ValueError("Score mismatch")
    return {"nhl_game_id":d["id"],"home_60":h,"away_60":a,
            "periods":periods,"source":record["source"],
            "source_sha256":digest,"checked_at_utc":record["checked_at_utc"]}
