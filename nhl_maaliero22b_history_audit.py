"""Verify selected history against official team schedules before live locking."""
from nhl_general_results import get, norm, utc
from nhl_maaliero22b_history import norm as api_team

def audit_history(team, selected_ids, now, schedules):
    if not 20<=len(selected_ids)<=30 or len(set(selected_ids))!=len(selected_ids):
        raise ValueError("Expected 20 to 30 unique history games")
    seasons={str(g)[:4] for g in selected_ids}
    # Include current season even when the selected history is stale.
    year=now.year if now.month>=7 else now.year-1
    seasons.update((str(year),str(year-1)))
    team=api_team(team)
    official={}
    for season in sorted(seasons):
        key=(team,season)
        if key not in schedules:
            schedules[key]=get("/club-schedule-season/"+team+"/"+season+str(int(season)+1))["games"]
        for g in schedules[key]:
            if g["gameType"]!=2 or utc(g["startTimeUTC"])>=now:
                continue
            if norm(team) not in (norm(g["homeTeam"]["abbrev"]),norm(g["awayTeam"]["abbrev"])):
                raise ValueError("Schedule team mismatch")
            if g["gameState"]=="OFF":
                official[str(g["id"])]=utc(g["startTimeUTC"])
            elif g["gameState"] in ("FINAL","LIVE","CRIT"):
                raise ValueError("Recent game not officially complete")
    expected=sorted(official,key=lambda gid:official[gid])[-30:]
    if len(expected)<20 or list(map(str,selected_ids))!=expected:
        raise ValueError(f"{team}: history mismatch; missing={sorted(set(expected)-set(map(str,selected_ids)))}; extra={sorted(set(map(str,selected_ids))-set(expected))}; expected_order={expected}; selected_order={list(selected_ids)}")
    return expected
