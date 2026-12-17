"""Compare current shot-source regulation aggregates against archived diagnostics."""
import csv,io,zipfile,requests,hashlib,json,math
from pathlib import Path
from collections import defaultdict
paths=["xg60-validation-strata-20261216.json","xg60-batch-1-20261216.json","xg60-batch-2-20261216.json","xg60-batch-3-20261217.json","xg60-batch-4-20261217.json","xg60-recent-20261217.json"]
old={}
for p in paths:
    d=json.loads((Path("data/audit")/p).read_text())
    for r in d.get("records",d.get("games",[])):
        assert r["id"] not in old
        old[r["id"]]=r.get("diagnostic_xg",r.get("xg"))
assert len(old)==497
current=defaultdict(lambda:defaultdict(float))
counts=defaultdict(int)
hashes={}
for year in sorted({int(str(g)[:4]) for g in old}):
    r=requests.get(f"https://peter-tanner.com/moneypuck/downloads/shots_{year}.zip",timeout=180,headers={"User-Agent":"Mozilla/5.0"})
    r.raise_for_status()
    hashes[str(year)]=hashlib.sha256(r.content).hexdigest()
    z=zipfile.ZipFile(io.BytesIO(r.content))
    with z.open(next(n for n in z.namelist() if n.endswith(".csv"))) as f:
        for row in csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")):
            g=int(row["game_id"]);g=g if g>=1000000000 else g+year*1000000
            if g not in old or int(row["period"]) not in (1,2,3):continue
            x=float(row["xGoal"])
            assert math.isfinite(x) and 0<=x<=1
            current[g][row["teamCode"]]+=x
            counts[g]+=1
out=[]
for g,prev in sorted(old.items()):
    cur=dict(current[g])
    comparable=isinstance(prev,dict) and len(prev)==2 and set(prev)==set(cur)
    delta={t:round(cur[t]-prev[t],8) for t in cur} if comparable else {}
    out.append({"id":g,"old":prev,"current":cur,"rows":counts[g],"comparable":comparable,"delta":delta,"changed":any(abs(v)>0.00001 for v in delta.values()) if comparable else None})
summary={"total":len(out),"comparable":sum(r["comparable"] for r in out),"changed":sum(r["changed"] is True for r in out),"max_abs_delta":max((abs(v) for r in out for v in r["delta"].values()),default=0),"source_sha256":hashes}
Path("xg60-version-audit.json").write_text(json.dumps({"summary":summary,"games":out},indent=2))
print(json.dumps(summary),flush=True)
for r in out:
    if r["changed"] or not r["comparable"]:print(json.dumps(r),flush=True)
