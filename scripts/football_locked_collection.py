"""Integration adapter; not a production entrypoint."""
from football_lock_runner import run_locked

def collect_locked(backend, owner, archive_root, execute, finalize):
    outcome=None
    def work():
        nonlocal outcome
        outcome=execute(activate=True,archive_root=archive_root)
        if outcome[0] is True:
            finalize()
        elif outcome[0] is not False:
            raise ValueError("unknown_collection_outcome")
    ok,reason=run_locked(backend,owner,work)
    if not ok:
        return False,reason
    return outcome
