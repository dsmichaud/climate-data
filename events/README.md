# Station Climate observations

The [website repository](https://github.com/dsmichaud/climate) holds the generator, `hourly.cjs` and `events/build.cjs`. It rebuilds the search index from station-local IEM reports each night. The browser worker in events/engine.js reads only the station, fields and five-year hourly blocks needed by each query. A change near a block boundary can fetch the preceding block. Daily series use a single file per field. The current year is preliminary and is excluded from the hourly climate normals.

Run `node events/test.cjs` for missing hours, overnight windows, field combinations, date boundaries and binary decoding. In the website repository, run `node hourly.cjs site/data` with a prepared site index and station CSVs to regenerate the compressed fields. Read eventLast and eventThrough from hourly.json. Grid coordinates start on January 1, 1991. Each date has 24 nominal local hours. These are local clock comparisons, not elapsed UTC intervals.

The gzip stream for each events-v2 field contains a little-endian header with signed 32-bit minimum, unsigned 32-bit scale, unsigned 32-bit count and one byte for the storage width. For each unsigned sample, all bits set means missing. Otherwise add minimum to sample times scale and divide by 100. Weather codes use the existing bit mask. This preserves the original hundredths.

## Hourly backups

Download a station ZIP and its matching index from [hourly-v1](https://github.com/dsmichaud/climate-data/releases/tag/hourly-v1). Use the newest published index when multiple snapshots exist. Completed calendar years can contain gaps. Verify the original ZIP filename and all annual SHA-256 hashes with Python 3.

    python verify_bundle.py STATION-START-END-HASH.zip --restore ./recovered

Replace the example name with the downloaded ZIP. Omitting --restore verifies without writing. The restore creates a station folder and refuses to overwrite one. These backups contain hourly observations. Daily summaries and the active year come from the nightly website pipeline.
