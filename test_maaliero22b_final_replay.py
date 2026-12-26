"""Offline regression: real Maaliero22B analysis and finalization on synthetic matches."""
import itertools, json, math, statistics, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from nhl_maaliero22b_finalize import finalize
from nhl_maaliero22b_analysis import analyze

def support(matrix):
    return [(i,j,p) for i,row in enumerate(matrix) for j,p in enumerate(row) if p>0]

def joint(a,b):
    # Independent exhaustive enumeration of all supported pairs, not top-k truncation.
    return sorted(((p*q,(i,j,u,v)) for i,j,p in support(a) for u,v,q in support(b)),
                  key=lambda z:(-z[0],z[1]))

def synthetic_rows():
    scores=[(0,0),(0,1),(1,0),(1,1),(2,0),(0,2),(2,1),(1,2),(3,0),(0,3),(4,1),(1,5)]
    rows=[]
    for i in range(201):
        matrices={}
        for name,offset in (("base",0),("shadow",5)):
            weights=[((j*7+i*3+offset)%13)+1 for j in range(len(scores))]
            matrix=[[0.0]*41 for _ in range(41)]
            for (h,a),w in zip(scores,weights):
                matrix[h][a]=w/sum(weights)
            matrices[name]=matrix
        rows.append({"id":9900000000+i,"lock_sha256":f"test_lock_{i}","result_sha256":f"test_result_{i}","lock":matrices,"result":{"home_60":0,"away_60":0}})
    ranks=[1,16,17,32,33,64,65,125]
    for j in range(100):
        a,b=rows[2*j:2*j+2]
        target=joint(a["lock"]["base"],b["lock"]["base"])[ranks[j%len(ranks)]-1][1]
        a["result"]={"home_60":target[0],"away_60":target[1]}
        b["result"]={"home_60":target[2],"away_60":target[3]}
    return rows

def reference(rows,name):
    outcomes=[0]*3
    predictions=[0.0]*3
    observed_margin=[0]*5
    predicted_margin=[0.0]*5
    losses=[]
    hits={str(n):0 for n in (16,32,64)}
    def ix(h,a):return {1:0,0:1,-1:2}[(h>a)-(h<a)]
    for row in rows:
        h,a=row["result"]["home_60"],row["result"]["away_60"]
        m=row["lock"][name]
        outcomes[ix(h,a)]+=1
        observed_margin[min(4,abs(h-a))]+=1
        losses.append(-math.log(m[h][a]))
        for i,j,p in support(m):
            predictions[ix(i,j)]+=p
            predicted_margin[min(4,abs(i-j))]+=p
    for i in range(0,len(rows),2):
        a,b=rows[i:i+2]
        target=tuple(r["result"][x] for r in (a,b) for x in ("home_60","away_60"))
        order=[t for _,t in joint(a["lock"][name],b["lock"][name])]
        rank=order.index(target)+1
        for n in hits:hits[n]+=rank<=int(n)
    return {"logloss":statistics.mean(losses),"1x2_expected":predictions,"1x2_observed":outcomes,"margin_expected":predicted_margin,"margin_observed":observed_margin,"pair_hits":hits},losses

class FinalReplay(unittest.TestCase):
    def test_real_analysis_and_immutable_replay(self):
        rows=synthetic_rows()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/"audit"/"final_200.json"
            with patch("nhl_maaliero22b_finalize.approved",return_value=(rows[:199],[])):
                self.assertFalse(finalize(root));self.assertFalse(p.exists())
            with patch("nhl_maaliero22b_finalize.approved",return_value=(rows,[])):
                self.assertTrue(finalize(root))
                original=p.read_bytes()
                report=json.loads(original)
                self.assertEqual([x["id"] for x in report["cohort"]],[r["id"] for r in rows[:200]])
                base,bl=reference(rows[:200],"base")
                shadow,sl=reference(rows[:200],"shadow")
                for name,expected in (("base",base),("shadow",shadow)):
                    got=report["analysis"][name]
                    self.assertAlmostEqual(got["logloss"],expected["logloss"],places=12)
                    for key in ("1x2_expected","margin_expected"):
                        for x,y in zip(got[key],expected[key]):self.assertAlmostEqual(x,y,places=10)
                    for key in ("1x2_observed","margin_observed","pair_hits"):
                        self.assertEqual(got[key],expected[key])
                d=[s-b for s,b in zip(sl,bl)]
                mean=statistics.mean(d)
                se=statistics.stdev(d)/math.sqrt(200)
                paired=report["analysis"]["paired_shadow_minus_base"]
                self.assertAlmostEqual(paired["mean"],mean,places=12)
                for x,y in zip(paired["approx_95_ci"],(mean-1.972*se,mean+1.972*se)):
                    self.assertAlmostEqual(x,y,places=12)
                print("Independent oracle: 200 chronological synthetic rows, 100 pairs, logloss, aggregate 1X2 and margins, top16/32/64 all match.")
                self.assertTrue(finalize(root))
                self.assertEqual(p.read_bytes(),original)
                changed=json.loads(original)["analysis"]
                changed["base"]["logloss"]+=0.01
                with patch("nhl_maaliero22b_finalize.analyze",return_value=changed):
                    with self.assertRaisesRegex(ValueError,"Final report differs"):finalize(root)
                self.assertEqual(p.read_bytes(),original)
            with patch("nhl_maaliero22b_finalize.approved",return_value=(rows,["TEST_ONLY archive error"])):
                with self.assertRaisesRegex(ValueError,"Archive audit errors"):finalize(root)
            self.assertEqual(p.read_bytes(),original)

if __name__=="__main__":unittest.main(verbosity=2)
