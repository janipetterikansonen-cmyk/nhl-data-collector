"""Shared critical section; uncertain acquisition never permits retry."""
from football_lock_cas import change_status

def run_locked(backend, owner, work):
    status = change_status(backend, owner, "acquire")
    if status != "confirmed":
        return False, "lock_unavailable" if status == "denied" else "acquisition_unverified"
    try:
        work()
    except (Exception, SystemExit):
        return False, "work_failed_lock_retained"
    if change_status(backend, owner, "release") != "confirmed":
        return False, "release_unverified"
    return True, "completed"
