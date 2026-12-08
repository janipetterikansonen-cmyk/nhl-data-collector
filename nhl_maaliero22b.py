"""Maaliero22B probability core. No live locks are created by this module."""
import math

TARGET = 200
HOME_SCALE = 1.00869
AWAY_SCALE = 0.88508978
BASE = (1., .464305, .742094, .966152)
SHADOW = (1., 1., .9333, 1.1420, .9013)

def expected_goals(home_history, away_history):
    def means(history):
        rows = history[-30:]
        if len(rows) < 20:
            raise ValueError("Insufficient history")
        if any(not math.isfinite(v) or v < 0 for row in rows for v in row):
            raise ValueError("Invalid xG")
        return tuple(sum(row[i] for row in rows)/len(rows) for i in (0,1))
    hf, ha = means(home_history)
    af, aa = means(away_history)
    return (hf+aa)/2*HOME_SCALE, (af+ha)/2*AWAY_SCALE

def matrices(lh, la, odds, n=60):
    if not all(math.isfinite(x) and x > 0 for x in (lh,la)):
        raise ValueError("Invalid lambda")
    if len(odds)!=3 or not all(math.isfinite(x) and x>1 for x in odds):
        raise ValueError("Invalid odds")
    def poisson(l):
        p=[math.exp(-l)]
        for k in range(1,n+1):
            p.append(p[-1]*l/k)
        if abs(sum(p)-1)>1e-12:
            raise ValueError("Truncated tail")
        return p
    h,a=poisson(lh),poisson(la)
    def group(i,j):
        return 0 if i>j else 1 if i==j else 2
    def totals(m):
        t=[0.,0.,0.]
        for (i,j),v in m.items():
            t[group(i,j)]+=v
        return t
    raw={(i,j):x*y*BASE[min(abs(i-j),3)] for i,x in enumerate(h) for j,y in enumerate(a)}
    z=sum(raw.values())
    raw={k:v/z for k,v in raw.items()}
    implied=[1/x for x in odds]
    market=[x/sum(implied) for x in implied]
    own=totals(raw)
    target=[.9*m+.1*p for m,p in zip(market,own)]
    base={k:v*target[group(*k)]/own[group(*k)] for k,v in raw.items()}
    shadow={k:v*SHADOW[min(abs(k[0]-k[1]),4)] for k,v in base.items()}
    st=totals(shadow)
    shadow={k:v*target[group(*k)]/st[group(*k)] for k,v in shadow.items()}
    return base,shadow

def self_test():
    assert expected_goals([(3,3)]*30,[(3,3)]*30)==(3*HOME_SCALE,3*AWAY_SCALE)
    a,b=matrices(3.2,2.7,[2.1,4.2,3.0])
    assert abs(sum(a.values())-1)<1e-12
    assert abs(sum(b.values())-1)<1e-12
    for cmp in (lambda i,j:i>j,lambda i,j:i==j,lambda i,j:i<j):
        assert abs(sum(v for (i,j),v in a.items() if cmp(i,j))-sum(v for (i,j),v in b.items() if cmp(i,j)))<1e-12
    assert a!=b
    print("Probability core self-test passed; no live locks created")

if __name__=="__main__":
    self_test()
