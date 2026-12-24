import json,math
from pathlib import Path
import numpy as np
from scipy.optimize import brentq

RESULTS_DIR = str(Path(__file__).resolve().parents[2] / 'results' / 'baseline')
Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)
def kelly(p):return max(0,2*p-1)
def g(p,f):return p*math.log1p(f)+(1-p)*math.log1p(-f)
def ror(mu,v,B):return 1 if mu<=0 else math.exp(-2*mu*B/v)
def trajectories(p=.51,n=60000,h=500):
 seed=9126;rng=np.random.default_rng(seed)
 F=np.array([.02,.05,.10]);log=np.zeros((3,n));peak=log.copy();m=log.copy();d=log.copy()
 for _ in range(h):
  log+=np.where(rng.random(n)<p,np.log1p(F)[:,None],np.log1p(-F)[:,None])
  peak=np.maximum(peak,log);m=np.minimum(m,log);d=np.minimum(d,log-peak)
 out=[]
 for j,f in enumerate(F):
  a=np.mean(m[j]<math.log(.5));b=np.mean(d[j]<math.log(.5))
  out.append(dict(f=f,ev=(2*p-1)*f,log=g(p,f),p_half=a,se_half=math.sqrt(a*(1-a)/n),p_draw50=b,se_draw=math.sqrt(b*(1-b)/n),p_loss=np.mean(log[j]<0),median=np.exp(np.median(log[j]))))
 return dict(n=n,h=h,p=p,seed=seed,values=out)
def rck(alpha,beta,p=.55):
 lam=math.log(beta)/math.log(alpha)
 phi=lambda f:p*math.expm1(-lam*math.log1p(f))+(1-p)*math.expm1(-lam*math.log1p(-f))
 f=brentq(phi,1e-10,kelly(p)) if phi(kelly(p))>0 else kelly(p)
 return dict(alpha=alpha,beta=beta,lam=lam,half_bound=.5**lam,f=f,log=g(p,f),residual=phi(f))
def general():
 x=np.array([-2,-1,0,1,1.5,2]);p=np.array([.04,.40,.08,.38,.06,.04])
 assert abs(sum(p)-1)<1e-12
 der=lambda f:(p*x/(1+f*x)).sum()
 f=brentq(der,0,.5-1e-9)
 return dict(x=x.tolist(),p=p.tolist(),mean=p@x,f=f,g=p@np.log1p(f*x),residual=der(f))
def result():
 w=np.array([100,140,98,110]);dist=1-w/np.maximum.accumulate(w)
 r=dict(K1={'p_est':.55,'p_true':.51,'full':kelly(.55),'half':kelly(.55)/2,'true':kelly(.51),'correct':[g(.55,f) for f in [.1,.05]],'misspecified':[g(.51,f) for f in [.1,.05]],'oracle':g(.51,.02)},K2={'from_start':1-w.min()/w[0],'drawdown':max(dist),'variance':2*1.3+2*.5},paths=trajectories(),general=general(),rck=[rck(.7,.1),rck(.8,.05)])
 r['k_table']=[[k,2*k-k*k]+[a**(2/k-1) if k<2 else 1 for a in [.5,.2]] for k in [.25,.5,.75,1,1.25,1.5,2,2.5]]
 r['diffusion']=[[b]+[ror(.01,v,b) for v in [.9999,1.303,1.341]] for b in [100,200,300,400]]
 r['N0']=[[mu,1.303/mu**2,1e6*mu**2/1.303] for mu in [.005,.01,.015,.02,.06]]
 r['multi']=[[v,c,n,v/(v+(n-1)*c),n*v/(v+(n-1)*c)] for v,c in [(1.341,.495),(1.295,.478),(1.26,.50)] for n in [2,3,4]]
 r['robust']=[[lo,hi,kelly(lo),g(lo,kelly(lo))] for lo,hi in [(.51,.55),(.49,.57)]]
 r['beta_prior_50_50']=[[n,(.55*n+50)/(n+100),kelly((.55*n+50)/(n+100))] for n in [20,100,1000]]
 r['grid']=[[f,g(.51,f)] for f in [0,.01,.02,.03,.05,.10]]
 r['B2']=[(10-3)/150,(10/100-3/50)/2]
 return r
if __name__=='__main__':
 out=result()
 Path(RESULTS_DIR + '/risk.json').write_text(json.dumps(out,indent=2));print(out['paths'],out['general'],out['rck'],out['k_table'])
