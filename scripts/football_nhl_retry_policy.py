"""Offline decision policy: retry only a verified pre-request lock denial."""
from datetime import timedelta

def retry_allowed(reason, requests_started, state_verified, now, scheduled, next_slot, retries):
    if any(t.tzinfo is None for t in (now,scheduled,next_slot)):
        return False
    return (reason=="lock_unavailable" and requests_started==0
            and state_verified is True and retries==0
            and scheduled<=now<=scheduled+timedelta(minutes=15)
            and now+timedelta(minutes=5)<next_slot)
