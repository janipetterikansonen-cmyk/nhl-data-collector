import json, hashlib, math
from pathlib import Path
from nhl_maaliero22b import matrices
raw=Path("data/maaliero22b/imports/Maaliero22B_lukitus_20261130.json").read_bytes()
assert hashlib.sha256(raw).hexdigest()=="cdc95e5bc891c0f4bb7b1c5db00e62745785d85cb890f9214af96531b235ca04"
d=json.loads(raw)
axis=d["score_axis"]
assert axis==list(range(41)) and len(d["games"])==9
count=0
worst=0
for g in d["games"]:
    models=matrices(g["lambda_home"],g["lambda_away"],[o["price"] for o in g["odds"]["153"]],n=40)
    for name,m in zip(("base","shadow"),models):
        old=g[name]
        assert len(old)==41 and all(len(row)==41 for row in old)
        delta=max(abs(m[i,j]-old[i][j]) for i in axis for j in axis)
        assert delta<1e-12,(g["nhl_game_id"],name,delta)
        assert abs(sum(m.values())-1)<1e-12
        worst=max(worst,delta)
        count+=41*41
    print(g["nhl_game_id"],"PASS")
print("Compared probabilities:",count,"Maximum absolute difference:",worst)
