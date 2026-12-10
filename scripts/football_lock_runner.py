"""Test-only shared critical section. No collector or network calls here."""
from football_lock_cas import change

def run_locked(backend, owner, work):
    if not change(backend, owner, "acquire"):
        return False, "lock_unavailable"
    try:
        work()
    except (Exception, SystemExit):
        # Preserve ownership on uncertain work outcome for operator audit.
        return False, "work_failed_lock_retained"
    if not change(backend, owner, "release"):
        return False, "release_unverified"
    return True, "completed"
