"""Mirror only complete calendar years. Release bundles are immutable and content-addressed."""
import concurrent.futures, gzip, hashlib, io, json, re, subprocess, time, urllib.request, zipfile
from pathlib import Path
from verify_bundle import verify

SOURCE = 'https://dsmichaud.github.io/climate/data/'
TAG = 'hourly-v1'

def get(key):
    for attempt in range(5):
        try:
            req = urllib.request.Request(SOURCE+key,headers={'User-Agent':'StationClimate-archive/1','Accept-Encoding':'identity'})
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read()
        except OSError:
            if attempt==4:
                raise
            time.sleep(2**attempt)

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':')).encode()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def bundle(station, meta, pool):
    def fetch(year):
        payload = get(f'{station}/{year}.csv.gz')
        if payload.startswith(b'\x1f\x8b'):
            payload = gzip.decompress(payload)
        check = meta['years'][year]
        if sha(payload)!=check['sha256'] or len(payload)!=check['bytes'] or not payload.startswith(b'station,valid,'):
            raise ValueError(f'Checksum mismatch {station}/{year}')
        return year, payload
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        def write(key, data):
            z.writestr(zipfile.ZipInfo(key), data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
        write('manifest.json',canonical(meta))
        for year,raw in pool.map(fetch,sorted(meta['years'])):
            write(f'{station}/{year}.csv',raw)
    with zipfile.ZipFile(out) as z:
        if z.testzip() is not None:
            raise ValueError('Bundle CRC mismatch')
    return out.getvalue()

def gh(*args):
    return subprocess.check_output(['gh',*args],text=True)

def main():
    src = json.loads(get('archives.json'))
    through = int(src['through'])
    if not src['stations']:
        raise ValueError('No published stations')
    if subprocess.run(['gh','release','view',TAG],stdout=subprocess.DEVNULL).returncode:
        gh('release','create',TAG,'--title','Station Climate hourly observations','--latest=false','--notes',
           'Iowa Environmental Mesonet airport reports in station local time. Each station ZIP includes annual CSVs and their SHA-256 checksums. Use the newest index for the active snapshot. Incomplete years and missing hours are possible. Source: '+SOURCE+'archives.json')
    assets = {x['name']:x for x in json.loads(gh('release','view',TAG,'--json','assets'))['assets']}
    def upload(name, data, meta=None):
        p=Path(name)
        p.write_bytes(data)
        if meta is not None:
            verify(p,expected=meta)
        gh('release','upload',TAG,name)
        assets.update({x['name']:x for x in json.loads(gh('release','view',TAG,'--json','assets'))['assets']})
        a=assets[name]
        if a['size']!=len(data) or a.get('digest') and a['digest']!='sha256:'+sha(data):
            raise ValueError('Upload mismatch: '+name)
        p.unlink()
    listing={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        for station,info in sorted(src['stations'].items()):
            if not re.fullmatch('[A-Z0-9]{3,4}',station):
                raise ValueError(station)
            years={k:v for k,v in info['years'].items() if re.fullmatch('[0-9]{4}',k) and int(k)<=through}
            if not years:
                continue
            meta={'station':station,'tz':info['tz'],'years':years}
            name=f'{station}-{min(years)}-{max(years)}-{sha(canonical(meta))[:12]}.zip'
            if name not in assets:
                upload(name,bundle(station,meta,pool),meta)
            listing[station]={'file':name,'years':len(years),'bytes':assets[name]['size']}
            print(name,len(years),flush=True)
    index=canonical({'through':through,'stations':listing})
    name=f'index-{through}-{sha(index)[:12]}.json'
    if name not in assets:
        upload(name,index)
    total=sum(v['bytes'] for v in listing.values())
    count=sum(v['years'] for v in listing.values())
    print(f'Active hourly backup {total/1e6:.2f} MB · {total/count/1000:.1f} kB per station-year')
    print('Verified release inventory',len(listing),sum(s['years'] for s in listing.values()))

if __name__=='__main__':
    main()
