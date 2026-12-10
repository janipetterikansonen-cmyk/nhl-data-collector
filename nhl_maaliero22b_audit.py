"""Independent archive integrity audit; raw-input approval remains separate."""
import json, hashlib, math
from pathlib import Path
from datetime import datetime
def canonical(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
def digest(x): return hashlib.sha256(canonical(x)).hexdigest()
def dt(x): return datetime.fromisoformat(x.replace("Z","+00:00"))
def envelope(p):
    x=json.loads(p.read_bytes())
    if digest(x["record"])!=x["sha256"]: raise ValueError("record hash")
    return x
def audit(root):
    root=Path(root); valid=[]; errors=[]
    for p in sorted((root/"results").glob("*.json")):
        try:
            l=root/"locks"/p.name
            a=envelope(l); b=envelope(p); r=a["record"]; s=b["record"]
            q=json.loads((root/"receipts"/p.name).read_bytes())
            gid=int(p.stem)
            if not gid==r["nhl_game_id"]==s["nhl_game_id"]==q["nhl_game_id"]: raise ValueError("identity")
            if q["file_sha256"]!=hashlib.sha256(l.read_bytes()).hexdigest() or s["lock_sha256"]!=a["sha256"]: raise ValueError("link hash")
            d=s["official_payload"]
            if digest(d)!=s["source_sha256"] or d["id"]!=gid or d["gameType"]!=2 or d["gameState"]!="OFF": raise ValueError("official payload")
            if not dt(r["locked_utc"])<=dt(q["server_observed_utc"])<min(dt(r["official_start_utc"]),dt(d["startTimeUTC"])): raise ValueError("late lock")
            if r.get("staging_only") is not False: raise ValueError("staging")
            if set(s["periods"])!={"1","2","3"}: raise ValueError("periods")
            scores=[0,0]
            for period in d["summary"]["scoring"]:
                if period["periodDescriptor"]["periodType"]=="REG":
                    for goal in period["goals"]: scores[0 if goal["isHome"] else 1]+=1
            if scores!=[s["home_60"],s["away_60"]] or scores!=[sum(v[i] for v in s["periods"].values()) for i in range(2)]: raise ValueError("score")
            for key in ("base","shadow"):
                m=r[key]
                if len(m)!=41 or any(len(row)!=41 for row in m) or any(not math.isfinite(v) or v<0 for row in m for v in row) or abs(sum(map(sum,m))-1)>1e-12: raise ValueError("matrix")
            valid.append({"id":gid,"start":r["official_start_utc"],"lock":r,"result":s,"lock_sha256":a["sha256"],"result_sha256":b["sha256"]})
        except (ValueError,KeyError,TypeError,OSError,IndexError) as e: errors.append({"file":p.name,"error":str(e)})
    return sorted(valid,key=lambda x:(dt(x["start"]),x["id"])),errors
if __name__=="__main__":
    v,e=audit("data/maaliero22b")
    print(json.dumps({"integrity_passed":[x["id"] for x in v],"errors":e,"raw_inputs_independently_approved":False},indent=2))
