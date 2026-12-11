"""Disabled NHL integration candidate; no HTTP calls or scheduled execution."""
from football_production_entrypoint import run_candidate

def run_nhl(directory, identity, collect, persist, approved=False):
    if approved is not True:
        return False,"production_disabled"
    return run_candidate("nhl",directory,identity,collect,persist,approved=True)
