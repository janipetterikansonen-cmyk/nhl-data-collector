"""Disabled NHL integration candidate; no HTTP calls or scheduled execution."""
from football_production_entrypoint import run_candidate
from football_nhl_recovery_bundle import bundle

def run_nhl(directory, identity, collect, persist, approved=False,recovery_destination=None):
    if approved is not True:
        return False,"production_disabled"
    outcome=run_candidate("nhl",directory,identity,collect,persist,approved=True)
    if recovery_destination is not None and outcome[1] in ("work_failed_lock_retained","release_unverified"):
        bundle(directory,recovery_destination,identity[0],identity[1])
    return outcome
