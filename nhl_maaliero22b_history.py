"""Read chronological MoneyPuck team game history; no network or live locks."""
import csv
import hashlib
import math
from datetime import datetime, timezone
from pathlib import Path
from nhl_maaliero22b import expected_goals

ALIASES = {"NJ":"NJD","SJ":"SJS","LA":"LAK","TB":"TBL","MON":"MTL"}

def norm(team):
    return ALIASES.get(team,team)

def load_history(path):
    path = Path(path)
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1048576),b""):
            digest.update(chunk)
    games = {}
    with path.open(encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            if r["situation"] != "all" or r["playoffGame"] != "0":
                continue
            team = norm(r["team"])
            gid = str(int(r["gameId"]))
            if len(gid)!=10 or gid[4:6]!="02":
                continue
            day = datetime.strptime(r["gameDate"],"%Y%m%d").date()
            values = tuple(float(r[k]) for k in ("xGoalsFor","xGoalsAgainst"))
            if not all(math.isfinite(x) and x>=0 for x in values):
                raise ValueError("Invalid xG")
            key = team,gid
            value = day,values
            if key in games and games[key]!=value:
                raise ValueError("Conflicting history")
            games[key]=value
    if not games:
        raise ValueError("Empty history")
    return games,digest.hexdigest()

def forecast(games, home, away, start, now, fetched):
    if any(t.tzinfo is None for t in (start,now,fetched)):
        raise ValueError("Missing timezone")
    if not fetched <= now < start:
        raise ValueError("Invalid acquisition or forecast time")
    # Conservative date cutoff excludes all games on the UTC acquisition day.
    # This avoids using same-day games whose finish times are not in the CSV.
    from datetime import timedelta
    cutoff = min(start.astimezone(timezone.utc).date(),
                 fetched.astimezone(timezone.utc).date()) - timedelta(days=1)
    def select(team):
        rows=sorted((day,gid,values) for (t,gid),(day,values) in games.items()
                    if t==norm(team) and day<cutoff)[-30:]
        if len(rows)<20:
            raise ValueError("Insufficient history")
        return rows
    h,a=select(home),select(away)
    lh,la=expected_goals([v for _,_,v in h],[v for _,_,v in a])
    return {"lambda_home":lh,"lambda_away":la,
            "home_history":[gid for _,gid,_ in h],
            "away_history":[gid for _,gid,_ in a],
            "history_cutoff_exclusive":cutoff.isoformat()}
