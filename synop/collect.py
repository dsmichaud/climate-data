"""Rolling DWD land SYNOP feed. Raw batches are cached only on the runner."""
import concurrent.futures, datetime as dt, gzip, json, os, re, time, urllib.request
from pathlib import Path

ROOT='https://opendata.dwd.de/weather/weather_reports/synoptic/international/'
CACHE=Path('batches')
def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(url,timeout=20) as r:return r.read()
        except OSError:
            if i==2: raise
            time.sleep(i+1)

def download(name):
    file=CACHE/name
    if not file.exists():
        try:file.write_bytes(get(ROOT+name))
        except OSError:return None
    return file.read_bytes().decode('ascii','replace')

def snow_depth(a):
    """Snow on the ground in cm, from group 4E'sss of section 3. 0 is ice, a trace or patches. None when not reported."""
    if '333' not in a:return None
    for x in a[a.index('333')+1:]:
        if x in ('444','555') or x.startswith('222'):break
        # The groups run in order, so a later group that happens to start with 4 (after 5 or more) is something else.
        if x[:1] in '56789' and len(x)==5:break
        if re.fullmatch(r'4[0-9/]\d{3}',x):
            sss=int(x[2:])
            return None if sss in (0,999) else 0 if sss>=997 else sss
    return None

def decode(text,now):
    # Only land reports with an explicit AAXX time group. Never use the
    # bulletin's arrival time for late transmissions and corrections.
    for block in text.split('\x03'):
        for part in re.split(r'\bAAXX\b',block)[1:]:
            head=re.match(r'\s*(\d\d)(\d\d)([0134/])\s+',part)
            if not head:continue
            day,hour,unit=head.groups()
            if int(hour)>23:continue
            stamp=now.replace(hour=int(hour),minute=0,second=0,microsecond=0)
            if stamp>now:stamp-=dt.timedelta(days=1)
            if stamp.day!=int(day):continue
            for msg in part[head.end():].split('=')[:-1]:
                a=msg.split()
                if len(a)<4 or not re.fullmatch(r'\d{5}',a[0]) or not all(re.fullmatch('[0-9/]{5}',x) for x in a[1:3]):continue
                groups={};depth=snow_depth(a)
                for x in a[3:]:
                    if x in ('333','444','555') or x.startswith('222'):break
                    if re.fullmatch(r'\d{5}',x):groups.setdefault(x[0],x)
                def temp(k):
                    x=groups.get(k)
                    if x and x[1] in '01':return round(32+(1 if x[1]=='0' else -1)*int(x[2:])*.18,1)
                t,d=temp('1'),temp('2')
                if t is not None and not -135<=t<=140:t=None
                if d is not None and (not -150<=d<=100 or t is not None and d>t+2):d=None
                p=groups.get('4')
                if p:
                    p=int(p[1:])/10
                    # Reject 4a3hhh geopotential groups and invalid pressures.
                    if p<100:p+=1000
                    if not 900<=p<=1090:p=None
                w=a[2][3:]
                if w=='99':w=groups.get('0','')[2:] if groups.get('0','').startswith('00') else ''
                w=round(int(w)*(1.150779 if unit in '34' else 2.236936),1) if w.isdigit() and unit!='/' else None
                if w is not None and w>220:w=None
                if any(x is not None for x in (t,d,p,w)):
                    # Depth is last and only there when reported, so older readers of these rows are unaffected.
                    yield a[0],int(stamp.timestamp()),[t,d,p,w]+([depth] if depth is not None else [])

def catalog(stations,ghcn):
    ids={}
    for line in ghcn.splitlines():
        wmo=line[80:85].strip()
        if len(wmo)==5 and wmo.isdigit():ids.setdefault(wmo,[]).append(line)
    out={}
    for s in stations:
        code=s['identifiers'].get('wmo')
        if not code or not s.get('country'):continue
        loc=s['location']
        lat,lon=loc['latitude'],loc['longitude']
        if lat is None or lon is None:continue
        matches=[x[:11] for x in ids.get(code,[]) if abs(float(x[12:20])-lat)<.12 and (abs(float(x[21:30])-lon)<.16 or abs(lat)==90)]
        name=s['name'].get('en') or next(iter(s['name'].values()),code)
        out[code]=[name,s['country'],lat,lon,loc.get('elevation'),s.get('timezone'),s['identifiers'].get('icao'),matches[0] if len(matches)==1 else None,s.get('region')]
    return out

def main():
    now=dt.datetime.now(dt.timezone.utc)
    CACHE.mkdir(exist_ok=True)
    names=sorted(set(re.findall(r'gda01-synop-\d{12}\.txt',get(ROOT).decode())))
    for f in CACHE.glob('gda01-synop-*.txt'):
        if f.name not in names:f.unlink()
    meta=CACHE/'metadata2.json'
    if not meta.exists() or time.time()-meta.stat().st_mtime>7*86400:
        sites=json.loads(gzip.decompress(get('https://bulk.meteostat.net/v2/stations/lite.json.gz')))
        ghcn=get('https://www.ncei.noaa.gov/pub/data/ghcn/daily/ghcnd-stations.txt').decode('utf8','replace')
        meta.write_text(json.dumps(catalog(sites,ghcn)))
    stations=json.loads(meta.read_text())
    grouped={};count=0
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for raw in pool.map(download,names):
            if not raw:continue
            count+=1
            for code,at,row in decode(raw,now):
                if code in stations:grouped.setdefault(code,{})[at]=row
    result={k:[stations[k],[[at,*row] for at,row in sorted(v.items())]] for k,v in grouped.items()}
    deep=[r[5] for _,rows in result.values() for r in rows if len(r)>5]
    print(count,len(names),'batches;',len(result),'stations;',sum(any(len(r)>5 for r in rows) for _,rows in result.values()),'with snow depth, deepest',max(deep,default=None),'cm')
    if count<.75*len(names) or len(result)<100:raise ValueError('Incomplete download, retaining last snapshot')
    Path('reports.json.gz').write_bytes(gzip.compress(json.dumps(dict(built=int(now.timestamp()),batches=count,listed=len(names),stations=result),separators=(',',':')).encode()))
if __name__=='__main__':main()
