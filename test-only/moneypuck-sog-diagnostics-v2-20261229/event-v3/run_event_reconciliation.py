"""Reproduce from the SHA-pinned archived 34+7 source. No network or original-file writes."""
import argparse, sys, json, pathlib, tempfile
from collections import Counter
from decimal import Decimal
PARENT=pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0,str(PARENT))
from replay import verify_and_read, MP_SHA, run as regression
from baseline import load_shots
from resolver import parse_mp, parse_nhl, resolve, require
def run(archive,projection):
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        blob,detail,manifest=verify_and_read(archive,root)
        old={2026000000+x["game"]:x for x in json.loads((root/"old/event-audit.json").read_text())}
        ids={x["game"] for x in detail}
        require(len(detail)==len(ids)==41,"BAD_COHORT")
        mp=load_shots(blob,ids)
        games=[]
        for d in detail:
            gid=d["game"]
            m=parse_mp(mp[gid])
            coverage={};n=parse_nhl(json.loads((root/"fresh"/f"{gid}-play-by-play.json").read_text()),gid,coverage)
            r=resolve(m,n,old.get(gid))
            require(r["exact_pairs"]==d["pairs"] and r["same_class"]==d["same_class"],f"EXACT_REPLAY_DRIFT:{gid}")
            require({e["uid"] for e in r["mp_only"]}=={e["shotID"] for e in d["mp_only"]},f"MP_DIFF_DRIFT:{gid}")
            require({e["uid"] for e in r["nhl_only"]}=={e["id"] for e in d["nhl_only"]},f"NHL_DIFF_DRIFT:{gid}")
            require({(p["mp"]["uid"],p["nhl"]["uid"]) for p in r["class_conflicts"]}=={(a["shotID"],b["id"]) for a,b in d["class_diff"]},f"CLASS_DRIFT:{gid}")
            r.update(game=gid,cohort=d["cohort"],teams=d["teams"],block_coverage=coverage,nhl_summary_difference=(d["full_pbp_sog"]!=d["full_landing_sog"]))
            games.append(r)
    rr=regression(archive,projection)
    require(rr["all_195"]["legacy_candidate_equal"]==195 and rr["actual_archived_xg_exact"]==160,"BASELINE_REGRESSION")
    def summarize(rs):
        c=[x for r in rs for x in r["candidates"]]
        return dict(n=len(rs),exact_pairs=sum(r["exact_pairs"] for r in rs),same_class=sum(r["same_class"] for r in rs),
                    class_conflicts=sum(len(r["class_conflicts"]) for r in rs),prior_class_conflicts=sum(x["prior"]=="PRIOR_CLASS_CONFLICT_RECORDED" for r in rs for x in r["class_conflicts"]),
                    mp_only=sum(len(r["mp_only"]) for r in rs),nhl_only=sum(len(r["nhl_only"]) for r in rs),
                    candidates=len(c),candidate_rules=dict(Counter(x["rule"] for x in c)),
                    candidate_status=dict(Counter(x["status"] for x in c)),
                    no_candidate_mp=sum(r["unpaired_mp_without_candidate"] for r in rs),
                    no_candidate_nhl=sum(r["unpaired_nhl_without_candidate"] for r in rs),
                    risk_xg=str(sum((Decimal(r["original_mp_risk_xg"]) for r in rs),Decimal(0))),
                    candidate_xg_mass=str(sum((Decimal(r["candidate_mp_xg_mass"]) for r in rs),Decimal(0))),
                    class_only_games=sum(r["sog_accounting"]["class_only_explains_all_event_differences"] for r in rs),
                    class_only_xg_mass=str(sum((Decimal(r["original_mp_risk_xg"]) for r in rs if r["sog_accounting"]["class_only_explains_all_event_differences"]),Decimal(0))),
                    same_count_with_unmatched_games=sum(r["sog_accounting"]["count_equal_not_event_proof"] for r in rs),
                    full_event_equal_but_nhl_summary_conflict=sum(not r["class_conflicts"] and not r["mp_only"] and not r["nhl_only"] and not r["ambiguous_groups"] and r["nhl_summary_difference"] for r in rs),
                    reg_block_rows=sum(r["block_coverage"]["reg_block_rows"] for r in rs),
                    unusable_block_rows=sum(r["block_coverage"]["unusable_block_rows"] for r in rs))
    return {"scope":"TEST_ONLY","source_sha256":MP_SHA,"actual_target_source_sha256":rr["target_source_sha256"],
            "manifest_verified":manifest,"rejected_34":summarize([r for r in games if r["cohort"]=="original_rejected"]),
            "control_7":summarize([r for r in games if r["cohort"]=="recent_verified_control"]),
            "baseline_195_record_equal":rr["all_195"]["legacy_candidate_equal"],
            "actual_archived_xg_pairs_exact":rr["actual_archived_xg_exact"],
            "production_approved":False,"new_accepted":0,"odds_papi_credits":0,"games":games}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--archive",required=True,type=pathlib.Path)
    p.add_argument("--projection",required=True,type=pathlib.Path)
    p.add_argument("--out",required=True,type=pathlib.Path)
    a=p.parse_args()
    report=run(a.archive,a.projection)
    with a.out.open("x") as f:json.dump(report,f,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in report.items() if k!="games"},indent=2))
