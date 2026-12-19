"""NWS forecast snapshots. Only the publication step receives a GitHub token."""
import csv, gzip, hashlib, io, json, os, re, sys, time, urllib.request, zipfile
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BASE='https://api.weather.gov/'
UA='StationClimate-archive/1.0 (https://github.com/dsmichaud/climate-data)'
PRODUCTS={'hourly':'forecastHourly','periods':'forecast','grid':'forecastGridData'}
def now():
    return datetime.now(timezone.utc).replace(microsecond=0)
def iso(t):
    return t.astimezone(timezone.utc).isoformat().replace('+00:00','Z')
def dt(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'))
    if t.tzinfo is None: raise ValueError('Missing time zone')
    return t
def get(url):
    if not url.startswith(BASE): raise ValueError('Unexpected URL')
    req=urllib.request.Request(url,headers={'User-Agent':UA,'Accept':'application/geo+json','Accept-Encoding':'gzip'})
    with urllib.request.urlopen(req,timeout=16) as res:
        raw=res.read()
        if res.headers.get('Content-Encoding')=='gzip':raw=gzip.decompress(raw)
        received=now()
    p=json.loads(raw)['properties']
    return raw,p,received

def value(x):
    return x.get('value') if isinstance(x,dict) else x

def rows(station,meta,grid,kind,p,received):
    start=p.get('updateTime') or p.get('updated')
    zone=ZoneInfo(meta['tz'])
    result=[]
    for item in p['periods']:
        a,b=dt(item['startTime']),dt(item['endTime'])
        if b<=a or result and iso(a)<result[-1]['end_utc']:raise ValueError('Invalid or overlapping valid times')
        result.append(dict(station=station,grid=grid,product=kind,
            retrieved_utc=iso(received),updated_utc=iso(dt(start)) if start else '',
            generated_utc=p.get('generatedAt',''),start_utc=iso(a),end_utc=iso(b),
            local_start=a.astimezone(zone).isoformat(),local_end=b.astimezone(zone).isoformat(),
            lead_hours=round((a-received).total_seconds()/3600,4),period=item.get('name'),
            daytime=item.get('isDaytime'),temperature=value(item.get('temperature')),
            temperature_unit=item.get('temperatureUnit'),dewpoint=value(item.get('dewpoint')),
            dewpoint_unit=(item.get('dewpoint') or {}).get('unitCode'),
            rh_pct=value(item.get('relativeHumidity')),pop_pct=value(item.get('probabilityOfPrecipitation')),
            wind_speed=item.get('windSpeed'),wind_direction=item.get('windDirection'),
            short_forecast=item.get('shortForecast'),detailed_forecast=item.get('detailedForecast')))
    if not result or dt(result[-1]['end_utc'])<=received:raise ValueError('No future forecast')
    return result

def collect():
    stations=json.loads(Path(__file__).with_name('stations.json').read_text())
    stamp=now()
    output=Path('snapshots');output.mkdir(exist_ok=True)
    suffix=os.getenv('GITHUB_RUN_ID','local')+'-'+os.getenv('GITHUB_RUN_ATTEMPT','1')
    name='nws-'+stamp.strftime('%Y%m%dT%H%M%SZ')+'-'+suffix+'.zip'
    manifest={'schema':1,'started_utc':iso(stamp),'run':suffix,'stations':{}}
    tables={'hourly':[],'periods':[]}
    failures=[]
    with zipfile.ZipFile(output/name,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        def store(station,kind,url):
            raw,p,t=get(url)
            info=manifest['stations'][station]
            item={'source':url,'retrieved_utc':iso(t),'sha256':hashlib.sha256(raw).hexdigest()}
            if kind=='point':
                grid=f"{p['gridId']}/{p['gridX']},{p['gridY']}"
                if not re.fullmatch('[A-Z0-9]{3,4}/-?[0-9]+,-?[0-9]+',grid):raise ValueError('Unexpected grid')
                info['grid']=grid
                for key,field in PRODUCTS.items():
                    fallback=BASE+'gridpoints/'+grid+{'grid':'','periods':'/forecast','hourly':'/forecast/hourly'}[key]
                    pending.append((station,key,p.get(field) or fallback))
            elif kind=='grid':
                if not (p.get('temperature') or {}).get('values'):raise ValueError('Empty forecast grid')
                item['updated']=p.get('updateTime')
                item['valid_time']=p.get('validTimes')
            else:
                data=rows(station,stations[station],info['grid'],kind,p,t)
                item.update(count=len(data),updated=data[0]['updated_utc'],through=data[-1]['end_utc'])
                tables[kind].extend(data)
            z.writestr(station+'/'+kind+'.json',raw)
            info['products'][kind]=item
        pending=[]
        for station,meta in stations.items():
            manifest['stations'][station]={**meta,'products':{}}
            pending.append((station,'point',BASE+f"points/{meta['lat']:.4f},{meta['lon']:.4f}"))
        for attempt in range(3):
            retry=[]
            while pending:
                station,kind,url=pending.pop(0)
                try:
                    store(station,kind,url)
                    print(station,kind,'OK',flush=True)
                except Exception as e:
                    print(station,kind,type(e).__name__,str(e)[:120],flush=True)
                    if attempt<2:retry.append((station,kind,url))
                    else:failures.append([station,kind,str(e)[:180]])
                time.sleep(.55)
            if not retry:break
            time.sleep(5*(attempt+1));pending=retry
        for kind,table in tables.items():
            if not table:continue
            buf=io.StringIO(newline='')
            writer=csv.DictWriter(buf,fieldnames=table[0].keys())
            writer.writeheader();writer.writerows(table)
            z.writestr(kind+'.csv',buf.getvalue())
        manifest.update(finished_utc=iso(now()),failures=failures)
        z.writestr('manifest.json',json.dumps(manifest,indent=2))
    counts={k:sum(k in s['products'] for s in manifest['stations'].values()) for k in PRODUCTS}
    summary=f"{iso(stamp)} • {len(stations)} airports • {counts} • {len(tables['hourly'])} hourly rows • {len(tables['periods'])} day/night rows"
    print(summary)
    if 'GITHUB_STEP_SUMMARY' in os.environ:
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:print(summary,failures,file=f)
    if not sum(counts.values()):raise RuntimeError('No usable forecasts. No release created.')
    with zipfile.ZipFile(output/name) as z:
        if z.testzip():raise RuntimeError('ZIP integrity failure')
    if 'GITHUB_OUTPUT' in os.environ:
        with open(os.environ['GITHUB_OUTPUT'],'a') as f:
            print('file='+str(output/name),'tag='+stamp.strftime('nws-%Y-%m'),'missing='+str(len(failures)),sep='\n',file=f)

if __name__=='__main__':collect()
