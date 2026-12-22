"""Fail-closed research snapshot builder. Never overwrites accepted cache."""
import json, math, hashlib
from pathlib import Path
def build(cache,plan,new):
    assert plan["complete"] and len(plan["teams"])==32
    assert len({t["team"] for t in plan["teams"]})==32
    old={g["id"]:g for g in cache["games"]}
    assert len(old)==len(cache["games"])
    incoming={g["id"]:g for g in new["games"]}
    assert len(incoming)==len(new["games"])
    assert set(incoming)==set(plan["new_ids"]) and not set(old)&set(incoming)
    assert all(g["eligible"] and len(g["official_sha256"])==64 for g in incoming.values())
    merged={**old,**incoming}
    teams=[]
    for t in plan["teams"]:
        ids=t["ids"]
        assert t["eligible"] and len(ids)==len(set(ids))==30
        gf=ga=0
        for i in ids:
            rows=merged[i]["teams"]
            assert len(rows)==2 and len({r["team"] for r in rows})==2
            assert all(math.isfinite(r["xg"]) and r["xg"]>=0 for r in rows)
            a=[r["xg"] for r in rows if r["team"]==t["team"]]
            b=[r["xg"] for r in rows if r["team"]!=t["team"]]
            assert len(a)==len(b)==1
            gf+=a[0];ga+=b[0]
        teams.append(dict(team=t["team"],ids=ids,xGF60=gf/30,xGA60=ga/30))
    return dict(schema=1,production_approved=False,as_of=plan["as_of"],games=list(merged.values()),teams=teams)
if __name__=="__main__":
    def load(p): return json.loads(Path(p).read_text())
    result=build(load("fastrhockey-cache.json"),load("fastrhockey-live-window.json"),load("fastrhockey-live-new.json"))
    raw=json.dumps(result,allow_nan=False,sort_keys=True).encode()
    with Path("fastrhockey-candidate.json").open("xb") as f: f.write(raw)
    print(json.dumps(dict(games=len(result["games"]),teams=len(result["teams"]),sha256=hashlib.sha256(raw).hexdigest(),production_approved=False)))
