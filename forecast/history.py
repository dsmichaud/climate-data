"""Read downloaded snapshots and emit a station's forecast revisions as CSV."""
import argparse, csv, hashlib, io, json, sys, zipfile
from collections import defaultdict
from pathlib import Path
from collect import dt

def read(path,station):
    with zipfile.ZipFile(path) as z:
        manifest=json.loads(z.read('manifest.json'))
        if manifest['schema']!=1:raise ValueError('Unknown archive version')
        meta=manifest['stations'].get(station)
        if not meta or 'hourly' not in meta['products']:return []
        product=meta['products']['hourly']
        raw=z.read(station+'/hourly.json')
        if hashlib.sha256(raw).hexdigest()!=product['sha256']:raise ValueError(f'Invalid checksum in {path}')
        with io.TextIOWrapper(z.open('hourly.csv'),encoding='utf-8',newline='') as f:
            rows=[r for r in csv.DictReader(f) if r['station']==station]
        if len(rows)!=product['count']:raise ValueError(f'Period count mismatch in {path}')
        return rows

def history(paths,station,day):
    groups=defaultdict(dict)
    for path in paths:
        for r in read(path,station):
            if day and not r['local_start'].startswith(day):continue
            if dt(r['retrieved_utc'])>=dt(r['start_utc']):continue
            key=(r['start_utc'],r['end_utc'],r['grid'],r['temperature_unit'])
            groups[key][r['retrieved_utc']]=r
    for key in sorted(groups):
        prev=None
        for _,r in sorted(groups[key].items()):
            for field in ('temperature','pop_pct'):
                r['change_'+field]=round(float(r[field])-float(prev[field]),3) if prev and prev[field] and r[field] else ''
            r['previous_retrieved_utc']=prev['retrieved_utc'] if prev else ''
            yield r
            prev=r

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('station')
    ap.add_argument('directory',type=Path)
    ap.add_argument('--day',help='Local valid date, YYYY-MM-DD')
    args=ap.parse_args()
    w=None
    for row in history(args.directory.glob('nws-*.zip'),args.station.upper(),args.day):
        if w is None:
            w=csv.DictWriter(sys.stdout,fieldnames=list(row));w.writeheader()
        w.writerow(row)
    if w is None:sys.exit('No matching future hourly forecasts in these ZIPs.')
