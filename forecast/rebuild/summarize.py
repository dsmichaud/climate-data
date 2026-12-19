"""Validate each published bundle and generate compact, station-specific browser files."""
import csv,io,json,zipfile,gzip,hashlib,sys,collections,datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
stations=json.loads(Path(__file__).resolve().parents[1].joinpath('stations.json').read_text())
directory=Path(sys.argv[1])
dest=Path(sys.argv[2]);dest.mkdir(exist_ok=True,parents=True)
out={s:[] for s in stations}
years=collections.Counter();verified=collections.Counter()
days=set();missing=[];assets=[];refs=set();rows=matched=0
for path in sorted(directory.glob('ndfd-*.zip')):
 with zipfile.ZipFile(path) as z:
    meta=json.loads(z.read('manifest.json'))
    assert meta['stations']==stations and len(meta['days'])==meta['requested']
    sources={}
    for d in meta['days']:
        assert d['date'] not in days
        days.add(d['date'])
        if 'key' in d:sources[d['key']]=d
        else:missing.append(d['date'])
    assert len(sources)==meta['recovered']
    seen=set();pairs=0
    with io.TextIOWrapper(z.open('temperatures.csv'),encoding='utf8',newline='') as f:
        for r in csv.DictReader(f):
            s=r['station'];k=(s,r['reference_utc'],r['valid_utc'])
            assert k not in seen and r['source_key'] in sources
            seen.add(k)
            valid=dt.datetime.fromisoformat(k[2].replace('Z','+00:00'))
            ref=dt.datetime.fromisoformat(k[1].replace('Z','+00:00'))
            h=(valid-ref).total_seconds()/3600
            assert h==float(r['lead_hours']) and h>0 and k[1] in sources[r['source_key']]['reference']
            assert valid.astimezone(ZoneInfo(stations[s]['tz'])).isoformat()==r['local_valid']
            a=round(float(r['forecast_f'])*100);b=None
            if r['observed_f']:
                b=round(float(r['observed_f'])*100)
                assert abs(a-b-round(float(r['error_f'])*100))<=1
                assert abs((dt.datetime.fromisoformat(r['observed_utc'].replace('Z','+00:00'))-valid).total_seconds())<=900
                verified[s]+=1;pairs+=1
            local=r['local_valid']
            out[s].append([int(valid.timestamp()/3600),int(local[0:10].replace('-','')),int(local[11:13]),int(h*2),a,b])
            refs.add(k[1]);years[k[1][:4]]+=1
    assert len(seen)==meta['rows'] and pairs==meta['matched']
    rows+=len(seen);matched+=pairs
    assets.append([path.name,len(seen),pairs,hashlib.sha256(path.read_bytes()).hexdigest()])
    print(assets[-1][:3],flush=True)
    for url,info in meta['observation_sources'].items():
        if 'error' in info:print('Observation gap',url,info)
assert len(days)==(dt.date.fromisoformat(max(days))-dt.date.fromisoformat(min(days))).days+1
catalog=dict(requested=len(days),missing=missing,first=min(days),last=max(days),rows=rows,matched=matched,assets=assets)
for s,a in out.items():
 assert verified[s] and len(a)
 a.sort()
 payload=json.dumps(dict(station=s,tz=stations[s]['tz'],first=min(days),last=max(days),cycles=len(refs),data=a),separators=(',',':')).encode()
 (dest/(s+'.gzdata')).write_bytes(gzip.compress(payload,mtime=0))
(dest/'inventory.json').write_text(json.dumps(catalog,indent=2))
print(rows,matched,len(days),len(missing),verified)
