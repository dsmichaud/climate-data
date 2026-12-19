"""Publish the midday NDFD sample using the exact historical pipeline."""
import json,sys
from datetime import datetime,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from apply import models,corrected
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'rebuild'))
from recover import recover,STATIONS

def build(info,rows):
    if not rows or len(info['reference'])!=1:
        raise ValueError(info)
    stations={}
    for s,m in models.items():
        stations[s]=dict(tz=STATIONS[s]['tz'],approved=m['approved'],raw=m['raw']['mae'],
                         adjusted=m['adjusted']['mae'],n=m['raw']['n'],hours=[])
    for s,ref,valid,h,t,*_ in sorted(rows):
        if not 0<h<=60.5:continue
        item=stations[s]
        local=datetime.fromisoformat(valid).astimezone(ZoneInfo(item['tz']))
        adj=corrected(dict(station=s,reference_utc=ref,local_valid=local.isoformat(),lead_hours=h,forecast_f=t))
        if (adj!='')!=item['approved']:raise ValueError((s,ref,h))
        item['hours'].append([valid,t,None if adj=='' else adj])
    for s,item in stations.items():
        times=[v[0] for v in item['hours']]
        if len(set(times))<12 or len(times)!=len(set(times)):raise ValueError(s)
    return dict(reference=info['reference'][0],source=info['key'],sha256=info['sha256'],stations=stations)

if __name__=='__main__':
    data=build(*recover(datetime.now(timezone.utc).date()))
    Path('latest.json').write_text(json.dumps(data,separators=(',',':'),allow_nan=False)+'\n')
    print(data['reference'],{k:len(v['hours']) for k,v in data['stations'].items()})
