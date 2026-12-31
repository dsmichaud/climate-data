# Station Climate | North American daily archive
Standalone data project. Keep separate from Station Climate Pages.

## Run
Python 3.12, curl and DuckDB. In a clean checkout run

    python -m pip install -r requirements.txt
    python build.py 2025 2026

Use any list of four-digit years to backfill, preferably a few at a time. Default is the current UTC year on GitHub. Set REFRESH=1 to replace locally cached inputs. Allow several GB of scratch space. Generated files go to out/. 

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

## US publication
[Annual files](https://github.com/dsmichaud/climate-data/releases/tag/us-1991-v1) are US only. Local out/ is for private processing. Never upload international observations or derivatives, apart from the SYNOP exceptions below. Current and previous calendar years refresh daily at 10:42 UTC. Manual full rebuild regenerates the complete release. Initial migration uses validated run 50414969944 if available.

high-bands.parquet stores unrounded daily high frequencies by year y, month m and band (lower Fahrenheit bound divided by ten, -5 includes all below -40, 12 includes all at or above 120). Map files contain ID, name, subdivision, latitude, longitude, qualifying years, valid days and counts in 18 bins. Each year requires 90% valid highs in every month. At least 80% of years must qualify. Ignore inverted pairs. Divide each count by qualifying years for observed days/year. Missing days are not filled. Periods end in 2025 or earlier. Rerun full build to apply revisions.

## Land SYNOP feed
synop.yml collects DWD land SYNOP reports into reports.json.gz on the synop-live-v1 branch. GitHub starts only a few of its hourly scheduled runs each day, so each run starts the next one after a wait. The wait is the timer on the synop-refresh environment (Settings > Environments, 45 minutes). It uses no runner. Without a timer the workflow falls back to the schedule and logs a warning. Scheduled, push and manual runs restart the chain, and the latest run to publish carries it on. To stop collection, disable the workflow on the Actions tab. Runs on other branches collect without publishing.

Each row is [time, temperature °F, dew point °F, pressure hPa, wind mph], then snow depth in cm when the report has one (since January 2027). A depth of 0 is ice, a trace or patches. A report without a depth has no sixth value; it does not mean bare ground.

### Saved reports
NOAA's hourly files stopped covering 2,475 of the feed's stations in August 2025 (synop/gap-stations.txt, taken from wmo/stations.json in the climate repository). synop/save.py runs after each collection and, every 8 hours, adds all their reports to the synop-saved-v1 branch. One file holds a month for one WMO block, so 2026-12/24.json.gz is December 2026 for stations 24000 to 24999, with rows as in the feed. The branch is a single commit that is replaced, so its history does not grow. Dan approved publishing them on 2026-12-28. Some countries may limit reuse of reports outside 00, 06, 12 and 18 UTC; if one objects, remove its stations. About 65 MB a year. Nothing else has these reports: do not delete the branch. Test with python3 synop/test_save.py.
