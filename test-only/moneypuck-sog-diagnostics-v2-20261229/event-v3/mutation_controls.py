"""SIMULATION_ONLY on five source-exact controls; not independent validation."""
import copy,json,pathlib,tempfile,sys,argparse
from collections import Counter
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent.parent))
from replay import verify_and_read
from baseline import load_shots
from resolver import parse_mp,parse_nhl,resolve,exact,require
def run(archive):
    result=[]
    with tempfile.TemporaryDirectory() as t:
        root=pathlib.Path(t)
        blob,detail,_=verify_and_read(archive,root)
        ds=[d for d in detail if d["cohort"]=="recent_verified_control" and d["identity_and_class_pass"]]
        require(len(ds)==5,"CONTROL_COUNT")
        rows=load_shots(blob,{d["game"] for d in ds})
        for d in ds:
            g=d["game"];m=parse_mp(rows[g]);n=parse_nhl(json.loads((root/"fresh"/f"{g}-play-by-play.json").read_text()),g)
            pairs,mo,no,amb=exact(m,[e for e in n if e["event"]!="BLOCK"])
            require(not mo and not no and not amb and all(a["event"]==b["event"] for a,b in pairs),"NOT_EXACT_CONTROL")
            # deterministic chronological midpoint of non-goal events; no post-hoc retry
            eligible=sorted([(a,b) for a,b in pairs if a["event"]!="GOAL" and a["time"]<a["period"]*1200-10],key=lambda p:p[0]["order"])
            a,b=eligible[len(eligible)//2]
            for mode in ("TIME_1","TIME_7","CLASS","PLAYER","COORDINATE","NHL_MISSING"):
                nn=copy.deepcopy(n);q=next(e for e in nn if e["uid"]==b["uid"])
                if mode=="TIME_1":q["time"]+=1
                elif mode=="TIME_7":q["time"]+=7
                elif mode=="CLASS":q["event"]="MISS" if q["event"]=="SHOT" else "SHOT"
                elif mode=="PLAYER":q["player"]=99999999;q["jersey"]=99
                elif mode=="COORDINATE":q["x"]+=(1 if q["x"]<100 else -1)
                else:nn.remove(q)
                r=resolve(m,nn)
                c=r["candidates"]
                known=[x for x in c if x["mp"]["uid"]==a["uid"] and x["nhl"]["uid"]==b["uid"]]
                bad=[x for x in c if not (x["mp"]["uid"]==a["uid"] and x["nhl"]["uid"]==b["uid"])]
                if mode=="CLASS":
                    found=any(x["mp"]["uid"]==a["uid"] and x["nhl"]["uid"]==b["uid"] for x in r["class_conflicts"])
                elif mode=="NHL_MISSING":found=any(x["uid"]==a["uid"] for x in r["mp_only"]) and not c
                else:found=bool(known)
                require(not r["production_approved"] and r["xg_correction"] is None and not any(x["accepted"] for x in c),"UNSAFE")
                result.append({"game":g,"mode":mode,"mp_uid":a["uid"],"nhl_uid":b["uid"],"known_diagnostic_found":found,"candidate_status":[x["status"] for x in known],"other_candidates":len(bad),"source_mutation_only":True})
    return {"scope":"SIMULATION_ONLY","n":len(result),"known_diagnostic_found":sum(x["known_diagnostic_found"] for x in result),"other_candidate_total":sum(x["other_candidates"] for x in result),"auto_approvals":0,"rows":result}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--archive",required=True,type=pathlib.Path);p.add_argument("--out",required=True,type=pathlib.Path);a=p.parse_args()
    r=run(a.archive)
    with a.out.open("x") as f:json.dump(r,f,indent=2,allow_nan=False)
    print({k:v for k,v in r.items() if k!="rows"})
