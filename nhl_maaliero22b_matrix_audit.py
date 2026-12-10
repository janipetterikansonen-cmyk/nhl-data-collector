import math
def verify(r):
    def poisson(l):
        if not math.isfinite(l) or l<=0: raise ValueError("lambda")
        p=[math.exp(-l)]
        for i in range(1,41): p.append(p[-1]*l/i)
        return p
    h,a=poisson(r["lambda_home"]),poisson(r["lambda_away"])
    cells=[(i,j,(i>j)-(i<j),h[i]*a[j]*[1,.464305,.742094,.966152][min(abs(i-j),3)]) for i in range(41) for j in range(41)]
    sums={g:sum(v for i,j,k,v in cells if k==g) for g in (-1,0,1)}
    total=sum(sums.values())
    odds={g:1/float(r["odds"][key]) for g,key in [(1,"153:153"),(0,"153:154"),(-1,"153:155")]}
    ot=sum(odds.values())
    targets={g:.9*odds[g]/ot+.1*sums[g]/total for g in sums}
    base=[(i,j,g,v*targets[g]/sums[g]) for i,j,g,v in cells]
    shadow=[(i,j,g,v*[1,1,.9333,1.142,.9013][min(abs(i-j),4)]) for i,j,g,v in base]
    ss={g:sum(v for i,j,k,v in shadow if k==g) for g in sums}
    for i,j,g,v in base:
        if abs(r["base"][i][j]-v)>1e-12: raise ValueError("base matrix mismatch")
    for i,j,g,v in shadow:
        if abs(r["shadow"][i][j]-v*targets[g]/ss[g])>1e-12: raise ValueError("shadow matrix mismatch")
    return True

def audit(root):
    from pathlib import Path
    from nhl_maaliero22b_audit import envelope
    passed=[]; errors=[]
    for p in sorted((Path(root)/"locks").glob("*.json")):
        try:
            verify(envelope(p)["record"])
            passed.append(int(p.stem))
        except (ValueError,KeyError,TypeError,IndexError,ArithmeticError,OSError) as e:
            errors.append({"file":p.name,"error":str(e)})
    return {"matrix_passed":passed,"errors":errors}
if __name__=="__main__":
    import json
    report=audit("data/maaliero22b")
    print(json.dumps(report))
    if report["errors"]: raise SystemExit(1)
