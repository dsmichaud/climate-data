"""Pair each target to the nearest unambiguous station report within 15 minutes."""
import csv,gzip,hashlib,io,math
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo

def observations(start,end,meta):
    from recover import get,iso,UTC,STATIONS
    obs={};audit=meta['observation_sources']={}
    for s,m in STATIONS.items():
        zone=ZoneInfo(m['tz'])
        for year in range(start.year,(end+timedelta(days=4)).year+1):
            if year>datetime.now(UTC).year:continue
            url=f'https://dsmichaud.github.io/climate/data/{s}/{year}.csv.gz'
            try:
                raw=get(url)
                if raw[:2]==b'\x1f\x8b':raw=gzip.decompress(raw)
                if not raw.startswith(b'station,valid,'):raise ValueError('Invalid header')
            except (OSError,ValueError) as e:
                audit[url]={'error':str(e)[:150]};continue
            audit[url]={'sha256':hashlib.sha256(raw).hexdigest()}
            for row in csv.DictReader(io.StringIO(raw.decode())):
                try:
                    val=float(row['tmpf'])
                    if not -80<val<135:continue
                    stamp=datetime.fromisoformat(row['valid']).replace(tzinfo=zone)
                except ValueError:continue
                if stamp.utcoffset()!=stamp.replace(fold=1).utcoffset():continue
                stamp=stamp.astimezone(UTC)
                hour=(stamp+timedelta(minutes=30)).replace(minute=0,second=0,microsecond=0)
                distance=abs((hour-stamp).total_seconds())
                if distance>900:continue
                k=s,iso(hour)
                if k not in obs or distance<obs[k][0]:obs[k]=(distance,val,iso(stamp))
    return {k:v[1:] for k,v in obs.items()}

def summarize(stats):
    out=io.StringIO(newline='');w=csv.writer(out)
    w.writerow(['station','lead_hours','forecasts','matched','bias_f','mae_f','rmse_f'])
    for (s,h),a in sorted(stats.items()):
        x=[v for v in a if v!=''];n=len(x)
        vals=[round(v,3) for v in (sum(x)/n,sum(map(abs,x))/n,math.sqrt(sum(r*r for r in x)/n))] if n else ['','','']
        w.writerow([s,h,len(a),n,*vals])
    return out.getvalue()
