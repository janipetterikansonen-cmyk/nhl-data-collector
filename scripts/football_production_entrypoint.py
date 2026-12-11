"""Disabled-by-default production integration candidate; no scheduled entrypoint."""
from football_git_lock_backend import GitBackend, PRODUCTION_REF
from football_lock_transition import owner_id
from football_locked_collection import collect_locked
from football_nhl_lock_adapter import rehearse_nhl

def run_candidate(kind, directory, identity, collect, persist, archive_root=None, approved=False):
    if approved is not True:
        return False, "production_disabled"
    if kind not in ("nhl","football"):
        raise ValueError("invalid_collector")
    if not callable(collect) or not callable(persist):
        raise ValueError("missing_callbacks")
    if kind == "football" and archive_root is None:
        raise ValueError("missing_archive_root")
    owner=owner_id(*identity)
    backend=GitBackend(directory,PRODUCTION_REF)
    if kind=="nhl":
        return rehearse_nhl(backend,owner,collect,persist)
    return collect_locked(backend,owner,archive_root,collect,persist)
