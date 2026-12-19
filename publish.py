"""Export US-only public datasets from a private working directory."""
from pathlib import Path
import duckdb,json,hashlib,sys
db=duckdb.connect(config={'threads':3,'memory_limit':'3GB'})
sql=db.execute
dest=Path('public');dest.mkdir(exist_ok=True)
def export(query,name):
    sql(f"COPY ({query}) TO 'public/{name}.parquet' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 32768)")
    assert sql(f"select count(*) from 'public/{name}.parquet' where not starts_with(id,'US')").fetchone()[0]==0
for k in ['stations','inventory','aliases']:
    export(f"select * from 'out/{k}.parquet' where starts_with(id,'US')",k)
years=sorted(int(f.stem[-4:]) for f in Path('out').glob('daily-????.parquet'))
full='--atlas' in sys.argv
if full: assert set(range(1991,2026))<=set(years)
assert years
for y in years:
    manifest=json.load(open(f'out/manifest-{y}.json'))
    manifest['regions']=[x for x in manifest['regions'] if x[0]=='US']
    manifest.pop('excluded',None)
    for k in ['daily','coverage']:
        export(f"select * from 'out/{k}-{y}.parquet' where starts_with(id,'US')",f'{k}-{y}')
    n,ns,first,last=sql(f"select count(*),count(distinct id),min(day),max(day) from 'public/daily-{y}.parquet'").fetchone()
    assert [ns,n]==manifest['regions'][0][1:3] and first.year==last.year==y
    assert n==sql(f"select sum(n_days) from 'public/coverage-{y}.parquet'").fetchone()[0]
    manifest['daily_sha256']=hashlib.sha256(Path(f'public/daily-{y}.parquet').read_bytes()).hexdigest()
    (dest/f'manifest-{y}.json').write_text(json.dumps(manifest,indent=2))
    print(y,ns,n,last,flush=True)
if full:
    paths=[f'public/daily-{y}.parquet' for y in range(1991,2026)]
    # GHCN tenths C to hundredths F; avoid floating point errors at exact boundaries.
    sql(f"""create table m as select id, year(day) y,month(day) m,
        greatest(-5,least(12,floor((round(tmax_c*10)::int*18+3200)/1000)))::int band,
        count(*)::smallint n from read_parquet({paths})
        where not inverted and tmax_c is not null group by all""")
    export('select * from m order by id,y,m,band','high-bands')
    # A qualifying year has at least 90% of daily highs in every month.
    sql("""create table good as select id,y from
       (select id,y,m,sum(n) nd from m group by all)
       group by id,y having count(*)=12 and min(nd/day(last_day(make_date(y,m,1))))>=0.90""")
    Path('atlas').mkdir(exist_ok=True)
    for a,b in [(1991,2020),(1991,2025),(2016,2025),(1991,2000)]:
        rows=sql(f"""with h as (select id,band,sum(n) n from m join good using(id,y)
          where y between {a} and {b} group by all),
          g as (select id,count(*) ny from good where y between {a} and {b}
          group by id having count(*)>=ceil(0.8*({b-a+1})))
          select id,name,subdivision,lat,lon,ny,sum(n),map(list(band),list(n))
          from h join g using(id) join 'public/stations.parquet' using(id)
          where lat between -90 and 90 and lon between -180 and 180 group by all order by id""").fetchall()
        data=[[*r[:-1],[r[-1].get(i,0) for i in range(-5,13)]] for r in rows]
        assert len(data)>500 and all(sum(r[-1])==r[6] for r in data)
        psm=next((r for r in data if r[0]=='USW00004743'),None)
        if psm:
            observed=sql(f"""select count(*) from read_parquet({paths}) d join good g on d.id=g.id and year(day)=g.y
              where d.id='USW00004743' and g.y between {a} and {b} and not inverted
              and tmax_c>=80/1.8-32/1.8 and tmax_c<(90-32)/1.8""").fetchone()[0]
            assert psm[-1][13]==observed
        print('atlas',a,b,len(data),'Pease',psm,flush=True)
        Path(f'atlas/{a}-{b}.json').write_text(json.dumps(data,separators=(',',':')))
