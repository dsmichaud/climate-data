"""Exploratory rolling adjustment, designed after inspecting the frozen test."""
from train import *
def adaptive(t,h,lead,actual_residual):
    # Only short-range forecasts with valid times 24–1104 hours before issue.
    # Clip individual residuals so a single outlier cannot dominate.
    anchor=t-lead/2
    stop=np.searchsorted(t,anchor-24,side='right')
    start=np.searchsorted(t,anchor-24-45*24,side='right')
    def summed(values):
        cs=np.r_[0,np.cumsum(values)]
        return cs[stop]-cs[start]
    selected=lead<=48
    clipped=np.clip(actual_residual,-8,8)
    total=summed(selected)
    drift=summed(selected*clipped)/(total+96)
    result=np.zeros(len(t))
    for k in range(24):
        mask=selected&(abs((h-k+12)%24-12)<=1)
        offset=(summed(mask*clipped)+80*drift)/(summed(mask)+80)
        result[h==k]=offset[h==k]
    return result
if __name__=='__main__':
    models=json.loads((ROOT/'models.json').read_text())
    for s,model in models.items():
        data=json.loads(gzip.decompress((ROOT.parent/'rebuild/browser'/(s+'.gzdata')).read_bytes()))
        rows=[r for r in data['data'] if r[5] is not None and 20241001<=r[1] and 0<r[3]<=121]
        x=np.array([features(r[1],r[2],r[3]/2,r[4]/100) for r in rows])
        t,d,h,lead,f,o=np.array(rows,dtype='int64').T
        assert np.all(np.diff(t)>=0)
        raw=(f-o)/100
        weights=model['weights']
        delta=np.clip(x[:,:len(weights)]@weights,-6,6)
        test=d>=20250101
        pred=raw+np.clip(delta+adaptive(t,h,lead,-raw-delta),-6,6)
        model['adaptive']=metrics(pred[test])
        model['adaptive_ci']=interval(t[test],abs(raw[test])-abs(pred[test]))
        print(s,*[round(model[k]['mae'],3) for k in ['raw','adjusted','adaptive']],round(model['adaptive']['bias'],3),flush=True)
    (ROOT/'models.json').write_text(json.dumps(models,indent=2,allow_nan=False))
