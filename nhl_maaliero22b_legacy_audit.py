import json, hashlib, math
from pathlib import Path
from nhl_maaliero22b_audit import digest,dt
def audit_legacy(root):
    root=Path(root)/"imports"
    raw=(root/"Maaliero22B_lukitus_20261130.json").read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    if sha!="cdc95e5bc891c0f4bb7b1c5db00e62745785d85cb890f9214af96531b235ca04": raise ValueError("legacy snapshot hash")
    games=json.loads(raw)["games"]
    results=json.loads((root/"results_20261130.json").read_bytes())
    lookup={r["nhl_game_id"]:r for r in results}
    if len(games)!=9 or len(results)!=9 or len(lookup)!=9 or len({g["nhl_game_id"] for g in games})!=9: raise ValueError("legacy count")
    rows=[]
    for g in games:
        gid=g["nhl_game_id"]; r=lookup[gid]; d=r["official_payload"]
        if r["original_snapshot_sha256"]!=sha or digest(d)!=r["source_sha256"] or d["id"]!=gid or d["gameType"]!=2 or d["gameState"]!="OFF": raise ValueError("legacy source")
        if not dt(g["locked_utc"])<dt(d["startTimeUTC"]) or dt(g["start_utc"])!=dt(d["startTimeUTC"]): raise ValueError("legacy late lock")
        score=[0,0]
        for p in d["summary"]["scoring"]:
            if p["periodDescriptor"]["periodType"]=="REG":
                for goal in p["goals"]: score[0 if goal["isHome"] else 1]+=1
        if score!=[r["home_60"],r["away_60"]]: raise ValueError("legacy score")
        for k in ("base","shadow"):
            m=g[k]
            if len(m)!=41 or any(len(row)!=41 for row in m) or any(not math.isfinite(v) or v<0 for row in m for v in row) or abs(sum(map(sum,m))-1)>1e-12: raise ValueError("legacy matrix")
        rows.append({"id":gid,"start":g["start_utc"],"lock":g,"result":r,"lock_sha256":digest(g),"result_sha256":digest(r)})
    return rows
if __name__=="__main__":
    print(json.dumps({"legacy_integrity_passed":[r["id"] for r in audit_legacy("data/maaliero22b")],"raw_inputs_independently_approved":False}))
