"""Apply approved fixed models to a recovered NDFD temperatures.csv or ZIP."""
import csv,json,sys,io,zipfile
from pathlib import Path
from model import adjust
models=json.loads(Path(__file__).with_name('models.json').read_text())
def corrected(row):
    m=models.get(row['station'])
    h=float(row['lead_hours'])
    if not m or not m['approved'] or not 0<h<=60.5 or row['local_valid'][:10]<'2025-01-01' or row['reference_utc'][11:16] not in ('11:30','12:00','12:30','13:00'):
        return ''
    t=float(row['forecast_f'])
    return round(t+adjust(m['weights'],int(row['local_valid'][:10].replace('-','')),int(row['local_valid'][11:13]),h,t),2)
if __name__=='__main__':
    src=sys.argv[1]
    f=io.TextIOWrapper(zipfile.ZipFile(src).open('temperatures.csv')) if src.endswith('.zip') else open(src)
    r=csv.DictReader(f)
    out=csv.DictWriter(sys.stdout,fieldnames=r.fieldnames+['corrected_f'])
    out.writeheader()
    for row in r:
        row['corrected_f']=corrected(row)
        out.writerow(row)
