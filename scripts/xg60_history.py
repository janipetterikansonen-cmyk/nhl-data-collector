"""Experimental regulation-only history adapter. Never writes locks."""
import math
from nhl_maaliero22b_history import forecast

def regulation_history(team_games, shot_rows):
    """team_games: official-schedule-verified (team,gid)->(date,old values).
    shot_rows: independently validated complete regulation aggregates
    keyed by (team,gid), values (xGF,xGA). Missing games fail closed.
    """
    out={}
    for key,(day,_) in team_games.items():
        if key not in shot_rows:
            raise ValueError(f"Missing verified regulation xG: {key}")
        values=tuple(shot_rows[key])
        if len(values)!=2 or not all(math.isfinite(v) and v>=0 for v in values):
            raise ValueError(f"Invalid regulation xG: {key}")
        out[key]=(day,values)
    return out

def forecast_regulation(team_games, shot_rows, home, away, start, now, fetched):
    return forecast(regulation_history(team_games,shot_rows),home,away,start,now,fetched)
