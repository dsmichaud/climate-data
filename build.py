"""Build GHCN-Daily regional data. Run from the repository root."""
import csv,datetime as dt,hashlib,json,os,sys,subprocess
from pathlib import Path
import duckdb
root='https://www.ncei.noaa.gov/pub/data/'
countries='US CA MX AC BB BD BF BH CJ CS CU DO DR ES GL GP GT HO JM MB NU PM RQ SB ST TD VQ HA GJ SC VC AV NT TK'.split()
cache=Path('cache');cache.mkdir(exist_ok=True)
out=Path('out');out.mkdir(exist_ok=True)
db=duckdb.connect(config={'threads':3,'memory_limit':'2GB'})
sql=db.execute
def fetch(key):
    p=cache/Path(key).name
    if not p.exists() or os.getenv('REFRESH')=='1':
        tmp=p.with_suffix('.part')
        subprocess.run(['curl','-fsSL','--retry','4','--max-time','600',root+key,'-o',str(tmp)],check=True)
        tmp.replace(p)
    return p
def posted(key):
    code=subprocess.run(['curl','-sIL','--retry','4','--max-time','60','-o','/dev/null','-w','%{http_code}',root+key],capture_output=True,text=True).stdout
    if code=='404':return False
    assert code=='200',f'{key}: HTTP {code}'
    return True
def sha(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def export(query,name):
    p=out/name
    sql(f"COPY ({query}) TO '{p}.tmp' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 32768)")
    Path(str(p)+'.tmp').replace(p)
def catalog():
    files=[fetch('ghcn/daily/ghcnd-'+x+'.txt') for x in ['stations','inventory','countries']]+[fetch('noaa/isd-history.csv')]
    names={r[:2]:r[3:].strip() for r in files[2].read_text().splitlines()}
    with open(cache/'s.csv','w') as f:
        w=csv.writer(f);w.writerow('id region country lat lon elev_m subdivision name wmo'.split())
        for r in files[0].read_text().splitlines():
            if r[:2] in countries:
                w.writerow([r[:11],r[:2],names.get(r[:2]),r[12:20].strip(),r[21:30].strip(),None if float(r[31:37])==-999.9 else r[31:37].strip(),r[38:40].strip(),r[41:71].strip(),r[80:85].strip()])
    sql("""create table stations as select * replace(lat::double as lat, lon::double as lon,elev_m::double as elev_m)
           from read_csv('cache/s.csv',all_varchar=true)""")
    sql("""create table inventory as select substr(line,1,11) id, substr(line,32,4) element,
        substr(line,37,4)::int first_year, substr(line,42,4)::int last_year
        from read_csv('cache/ghcnd-inventory.txt',delim='|',header=false,columns={'line':'VARCHAR'})
        semi join stations s on s.id=substr(line,1,11)""")
    sql("""create table aliases as select distinct s.id,i.ICAO as icao,i.USAF as usaf,i.WBAN as wban,
        i."BEGIN" as isd_begin,i."END" as isd_end from stations s join
        read_csv('cache/isd-history.csv',all_varchar=true) i on s.id='USW000'||i.WBAN
        where i.WBAN!='99999' and i.ICAO is not null and i.CTRY='US' and
        abs(s.lat-try_cast(i.LAT as double))<0.1 and abs(s.lon-try_cast(i.LON as double))<0.1""")
    assert sql("select count(*) from aliases where icao='KPSM' and id='USW00004743'").fetchone()[0]
    assert not sql("select id from stations group by id having count(*)>1").fetchall()
    for name in ['stations','aliases','inventory']:export('select * from '+name+' order by all',name+'.parquet')
    return {f.name:sha(f) for f in files}
def daily(year):
    src=fetch(f'ghcn/daily/by_year/{year}.csv.gz')
    fields={'TMAX':'tmax_c','TMIN':'tmin_c','PRCP':'precip_mm','SNOW':'snow_mm','SNWD':'depth_mm','AWND':'wind_ms','WSF2':'wind2_ms','WSF5':'wind5_ms'}
    sql(f"""create or replace temp table obs as select id,strptime(ymd,'%Y%m%d')::date as day,el,raw::integer as v,m,q,src,obs_time
      from read_csv('{src}',header=false,auto_detect=false,delim=',',quote='',columns={{
      'id':'VARCHAR','ymd':'VARCHAR','el':'VARCHAR','raw':'VARCHAR','m':'VARCHAR','q':'VARCHAR','src':'VARCHAR','obs_time':'VARCHAR'}})
      semi join stations using(id) where el in {tuple(fields)}""")
    sql("create or replace temp view clean as select * from obs where q is null and v<>-9999")
    assert not sql("select id,day,el from clean group by all having count(*)>1 limit 1").fetchall()
    expr=','.join(f"max(v) filter(el='{e}') {'/10.0' if e not in ('SNOW','SNWD') else ''} as {col}" for e,col in fields.items())
    sql(f"""create or replace table days as select id,day,{expr},
        bool_or(m='T') filter(el='PRCP') is true as precip_trace,
        bool_or(m='T') filter(el='SNOW') is true as snow_trace
        from clean group by id,day""")
    assert sql(f"select count(*) from days where year(day)!={year}").fetchone()[0]==0
    # A finished year must hold all three countries. The current year only needs US
    # early on, because Mexican reports reach NOAA several days late.
    need=('US','CA','MX') if year<dt.date.today().year else ('US',)
    assert sql(f"select count(distinct left(id,2)) from days where left(id,2) in {need+('',)}").fetchone()[0]==len(need)
    export('select *,coalesce(tmax_c<tmin_c,false) as inverted from days order by id,day',f'daily-{year}.parquet')
    export('select id,count(*) as n_days,min(day) first_day,max(day) last_day,count(tmax_c) n_high,count(tmin_c) n_low,count(precip_mm) n_precip from days group by id order by id',f'coverage-{year}.parquet')
    return dict(year=year,source_sha256=sha(src),excluded=sql('select count(*) from obs where q is not null or v=-9999').fetchone()[0],regions=sql('select left(id,2),count(distinct id),count(*),min(day),max(day) from days group by 1 order by 1').fetchall())
if __name__=='__main__':
    meta=catalog()
    for arg in sys.argv[1:] or [dt.date.today().year]:
        yr=int(arg)
        assert 1763<=yr<=dt.date.today().year
        if yr==dt.date.today().year and not posted(f'ghcn/daily/by_year/{yr}.csv.gz'):
            # NOAA starts the new year's file a few days into January.
            print(f'NOAA has not posted {yr} yet, skipping it',flush=True)
            continue
        report=daily(yr)
        report.update(catalog_sources=meta,built_utc=dt.datetime.now(dt.timezone.utc))
        (out/f'manifest-{yr}.json').write_text(json.dumps(report,default=str,indent=2))
        print(report['regions'],flush=True)
