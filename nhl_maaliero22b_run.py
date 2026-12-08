"""Pilot and isolated staging of prospective locks."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from nhl_maaliero22b import matrices, self_test
from nhl_maaliero22b_inputs import snapshots, dt
from nhl_maaliero22b_history import load_history, forecast
from nhl_maaliero22b_official import match_schedule
from nhl_maaliero22b_history_audit import audit_history
from nhl_maaliero22b_archive import archive, read
from tempfile import TemporaryDirectory

def archive_test():
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        record={"nhl_game_id":2026029999,
                "locked_utc":"2020-01-01T00:00:00Z",
                "official_start_utc":"2020-01-02T00:00:00Z"}
        archive("locks",record,root)
        assert read("locks",2026029999,root)==record
        try:
            archive("locks",{**record,"changed":True},root)
        except ValueError:
            pass
        else:
            raise AssertionError("Overwrite accepted")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--history",type=Path)
    p.add_argument("--history-fetched-utc")
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--stage-dir",type=Path)
    args=p.parse_args()
    self_test()
    archive_test()
    if args.self_test:
        print("Archive self-test passed")
        return
    if not args.history or not args.history_fetched_utc:
        p.error("Verified history acquisition required")
    now=datetime.now(timezone.utc)
    fetched=dt(args.history_fetched_utc)
    games,digest=load_history(args.history)
    candidates=snapshots(now=now)
    schedules={}
    history_schedules={}
    accepted=[]
    rejected=[]
    original=json.loads(Path("data/maaliero22b/imports/Maaliero22B_lukitus_20261130.json").read_text())
    seen={g["nhl_game_id"] for g in original["games"]}
    for s in candidates:
        try:
            official=match_schedule(s,now,schedules)
            start=dt(official["official_start_utc"])
            f=forecast(games,s["home"],s["away"],start,now,fetched)
            audit_history(s["home"],f["home_history"],now,history_schedules)
            audit_history(s["away"],f["away_history"],now,history_schedules)
            a,b=matrices(f["lambda_home"],f["lambda_away"],
                         [s["odds"]["153:"+str(i)] for i in (153,154,155)],n=40)
            if datetime.now(timezone.utc)>=min(start,dt(s["start_utc"])):
                raise ValueError("Game started during pilot")
            if official["nhl_game_id"] in seen:
                continue
            if args.stage_dir:
                locked=datetime.now(timezone.utc)
                if locked>=min(start,dt(s["start_utc"])):
                    raise ValueError("Late staging")
                record={**s,**official,**f,"locked_utc":locked.isoformat(),
                        "history_sha256":digest,"history_fetched_utc":fetched.isoformat(),
                        "model_version":"Maaliero22B-v1","score_axis":list(range(41)),
                        "base":[[a[i,j] for j in range(41)] for i in range(41)],
                        "shadow":[[b[i,j] for j in range(41)] for i in range(41)],
                        "staging_only":True}
                archive("locks",record,args.stage_dir)
                assert read("locks",official["nhl_game_id"],args.stage_dir)==record
                seen.add(official["nhl_game_id"])
            accepted.append({"fixture_id":s["fixture_id"],
                "nhl_game_id":official["nhl_game_id"],
                "lambda_home":f["lambda_home"],"lambda_away":f["lambda_away"],
                "history_audited":True,"home_history":f["home_history"],"away_history":f["away_history"],
                "base_sum":sum(a.values()),"shadow_sum":sum(b.values())})
        except (ValueError,KeyError,TypeError) as e:
            rejected.append({"fixture_id":s["fixture_id"],"reason":str(e)})
    print(json.dumps({"mode":"read_only_pilot","history_sha256":digest,
        "accepted":accepted,"rejected":rejected,"staged_locks":len(accepted) if args.stage_dir else 0,"live_locks_created":0},indent=2))
if __name__=="__main__":
    main()
