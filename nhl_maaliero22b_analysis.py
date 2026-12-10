"""Final paired analysis of the first 200 independently approved games."""
import math,json,statistics,heapq
from nhl_maaliero22b_stop import approved
def analyze(rows):
    if len({r["id"] for r in rows})<200: raise ValueError("200 unique approved games required")
    rows=rows[:200]
    out={}
    for k in ("base","shadow"):
        losses=[]; pred=[0.0]*3; obs=[0]*3; margins=[0.0]*5; actual=[0]*5; hits={n:0 for n in (16,32,64)}
        for r in rows:
            h,a=r["result"]["home_60"],r["result"]["away_60"]; m=r["lock"][k]
            losses.append(-math.log(m[h][a]))
            obs[0 if h>a else 1 if h==a else 2]+=1; actual[min(4,abs(h-a))]+=1
            for i,row in enumerate(m):
                for j,p in enumerate(row):
                    pred[0 if i>j else 1 if i==j else 2]+=p; margins[min(4,abs(i-j))]+=p
        for a,b in zip(rows[::2],rows[1::2]):
            def scores(r):
                return sorted(((p,i,j) for i,row in enumerate(r["lock"][k]) for j,p in enumerate(row)),key=lambda x:(-x[0],x[1],x[2]))[:64]
            top=heapq.nsmallest(64,((-p*q,i,j,u,v) for p,i,j in scores(a) for q,u,v in scores(b)))
            target=(a["result"]["home_60"],a["result"]["away_60"],b["result"]["home_60"],b["result"]["away_60"])
            for n in hits: hits[n]+=any(t[1:]==target for t in top[:n])
        out[k]={"logloss":statistics.mean(losses),"losses":losses,"1x2_expected":pred,"1x2_observed":obs,"margin_expected":margins,"margin_observed":actual,"pair_hits":hits}
    d=[b-a for a,b in zip(out["base"].pop("losses"),out["shadow"].pop("losses"))]
    mean=statistics.mean(d); se=statistics.stdev(d)/math.sqrt(len(d))
    out["paired_shadow_minus_base"]={"mean":mean,"approx_95_ci":[mean-1.972*se,mean+1.972*se]}
    return out
if __name__=="__main__":
    rows,errors=approved("data/maaliero22b")
    print(json.dumps(analyze(rows),indent=2))
