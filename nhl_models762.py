import numpy as np
import pandas as pd
from scipy.stats import poisson
import argparse

def predict(r):
 g=np.arange(25); diff=g[:,None]-g; total=g[:,None]+g
 masks=[diff>0,diff==0,diff<0]; tm=[total<=5,total==6,total>=7]
 w=np.array([1,.464305,.742094,.966152])[np.minimum(abs(diff),3)]
 M=poisson.pmf(g,r.lambda_home)[:,None]*poisson.pmf(g,r.lambda_away)[None,:]*w; M/=M.sum()
 def norm(keys):
  a=1/np.array([r[k] for k in keys],float); return a/a.sum()
 Q=norm(['1','X','2']); o5=norm(['O55','U55'])[0]; o6=norm(['O65','U65'])[0]
 if o5<=o6: raise ValueError('inconsistent market totals')
 target=.9*Q+.1*np.array([M[m].sum() for m in masks]); base=M.copy()
 for m,v in zip(masks,target):base[m]*=v/base[m].sum()
 yield 'Maaliero',M,None,None
 for name,weight,draw in [('M90',0,False),('OU50',.5,False),('OU75',.75,False),('OU100',1,False),('OU50_draw5',.5,True)]:
  X=base.copy()
  if draw:
   m=masks[1]; q=base[m]*.95**total[m]; X[m]=q/q.sum()*base[m].sum()
  b5=base[total>=6].sum(); b6=base[total>=7].sum(); p5=(1-weight)*b5+weight*o5;p6=(1-weight)*b6+weight*o6
  if p5<=p6:p5,p6=b5,b6
  t=np.array([1-p5,p5-p6,p6])
  for _ in range(60):
   for m,v in zip(tm,t):X[m]*=v/X[m].sum()
   for m,v in zip(masks,target):X[m]*=v/X[m].sum()
  yield name,X,target,t

def run(path,out):
 d=pd.read_csv(path); rows=[]; grids=[];g=np.arange(25);diff=g[:,None]-g;total=g[:,None]+g
 for _,r in d.iterrows():
  for name,X,target,t in predict(r):
   p=np.array([X[diff>0].sum(),X[diff==0].sum(),X[diff<0].sum()]);q=np.array([X[total<=5].sum(),X[total==6].sum(),X[total>=7].sum()]); assert np.isfinite(X).all() and (X>=0).all() and abs(X.sum()-1)<1e-12
   h,a=np.unravel_index(X.argmax(),X.shape)
   rows.append(dict(fixture_id=r.fixture_id,home=r.home,away=r.away,model=name,p1=p[0],px=p[1],p2=p[2],over55=q[1]+q[2],over65=q[2],top_score=f'{h}-{a}',top_probability=X.max(),error_1x2=0 if target is None else abs(p-target).max(),error_ou=0 if t is None else abs(q-t).max(),status='technical_test_not_locked'))
   grids.append(dict(fixture_id=r.fixture_id,model=name,grid=X))
 z=pd.DataFrame(rows);z.to_csv(out,index=False);np.savez_compressed(out+'.npz',grids=np.stack([x['grid'] for x in grids]),fixture_id=[x['fixture_id'] for x in grids],model=[x['model'] for x in grids]);print(z.groupby('model').agg(n=('model','size'),error_1x2=('error_1x2','max'),error_ou=('error_ou','max')).to_string());print(z[z.home=='DET'].to_string(index=False))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('output');a=p.parse_args();run(a.input,a.output)
