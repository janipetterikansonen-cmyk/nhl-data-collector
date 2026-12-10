"""Offline rehearsal: at most one retry, only after verified pre-request denial."""
from football_nhl_retry_policy import retry_allowed

def run_with_retry(attempt, inspect, clock, wait, scheduled, next_slot):
    result=attempt()
    if result!=(False,"lock_unavailable"):
        return result
    wait()
    requests_started, verified=inspect()
    if not retry_allowed(result[1],requests_started,verified,clock(),scheduled,next_slot,0):
        return result
    return attempt()
