import csv,io,zipfile,requests,time,json,hashlib
from xg60_official import regulation_totals
from xg60_validate import validate_game
ids=[2026020431,2026020432,2026020433,2026020490,2026020491,2026020502,2026020529,2026020530]
def get(url):
    for i in range(4):
        r=requests.get(url,timeout=90,headers={"User-Agent":"Mozilla/5.0"})
        if r.status_code!=429:
            r.raise_for_status();return r.content
        time.sleep(60)
    raise RuntimeError("Rate limited")
raw=get("https://peter-tanner.com/moneypuck/downloads/shots_2026.zip")
z=zipfile.ZipFile(io.BytesIO(raw))
rows={g:[] for g in ids}
with z.open(next(n for n in z.namelist() if n.endswith(".csv"))) as f:
    for r in csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")):
        g=int(r["game_id"]);g=g if g>=1000000000 else g+2026*1000000
        if g in rows: rows[g].append(r)
report={"source_sha256":hashlib.sha256(raw).hexdigest(),"games":[]}
for g in ids:
    time.sleep(3)
    b=get(f"https://api-web.nhle.com/v1/gamecenter/{g}/play-by-play")
    t,goals,sog=regulation_totals(json.loads(b),g)
    item={"id":g,"official_sha256":hashlib.sha256(b).hexdigest(),"goals":goals,"sog":sog,"rows":len(rows[g])}
    try:
        item["xg60"]=validate_game(rows[g],t,goals,sog);item["status"]="accepted"
    except ValueError as e:
        item["status"]="rejected";item["reason"]=str(e)
    report["games"].append(item)
    print(json.dumps(item),flush=True)
    with open("xg60-live.json","w") as f:json.dump(report,f,indent=2)
