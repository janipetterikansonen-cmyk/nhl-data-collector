"""Derive regulation totals from official NHL play-by-play, not final box totals."""
from collections import Counter
def regulation_totals(pbp, game_id):
    if int(pbp["id"])!=int(game_id) or pbp["gameState"]!="OFF" or int(pbp["gameType"])!=2:
        raise ValueError("Not the requested official completed regular-season game")
    teams={int(pbp[k]["id"]):pbp[k]["abbrev"] for k in ("homeTeam","awayTeam")}
    goals=Counter({t:0 for t in teams.values()}); sog=goals.copy()
    periods=set(); seen=set()
    for e in pbp["plays"]:
        p=int(e["periodDescriptor"]["number"])
        if p>3: continue
        if p<1 or e["periodDescriptor"]["periodType"]!="REG": raise ValueError("Invalid regulation period")
        periods.add(p)
        if e["typeDescKey"] not in ("goal","shot-on-goal"): continue
        eid=e["eventId"]
        if eid in seen: raise ValueError("Duplicate official shot")
        seen.add(eid)
        t=teams[int(e["details"]["eventOwnerTeamId"])]
        sog[t]+=1
        if e["typeDescKey"]=="goal": goals[t]+=1
    if periods!={1,2,3}: raise ValueError("Incomplete official regulation")
    return tuple(teams.values()),dict(goals),dict(sog)
