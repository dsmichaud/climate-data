# Historical temperature reconstruction

[Explore the results](https://dsmichaud.github.io/climate/forecast-history/) · [Download half-year bundles](https://github.com/dsmichaud/climate-data/releases/tag/ndfd-temp-v1) · [Coverage and checksums](browser/inventory.json)

This is a fixed historical sample for 13 airports. It uses the [NOAA NDFD open archive](https://registry.opendata.aws/noaa-ndfd/), CONUS YEUZ98 2 m temperatures at 2.5 km, and local routine [IEM ASOS](https://mesonet.agron.iastate.edu/request/download.phtml) reports served by Station Climate. It is independent of the ongoing [live archive](../README.md). No later analysis, observation or model hindcast fills missing forecasts.

## Sampling

For each UTC day from 2020-04-17 through 2026-12-19, find WMO filenames between 11:00 and 12:59 UTC and try the three closest to 11:47 UTC in order until one is usable. This normally gives a 12 UTC GRIB reference time. April 16 was a partial first day. GRIB reference time is nominal, not a publication timestamp. The horizon and time spacing vary. Use the exact reference and valid timestamps. No temporal interpolation. A missing cycle appears in the manifest. This sample cannot show all within-day revisions.

The decoder reads the spherical Lambert projection and scanning direction from the message. It reverses odd rows for alternating scanning mode 80. It samples the nearest projected grid center without elevation adjustment. Raw object names and SHA-256 hashes allow rechecking fields upstream.

## Verification

For each valid UTC target the closest routine temperature within 15 minutes is used. Ties use the first report. Impossible and ambiguous local clock times are skipped. Only numeric readings between −80°F and 135°F qualify. Reports do not undergo the full chart's additional QC. Missing observations, including future valid times and gaps in the source snapshot, stay blank. The archive is a snapshot, not a continuously rescored dataset.

The CSV includes observed UTC and grid point location. Errors are forecast minus observation. MAE and RMSE are in °F. The same observation can verify multiple leads. Because only one cycle is sampled per day, lead time and local time are associated. Compare matched dates, hours and stations before attributing differences to lead time alone.

## Reproduce

Use Python 3.12 with eccodes, pyproj and numpy. Limit downloads by choosing a small inclusive date range. Each national source file can be tens of MB.

    python forecast/rebuild/recover.py 2025-01-01 2025-01-02
    gh release download ndfd-temp-v1 --pattern '*.zip' --dir bundles
    python forecast/rebuild/summarize.py bundles forecast/rebuild/browser

Each gzip browser file contains [UTC valid hour since epoch, local YYYYMMDD, local hour, lead in half hours, forecast hundredths °F, observed hundredths °F or null]. Only the interface is served by Pages. The ZIPs and compact station files are in climate-data.
