"""Build US ranking assets. Run with duckdb==1.4.4, public/stations.parquet,
years/YYYY.parquet (daily-YYYY.parquet for 1991..2025 from release us-1991-v1),
and the published https://dsmichaud.github.io/climate/data/KPSM/daily.csv.gz,
unzipped, as pease.csv. Rebuild when Pease's daily file is corrected, together
with tools/atlas_frequency.py in climate, which makes the custom thresholds from
the same inputs. Serve the rankings directory at a versioned URL: the page pins
a commit of this repository in climate/rankings/index.html.
Rows are [catalog index, year, valid days, sum, ...]. Temperature sums use
hundredths F (mean uses twice that), water totals use tenths mm.
High/low rows append threshold count, longest run, opening and closing run.
"""
import calendar, gzip, json, pathlib, duckdb
from collections import defaultdict
out=pathlib.Path('rankings')
out.mkdir(exist_ok=True)
db=duckdb.connect(config={'threads':3,'memory_limit':'2300MB'})
sql=db.execute
def write(key,rows):
    data=gzip.compress(json.dumps(rows,separators=(',',':'),allow_nan=False).encode(),mtime=0)
    (out/(key+'.gzdata')).write_bytes(data)
    print(key,len(rows),len(data),flush=True)
meta=sql("""select id,name,subdivision,case when elev_m>-999 then round(elev_m/0.3048)::int end
 from 'public/stations.parquet' where starts_with(id,'US') and length(subdivision)=2 order by id""").fetchall()
meta.append(('KPSM','PORTSMOUTH PEASE · IEM','NH',128))
ids={r[0]:i for i,r in enumerate(meta)}
used=set()
def runs(days,n):
    prev=-1
    start=best=run=0
    for d in days or ():
        run=run+1 if prev==d-1 else 1
        best=max(run,best)
        if run==d:start=d
        prev=d
    return [len(days or ()),best,start,run if prev==n else 0]
assert runs([1,2,4,5,6,365],365)==[6,3,2,1]
for first in range(1991,2026,5):
    blocks=defaultdict(list)
    for y in range(first,first+5):
        n=365+calendar.isleap(y)
        sql(f"""create or replace temp table obs as
        select id,day,dayofyear(day) d,month(day) m,
        if(inverted or id='USW00004743',null,round(tmax_c*10)::int*18+3200) hi,
        if(inverted or id='USW00004743',null,round(tmin_c*10)::int*18+3200) lo,
        round(precip_mm*10)::int rain,round(snow_mm*10)::int snow
        from 'years/{y}.parquet' where starts_with(id,'US')
        union all select 'KPSM',day,dayofyear(day),month(day),round(max_temp_f*100)::int,
        round(min_temp_f*100)::int,null,null from read_csv('pease.csv',nullstr='None')
        where year(day)={y} and not coalesce(max_temp_f<min_temp_f,false)""")
        for key,expr,test in [('hi','hi','hi>=9000'),('lo','lo','lo<3200'),('mean','hi+lo',None),('rain','rain',None),('snow','snow',None)]:
            extra=f',list(d order by d) filter(where {test})' if test else ''
            rows=sql(f"""with months as (select id,m,count(*) c from obs where ({expr}) is not null group by all),
              good as (select id from months group by id having count(*)=12 and min(c/day(last_day(make_date({y},m,1))))>=.9)
              select id,count(*),sum({expr}) {extra} from obs join good using(id)
              where ({expr}) is not null group by id order by id""").fetchall()
            for station,c,s,*days in rows:
                if station not in ids:continue
                assert 0<c<=n
                used.add(ids[station])
                blocks[key].append([ids[station],y,c,s]+(runs(days[0],n) if test else []))
    for key,rows in blocks.items():write(key+str(first),rows)
write('stations',[[i,*meta[i]] for i in sorted(used)])
