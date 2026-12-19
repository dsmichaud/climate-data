# Station Climate | North American daily archive
Standalone data project. Keep separate from Station Climate Pages.

## Run
Python 3.12, curl and DuckDB. In a clean checkout run

    python -m pip install -r requirements.txt
    python build.py 2025 2026

Use any list of four-digit years to backfill, preferably a few at a time. Default is the current UTC year on GitHub. Set REFRESH=1 to replace locally cached inputs. Allow several GB of scratch space. Generated files go to out/. GitHub Actions builds 1991 through the current year in batches on pipeline changes. Download the ZIP artifacts from the run page within 90 days. Each ZIP repeats the station metadata. Scheduled and manual workflows require the workflow on the default branch. Scheduled runs rebuild the current year only. Keep older partitions in durable storage before relying on this as an archive. No external storage credentials required.

## Data contract
- stations.parquet has one row per NOAA GHCN-Daily station ID. region uses NOAA country codes, not ISO. Includes US (including HI), Canada, Mexico and available selected Central American, Caribbean and nearby island networks. Not restricted to airports. Coordinates and elevations in meters are current catalog metadata, not historical relocations.
- inventory.parquet gives reported first/last years by ID and element. Gaps are possible. aliases.parquet is a partial US airport crosswalk using exact WBAN and coordinate agreement within 0.1 degrees per axis. Retain all candidate ISD records. ISD dates are record bounds, not guaranteed ICAO validity. Do not join aliases without resolving duplicates. International ICAO mapping and time zones are pending.
- daily-YYYY.parquet is sorted by ID and source day. Temperatures in Celsius, precipitation and snow in mm, wind in m/s. AWND, WSF2 and WSF5 are average, fastest two-minute and fastest five-second wind. Null means unavailable. Consult trace booleans for reported trace amounts. A false trace alone does not imply a dry day. Excludes nonblank quality flags and -9999. Inverted temperatures are flagged. No interpolation, rounding to whole Fahrenheit, source blending or UTC date shifting. Reporting windows vary. Rows require at least one retained variable.
- coverage-YYYY.parquet gives station counts and observed bounds. manifest-YYYY.json records checksums, excluded counts and regional rows [NOAA code, station count, station-days, first, last]. The current year is preliminary. Backfills can change as NOAA revises records.
- Data sources and use terms: [NOAA GHCN-Daily](https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt), [annual extracts](https://www.ncei.noaa.gov/pub/data/ghcn/daily/by_year/), [ISD history](https://www.ncei.noaa.gov/pub/data/noaa/isd-history.csv). Cite Menne et al. (2012), doi:10.1175/JTECH-D-11-00103.1 and GHCN-Daily doi:10.7289/V5D21VHZ. Review international redistribution terms before public release.

## Example in DuckDB
    SELECT year(day) AS yr, count(tmax_c) AS valid_days,
           count(*) FILTER (WHERE tmax_c*1.8+32 >= 80 AND tmax_c*1.8+32 < 90) AS days_in_80s
    FROM read_parquet('out/daily-*.parquet')
    WHERE id='USW00004743' AND NOT inverted GROUP BY 1 ORDER BY 1;
