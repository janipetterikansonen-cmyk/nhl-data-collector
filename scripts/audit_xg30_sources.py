"""Read-only retrospective source comparison, no odds or locks."""
import csv,io,zipfile,collections,hashlib,json,requests,math
from pathlib import Path
def get(url):
    r=requests.get(url,timeout=(20,180));r.raise_for_status();return r.content
def norm(t): return {"NJ":"NJD","SJ":"SJS","LA":"LAK","TB":"TBL","MON":"MTL"}.get(t,t)
def main():
    raw=get("https://moneypuck.com/moneypuck/playerData/careers/gameByGame/all_teams.csv")
    games={}
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        g=int(r["gameId"])
        if r["situation"]=="all" and r["playoffGame"]=="0" and str(g)[:4] in ("2025","2026"):
            games[g,norm(r["team"])]=(r["gameDate"],float(r["xGoalsFor"]),float(r["xGoalsAgainst"]))
    shots=collections.defaultdict(lambda:[0.,0.]); hashes={}
    for year in (2025,2026):
        b=get(f"https://peter-tanner.com/moneypuck/downloads/shots_{year}.zip");hashes[str(year)]=hashlib.sha256(b).hexdigest()
        z=zipfile.ZipFile(io.BytesIO(b)); names=[n for n in z.namelist() if n.endswith(".csv")];assert len(names)==1
        with z.open(names[0]) as f:
            for r in csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")):
                g=int(r["game_id"]);g=g if g>=1000000000 else g+year*1000000
                t=norm(r["teamCode"]);p=int(r["period"])
                if (g,t) not in games or p not in (1,2,3,4):continue
                x=float(r["xGoal"]);assert math.isfinite(x) and x>=0
                shots[g,t][0]+=x
                if p<=3:shots[g,t][1]+=x
    teams=collections.defaultdict(list); bygame=collections.defaultdict(list)
    for (g,t),v in games.items():bygame[g].append(t)
    for g,ts in bygame.items():
        if len(ts)!=2:continue
        for t,o in (ts,ts[::-1]):
            day,a,aa=games[g,t]
            teams[t].append((day,g,a,aa,shots.get((g,t)),shots.get((g,o))))
    audit=json.loads(Path("data/audit/xg60-validation-strata-20261216.json").read_text())
    verified={r["id"]:r for r in audit["records"]}
    out=[]
    for t,rows in sorted(teams.items()):
        w=sorted(rows)[-30:]
        if len(w)!=30 or any(r[4] is None or r[5] is None for r in w):
            out.append({"team":t,"status":"incomplete","ids":[r[1] for r in w]});continue
        out.append({"team":t,"status":"source_comparison","ids":[r[1] for r in w],"last_date":w[-1][0],"A":[sum(r[i] for r in w)/30 for i in (2,3)],"B":[sum(r[i][0] for r in w)/30 for i in (4,5)],"C":[sum(r[i][1] for r in w)/30 for i in (4,5)]})
    for t in out:
        ids=t["ids"]
        counts={"A":0,"B_new":0,"B_old":0,"C":0,"not_audited":0}
        for g in ids:
            r=verified.get(g)
            k="not_audited" if r is None else ("A" if r["new"] and r["old"]=="accepted" else "B_new" if r["new"] else "B_old" if r["old"]=="accepted" else "C")
            counts[k]+=1
        t["audit_coverage"]=counts
    print(json.dumps({"coverage":[{"team":t["team"],**t["audit_coverage"]} for t in out],"unique_window_games":len({g for t in out for g in t["ids"]}),"unique_audited_window_games":len({g for t in out for g in t["ids"] if g in verified})}),flush=True)
    Path("xg30-sources.json").write_text(json.dumps({"team_sha256":hashlib.sha256(raw).hexdigest(),"shot_sha256":hashes,"teams":out,"limitation":"Retrospective current source versions; no official schedule or shot completeness verification, not prospective validation."},indent=2))
if __name__=="__main__":main()
