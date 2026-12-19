"""Recover one midday NDFD temperature field sequence per UTC date, no interpolation."""
import csv, hashlib, io, json, os, re, sys, tempfile, time, urllib.request, zipfile
from datetime import date, datetime, timedelta, timezone
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

import eccodes as ec
from pyproj import Proj

UTC=timezone.utc
ROOT='https://noaa-ndfd-pds.s3.amazonaws.com/'
STATIONS=json.loads(Path(__file__).resolve().parents[1].joinpath('stations.json').read_text())
def iso(t):return t.astimezone(UTC).isoformat().replace('+00:00','Z')
def get(url):
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'StationClimate/1.0 (github.com/dsmichaud/climate-data)'}),timeout=45) as r:
                return r.read()
        except OSError:
            if n==2:raise
            time.sleep(2**n)

@lru_cache(maxsize=4)
def cells(nx,ny,scan,lon,lat,dx,dy,lov,p1,p2,radius):
    if scan not in (64,80):raise ValueError('Unsupported scan '+str(scan))
    proj=Proj(proj='lcc',lat_1=p1,lat_2=p2,lon_0=lov,lat_0=p1,R=radius)
    a,b=proj(lon,lat)
    out={}
    for s,m in STATIONS.items():
        x,y=proj(m['lon'],m['lat'])
        i,j=round((x-a)/dx),round((y-b)/dy)
        if not (0<=i<nx and 0<=j<ny):raise ValueError('Station outside grid')
        glon,glat=proj(a+i*dx,b+j*dy,inverse=True)
        col=nx-1-i if scan==80 and j%2 else i
        out[s]=(j*nx+col,round(glat,5),round(glon,5))
    return out

def unpack(raw):
    rows=[]
    with tempfile.TemporaryFile() as f:
        f.write(raw);f.seek(0)
        while (g:=ec.codes_grib_new_from_file(f)) is not None:
            try:
                def v(k):return ec.codes_get(g,k)
                def stamp(day,clock):
                    return datetime.strptime('%08d%04d'%(v(day),v(clock)),'%Y%m%d%H%M').replace(tzinfo=UTC)
                if (v('shortName'),v('units'),v('gridType'))!=('2t','K','lambert'):raise ValueError('Unexpected field')
                pts=cells(*(v(k) for k in 'Nx Ny scanningMode longitudeOfFirstGridPointInDegrees latitudeOfFirstGridPointInDegrees DxInMetres DyInMetres LoVInDegrees Latin1InDegrees Latin2InDegrees radius'.split()))
                ref=stamp('dataDate','dataTime');valid=stamp('validityDate','validityTime')
                lead=(valid-ref).total_seconds()/3600
                if not 0<lead<=192:raise ValueError('Unexpected lead')
                values=ec.codes_get_values(g)
                for s,(ix,lat,lon) in pts.items():
                    kelvin=float(values[ix])
                    if 180<kelvin<345:
                        rows.append((s,iso(ref),iso(valid),lead,round((kelvin-273.15)*1.8+32,2),lat,lon))
            finally:ec.codes_release(g)
    if not rows or len({(r[0],r[2]) for r in rows})!=len(rows):raise ValueError('Missing or duplicate forecasts')
    return rows

def recover(d):
    prefix=d.strftime('wmo/temp/%Y/%m/%d/YEUZ98_KWBN_%Y%m%d')
    info={'date':str(d),'errors':[]}
    try:
        root=ET.fromstring(get(ROOT+'?list-type=2&prefix='+prefix))
        choices=[]
        for entry in root.findall('{*}Contents'):
            key=entry.findtext('{*}Key')
            if not re.fullmatch(prefix+r'\d{4}',key):continue
            minute=int(key[-4:-2])*60+int(key[-2:])
            if 660<=minute<780:choices.append((abs(minute-707),key,int(entry.findtext('{*}Size'))))
        for _,key,size in sorted(choices)[:3]:
            try:
                raw=get(ROOT+key)
                if len(raw)!=size:raise ValueError('Truncated file')
                rows=unpack(raw)
                if any(r[1][:10]!=str(d) for r in rows):raise ValueError('Reference date mismatch')
                if len(rows)<12*len(STATIONS):raise ValueError('Short forecast')
                info.update(key=key,bytes=size,sha256=hashlib.sha256(raw).hexdigest(),rows=len(rows),reference=sorted({r[1] for r in rows}))
                return info,rows
            except Exception as e:info['errors'].append(key+' '+str(e)[:140])
        if not choices:info['errors'].append('No midday YEUZ98 object')
    except Exception as e:info['errors'].append(str(e)[:140])
    return info,[]

def run(start,end):
    from verify_obs import observations, summarize
    dates=[start+timedelta(days=i) for i in range((end-start).days+1)]
    if not 1<=len(dates)<=184:raise ValueError('Invalid range')
    meta={'start':str(start),'end':str(end),'source':ROOT,'stations':STATIONS,'days':[]}
    frames=[]
    with ProcessPoolExecutor(2) as pool:
        for info,rows in pool.map(recover,dates):
            meta['days'].append(info);frames.append(rows)
            if not rows or len(frames)%15==0:print(info['date'],len(rows),info['errors'][:1],flush=True)
    ok=sum(bool(r) for r in frames)
    if not ok:raise ValueError('No dates recovered')
    obs=observations(start,end,meta)
    out=io.StringIO(newline='');writer=csv.writer(out)
    writer.writerow('station reference_utc valid_utc lead_hours forecast_f grid_lat grid_lon local_valid observed_f observed_utc error_f source_key'.split())
    stats={}
    for info,rows in zip(meta['days'],frames):
        for row in rows:
            s,ref,t,h,temp,lat,lon=row
            local=datetime.fromisoformat(t).astimezone(ZoneInfo(STATIONS[s]['tz'])).isoformat()
            measurement=obs.get((s,t))
            val,when,err='','',''
            if measurement:
                val,when=measurement
                err=round(temp-val,2)
            writer.writerow([*row,local,val,when,err,info['key']])
            stats.setdefault((s,h),[]).append(err)
    meta.update(recovered=ok,requested=len(dates),rows=sum(map(len,frames)),matched=sum(x!='' for v in stats.values() for x in v))
    name=f'ndfd-{start}-{end}.zip'
    with zipfile.ZipFile(name,'w',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('temperatures.csv',out.getvalue())
        z.writestr('scores.csv',summarize(stats))
        z.writestr('manifest.json',json.dumps(meta,indent=2))
    print(name,ok,len(dates),meta['rows'],meta['matched'])
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a') as f:
            print('file='+name,file=f)
            print('coverage='+str(int(ok*100/len(dates))),file=f)
if __name__=='__main__':run(*map(date.fromisoformat,sys.argv[1:]))
