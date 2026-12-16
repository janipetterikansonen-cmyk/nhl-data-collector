"""Strict regulation shot validation for one officially completed game.
Caller must provide independently fetched official regulation totals.
"""
import math
from collections import Counter
def validate_game(rows, teams, official_goals, official_sog):
    if len(set(teams))!=2 or set(official_goals)!=set(teams) or set(official_sog)!=set(teams):
        raise ValueError("Invalid official teams")
    seen=set(); periods=set(); goals=Counter(); sog=Counter(); xg=Counter()
    for r in rows:
        p=int(r["period"])
        if p not in (1,2,3,4,5): raise ValueError("Invalid period")
        if p>3: continue
        t=r["teamCode"]; e=r["event"]; sid=r["shotID"]
        if t not in teams or e not in ("SHOT","MISS","GOAL") or not sid or sid in seen:
            raise ValueError("Invalid or duplicate shot")
        seen.add(sid); periods.add(p)
        x=float(r["xGoal"])
        if not math.isfinite(x) or not 0<=x<=1: raise ValueError("Invalid shot xG")
        if int(r["goal"]) != int(e=="GOAL"): raise ValueError("Goal flag mismatch")
        xg[t]+=x
        if e=="GOAL": goals[t]+=1
        if e in ("SHOT","GOAL"): sog[t]+=1
    if periods!={1,2,3}: raise ValueError("Incomplete periods")
    if any(goals[t]!=official_goals[t] or sog[t]!=official_sog[t] for t in teams):
        raise ValueError("Official regulation totals mismatch")
    a,b=teams
    return {a:(xg[a],xg[b]),b:(xg[b],xg[a])}
