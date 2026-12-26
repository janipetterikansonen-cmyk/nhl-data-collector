"""Disabled candidate joining football collection, transformation and persistence."""
import json
from pathlib import Path
from football_production_entrypoint import run_candidate
from football_production_archive import persist_candidate
from football_archive_pipeline import process
from football_oddspapi_pilot import __file__ as collector_file
from football_guarded_pilot import execute
from football_conservative_execute import execute_conservative
from football_git_lock_backend import GitBackend, PRODUCTION_REF
from football_lock_transition import owner_id
from football_recovery_bundle import bundle
from football_event_admission import check_signal, POLICY_PATH
from football_quota_guard import ZONE
from datetime import datetime
from os import environ

def run_football(directory, identity, approved=False, recovery_destination=None, conservative_approved=False, event_mode=False, regular_mode=False):
    if approved is not True:
        return False,"production_disabled"
    root=Path(directory).resolve()
    if root!=Path.cwd().resolve():
        raise ValueError("wrong_working_directory")
    event_gate = None
    regular_gate = None
    if regular_mode is True:
        if event_mode is True or conservative_approved is True:
            return False, "conflicting_approval_modes"
        from football_regular_admission import check_signal as regular_signal, POLICY_PATH as REGULAR_POLICY_PATH
        try:
            event = json.loads(Path(environ["GITHUB_EVENT_PATH"]).read_text())
            context = {"event_name":environ["GITHUB_EVENT_NAME"], "ref":environ["GITHUB_REF"],
                       "run_attempt":environ["GITHUB_RUN_ATTEMPT"], "repository":environ["GITHUB_REPOSITORY"]}
            policy = json.loads((root/REGULAR_POLICY_PATH).read_text())
        except (OSError, ValueError, KeyError):
            return False, "regular_context_unavailable"
        allowed, reason = regular_signal(datetime.now(ZONE), event, context, policy)
        if not allowed:
            return False, reason
        regular_gate = event, context, policy
    elif event_mode is True:
        if conservative_approved is not True:
            return False, "event_requires_conservative_policy"
        try:
            event = json.loads(Path(environ["GITHUB_EVENT_PATH"]).read_text())
            context = {"event_name": environ["GITHUB_EVENT_NAME"], "ref": environ["GITHUB_REF"],
                "run_attempt": environ["GITHUB_RUN_ATTEMPT"], "repository": environ["GITHUB_REPOSITORY"]}
            policy = json.loads((root/POLICY_PATH).read_text())
        except (OSError, ValueError, KeyError):
            return False, "event_context_unavailable"
        allowed, reason = check_signal(datetime.now(ZONE), event, context, policy)
        if not allowed:
            return False, reason
        event_gate = event, context, policy
    elif environ.get("GITHUB_EVENT_NAME") == "issues":
        return False, "event_mode_required"
    run_id=identity[0]+"-"+identity[1]
    if not all(x.isascii() and x.isdigit() for x in identity[:2]):
        raise ValueError("invalid_run_id")
    archive=root/"data/football/archive"
    config=json.loads(Path(collector_file).with_name("football_pilot_leagues.json").read_text())
    ids={x["name"]:x["candidate_tournament_id"] for x in config["leagues"] if x["verified"] is True}
    groups=[[ids[n] for n in names] for names in (("Premier League","Championship","La Liga"),("Serie A","Bundesliga","Ligue 1"))]
    def finalize():
        folders=[(f"{run_id}/{i}",g) for i,g in enumerate(groups,1)]
        destination=archive/"market.json"
        process(archive,destination,folders)
        files=[destination]
        for folder,_ in folders:
            files.extend(archive/folder/name for name in ("response.json","metadata.json"))
        return persist_candidate(root,[str(p.relative_to(root)) for p in files],approved=True)
    def guarded_execute(**kwargs):
        try:
            if regular_gate is not None:
                from football_regular_execute import run_regular
                from football_regular_ledger_store import read_verified_ledger, persist_regular
                from football_conservative_execute import observe
                from football_guarded_pilot import priority_check
                from football_oddspapi_pilot import main as collector
                event, context, policy = regular_gate
                def verify_owner():
                    _, state = GitBackend(root, PRODUCTION_REF).read()
                    return state['owner'] == owner_id(*identity)
                return run_regular(event=event, context=context, policy=policy, run_id=run_id,
                    now=lambda:datetime.now(ZONE), verify_owner=verify_owner, priority_check=priority_check,
                    read_ledger=read_verified_ledger, observe=observe,
                    persist=lambda expected,proposal:persist_regular(expected,proposal,policy),
                    collector=collector, **kwargs)
            if conservative_approved is True:
                # Callback is invoked only after confirmed shared-lock acquisition.
                def verify_owner():
                    _, state = GitBackend(root, PRODUCTION_REF).read()
                    return state['owner'] == owner_id(*identity)
                if not verify_owner():
                    raise RuntimeError('shared_lock_owner_unverified')
                return execute_conservative(**kwargs, approved=True, lock_verified=True, verify_owner=verify_owner, event_gate=event_gate)
            return execute(**kwargs)
        except (Exception,SystemExit):
            # Preserve partial raw files without declaring collection complete.
            partial=archive/run_id
            files=[]
            for group in ("1","2"):
                for name in ("response.json","metadata.json"):
                    p=partial/group/name
                    if p.is_file():
                        files.append(str(p.relative_to(root)))
            if files:
                if persist_candidate(root,files,approved=True) is not True:
                    raise RuntimeError("partial_archive_unverified")
            raise
    outcome=run_candidate("football",root,identity,guarded_execute,finalize,archive,approved=True)
    if recovery_destination is not None and outcome[1] in ("work_failed_lock_retained","release_unverified"):
        bundle(root,recovery_destination,run_id)
    return outcome

