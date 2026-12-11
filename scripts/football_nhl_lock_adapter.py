"""NHL lock rehearsal only; no production entrypoint or HTTP calls."""
from football_lock_runner import run_locked

def rehearse_nhl(backend, owner, collect, persist):
    def work():
        result=collect()
        if result is False:
            if persist() is not True:
                raise RuntimeError("failure_report_unverified")
            raise RuntimeError("collection_failed_report_preserved")
        if result is not True:
            raise RuntimeError("collection_unverified")
        if persist() is not True:
            raise RuntimeError("persistence_unverified")
    return run_locked(backend,owner,work)
