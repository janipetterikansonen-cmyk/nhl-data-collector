"""NHL lock rehearsal only; no production entrypoint or HTTP calls."""
from football_lock_runner import run_locked

def rehearse_nhl(backend, owner, collect, persist):
    def work():
        result=collect()
        if result is not True:
            raise RuntimeError("collection_unverified")
        if persist() is not True:
            raise RuntimeError("persistence_unverified")
    return run_locked(backend,owner,work)
