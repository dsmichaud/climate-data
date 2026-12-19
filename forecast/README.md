# Station Climate forecast archive

[Scheduled collections](https://github.com/dsmichaud/climate-data/actions/workflows/forecasts.yml) · [Monthly releases](https://github.com/dsmichaud/climate-data/releases) · [NWS source](https://www.weather.gov/documentation/services-web-api)

Each run requests the NWS point mapping, hourly and day/night forecasts and forecast grid for each airport in stations.json. Coordinates come from Station Climate's airport inventory. These are forecasts at an NWS grid cell. Verification should use the associated airport observations and account for representativeness.

GitHub Actions schedules the collector at minute 17 every hour. Runs can be delayed or skipped. Use the actual per-product retrieval time. An hourly poll can miss intermediate revisions. Snapshots with the same NWS update time are intentional. A failed product is retried twice. Partial snapshots are preserved and the job flags missing products. No empty snapshot is published. Check workflow status for collection gaps. Manual runs can resume collection, but cannot recover previously missed issues.

## Files

Release tags follow `nws-YYYY-MM` (UTC). Each timestamped ZIP includes:

- `manifest.json` lists requested stations, local time zones, grid IDs, source URLs, product retrieval timestamps, SHA-256 checksums of the uncompressed source JSON, failures and counts.
- `hourly.csv` and `periods.csv` contain available forecasts for all stations. Each row represents a half-open period [start, end). Times include UTC and local offsets. Lead hours measure the start of the valid period minus retrieval time. Negative values label periods already in progress. Missing values are blank. Probability of precipitation and humidity use percent. Temperature and dew point have separate units. Wind speed retains NWS text including ranges.
- `STATION/point.json`, `hourly.json`, `periods.json`, `grid.json` preserve the returned products. Grid fields use the native NWS units and validity intervals. Respect missing values and different accumulation windows.

## Compare successive hourly forecasts

Run from the repository root with Python 3.12 and the GitHub CLI. Replace the month, date and station as needed. Narrow the pattern to specific UTC capture dates if desired.

    gh release download nws-2026-12 --pattern 'nws-20261219*.zip' --dir snapshots --skip-existing
    python forecast/history.py KDAW snapshots --day 2026-12-20 > changes.csv

The script compares successive captures for the same airport, grid, UTC valid interval and temperature unit. It skips periods already underway. Temperature changes use the listed temperature unit. Precipitation probability changes use percentage points. A blank change indicates no prior comparable value. The script checks the raw hourly product checksum and row count. For skill scores, select one capture per target and lead-time bin before joining to observations.

Run `python forecast/test_capture.py` for time handling checks. Run `python forecast/collect.py` to prepare a local snapshot without publishing.
