"""Validate an hourly-v1 release ZIP and optionally restore it under a new station directory."""
from pathlib import Path
import argparse, hashlib, json, re, tempfile, zipfile

def verify(path, output=None, expected=None):
    with zipfile.ZipFile(path) as z:
        raw=z.read('manifest.json')
        meta=json.loads(raw)
        station=meta['station']
        years=meta['years']
        if not re.fullmatch('[A-Z0-9]{3,4}',station) or not years or any(not re.fullmatch('[0-9]{4}',y) for y in years):
            raise ValueError('Invalid station or year')
        if expected is not None and meta!=expected:
            raise ValueError('Release does not match the site inventory')
        name=f'{station}-{min(years)}-{max(years)}-{hashlib.sha256(raw).hexdigest()[:12]}.zip'
        if Path(path).name!=name:
            raise ValueError('Use the original content-addressed release filename')
        names=['manifest.json']+[f'{station}/{y}.csv' for y in years]
        if sorted(names)!=sorted(z.namelist()):
            raise ValueError('Unexpected ZIP members')
        for year,check in years.items():
            csv=z.read(f'{station}/{year}.csv')
            if (not csv.startswith(b'station,valid,') or len(csv)!=check['bytes']
                    or hashlib.sha256(csv).hexdigest()!=check['sha256']):
                raise ValueError(f'Invalid {station} {year}')
        if output is not None:
            parent=Path(output)
            parent.mkdir(exist_ok=True,parents=True)
            target=parent/station
            if target.exists():raise FileExistsError(target)
            with tempfile.TemporaryDirectory(dir=parent) as tmp:
                root=Path(tmp)/station
                root.mkdir()
                (root/'manifest.json').write_bytes(raw)
                for y in years:
                    (root/f'{y}.csv').write_bytes(z.read(f'{station}/{y}.csv'))
                root.rename(target)
        print(f'Checked {station} · {len(years)} station-years')
        return meta

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip')
    parser.add_argument('--restore',help='Create a new station subdirectory here after validation')
    args=parser.parse_args()
    verify(args.zip,args.restore)
