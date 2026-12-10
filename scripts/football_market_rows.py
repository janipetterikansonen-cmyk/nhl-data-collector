"""Normalize verified pre-match Pinnacle market snapshots."""
import math
from datetime import datetime
import hashlib
import json

def timestamp(value):
    t=datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.tzinfo is None:
        raise ValueError("timezone_required")
    return t

def market_rows(fixture, received_at, digest, allowed_tournaments):
    received=timestamp(received_at)
    if not fixture["fixtureId"] or str(fixture["tournamentId"]) not in set(map(str,allowed_tournaments)):
        raise ValueError("invalid_fixture")
    if timestamp(fixture["startTime"])<=received or fixture.get("trueStartTime"):
        raise ValueError("not_prematch")
    book=fixture["bookmakerOdds"]["pinnacle"]
    if book.get("bookmakerIsActive") is not True or book.get("suspended") is not False:
        raise ValueError("inactive_book")
    rows=[]
    for mid, outcomes in (("101",("101","102","103")),("1010",("1010","1011"))):
        market=book["markets"][mid]
        if market.get("marketActive") is not True:
            raise ValueError("inactive_market")
        prices=[]
        times=[]
        for oid in outcomes:
            leaf=market["outcomes"][oid]["players"]["0"]
            price=leaf["price"]
            if leaf.get("active") is not True or isinstance(price,bool) or not isinstance(price,(int,float)) or not math.isfinite(price) or price<=1:
                raise ValueError("invalid_outcome")
            stamps=[leaf[k] for k in ("changedAt","bookmakerChangedAt")]
            if any(timestamp(s)>received for s in stamps):
                raise ValueError("future_timestamp")
            prices.append(price)
            times.append(stamps)
        margin=sum(1/p for p in prices)
        identity=[str(fixture["fixtureId"]), "pinnacle",mid,received.isoformat()]
        rows.append({"snapshot_id":hashlib.sha256(json.dumps(identity).encode()).hexdigest(),"fixture_id":fixture["fixtureId"],"tournament_id":fixture["tournamentId"],"kickoff":fixture["startTime"],"received_at":received_at,"bookmaker":"pinnacle","market_id":mid,"outcomes":outcomes,"prices":prices,"fair_probabilities":[1/p/margin for p in prices],"overround":margin-1,"outcome_timestamps":times,"raw_sha256":digest,"price_type":"observed_snapshot"})
    return rows
