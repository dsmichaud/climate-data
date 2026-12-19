"""From repository root: python forecast/bias/train.py (NumPy)."""
import gzip,json
from pathlib import Path
import numpy as np
from model import features
ROOT=Path(__file__).resolve().parent
def metrics(errors):
    return dict(n=len(errors),bias=np.mean(errors),mae=np.mean(abs(errors)),rmse=np.mean(errors**2)**.5,large=np.mean(abs(errors)>=5))
def fit(x,y,k):
    x=x[:,:k];weights=np.ones(len(x))
    for _ in range(6):
        a=x.T*weights
        coef=np.linalg.solve(a@x+150*np.eye(k),a@y)
        weights=np.minimum(1,2.5/np.maximum(.001,abs(y-x@coef)))
    return coef
def interval(times,changes):
    # Resample whole calendar weeks, preserving all pairs within each block.
    weeks=(times//168).astype(int)
    _,i=np.unique(weeks,return_inverse=True)
    sums=np.bincount(i,weights=changes);n=np.bincount(i)
    ix=np.random.default_rng(791).integers(len(n),size=(2500,len(n)))
    return list(np.quantile(sums[ix].sum(axis=1)/n[ix].sum(axis=1),[.025,.975]))
def run(path):
    rows=[r for r in json.loads(gzip.decompress(path.read_bytes()))['data'] if r[5] is not None and 0<r[3]<=121 and r[0]-r[3]/2>=0]
    x=np.array([features(r[1],r[2],r[3]/2,r[4]/100) for r in rows])
    t,local,h,lead,f,o=np.array(rows,dtype='int64').T
    y=(o-f)/100
    # Leave a three-day gap before each boundary; even the longest lead clears it.
    train=local<20231229
    valid=(local>=20240101)&(local<20241229)
    refit=local<20241229
    test=local>=20250101
    assert np.max(t[train])<np.min(t[valid]-lead[valid]/2)-1
    assert np.max(t[refit])<np.min(t[test]-lead[test]/2)-1
    options={}
    for name,k in [('constant',1),('season_hour',35),('weather',x.shape[1])]:
        c=fit(x[train],y[train],k)
        options[name]=(metrics(np.clip(x[valid,:k]@c,-6,6)-y[valid])['mae'],k)
    name=min(options,key=lambda k:options[k][0])
    val,k=options[name]
    base=np.mean(abs(y[valid]))
    c=fit(x[refit],y[refit],k).round(10)
    raw=-y[test];adj=raw+np.clip(x[test,:k]@c,-6,6)
    # Require a 1% validation gain and a positive lower bound for test gain before live display.
    ci=interval(t[test],abs(raw)-abs(adj))
    approved=bool(val<=.99*base and ci[0]>0)
    report=dict(model=name,weights=c.tolist(),validation_raw=base,validation_adjusted=val,
        raw=metrics(raw),adjusted=metrics(adj),mae_gain_ci=ci,approved=approved,
        last_date=int(max(local[test])),first_date=int(min(local[test])))
    print(path.stem,name,approved,'validation %+.2f%%'%(100*(1-val/base)),len(raw),
       'MAE %.3f %.3f (%+.1f%%)'%(np.mean(abs(raw)),np.mean(abs(adj)),100*(1-np.mean(abs(adj))/np.mean(abs(raw)))),
       'bias %+.2f %+.2f'%(np.mean(raw),np.mean(adj)), 'CI %.3f %.3f'%tuple(ci),flush=True)
    return report
if __name__=='__main__':
    result={p.stem:run(p) for p in sorted((ROOT.parent/'rebuild/browser').glob('*.gzdata'))}
    assert len(result)==13
    (ROOT/'models.json').write_text(json.dumps(result,indent=2,allow_nan=False))
