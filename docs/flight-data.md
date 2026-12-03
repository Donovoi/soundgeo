# Flight data and offline use

[Back to SoundGeo](../README.md) | [Desktop guide](desktop-guide.md) | [CLI job configuration](command-line.md#settings-and-paths)

## Providers and imported files

The default download source is the [free ADSB.lol archive](https://www.adsb.lol/docs/open-data/historical).
Other choices are the Chicago and LAX public airport replays, and the
[ADS-B Exchange free evaluation sample](https://www.adsbexchange.com/data-products/sample-data/).
The program can also read CSV files, readsb JSON files, compressed traces, and split TAR archives.
Select the first `.tar.aa` file when you use a split archive.

CSV files require these column names. Altitude values must use metres.
Time values can use Unix seconds or RFC3339 with a time zone.

```csv
aircraft,time,lat,lon,altitude_m
example,2026-09-08T10:00:00Z,35.0000,-110.0200,1200
example,2026-09-08T10:00:02Z,35.0000,-110.0184,1200
```

Passage timing needs at least three recorded positions per flight segment.
Doppler matching needs at least eight. Gaps between positions must not exceed 60 seconds.
Use WGS84 coordinates. Use geometric altitude when it is available.
Use consistent altitude units and reference levels.

The program reports missing dates and damaged files. It can use a complete cache without an internet connection.

## Automatic downloads and cache recovery

The Windows EXE selects its bundled tools automatically. For other installations,
put FFmpeg on `PATH`, beside the application, or select its path in advanced settings.
A new daily flight archive can require several GB of storage.
The program checks downloaded files and uses valid files again.
A large archive uses parallel, resumable aria2 transfers. Concurrency adjusts to
available bandwidth, with up to 16 files at once. Small authenticated flight
requests and terrain tiles also download concurrently.
If the fast downloader cannot establish a secure connection, SoundGeo explains
that it is retrying with its built-in downloader and keeps verification enabled.
A split archive must be complete before the app marks it ready.
When online, it can upgrade a saved ADSB.lol staging archive to a production
archive. It keeps the previous files until the replacement is verified.
With blank dates, online analysis discovers the provider's available days and
downloads missing files as it searches. Offline analysis searches prepared days.
If GitHub limits a date listing, SoundGeo keeps the verified dates and reports
incomplete automatic coverage. Enter a known date range to check older days
directly. This does not establish when a recording was made.

Select **Worldwide: ADSB.lol** for the worldwide archive.
For a first-of-month recording, you can also select **Free evaluation sample:
first of each month**. Set a search area. This source is limited to testing and
evaluation. It downloads the full day's traces for aircraft found in 288
worldwide snapshots near five-minute intervals. The report and cache manifest
list missing traces, unavailable snapshot slots, and snapshots taken from neighboring minutes.
For a recording near Chicago, you can select **Chicago: public airport replay**.
For a recording near Los Angeles, select **LAX: public airport replay**.
The Chicago source contains local airport radar data. It keeps about 90 days of history.
It can contain positions that are missing from the worldwide archive.

To use existing flight data, clear the automatic-download option. Then select the flight data file or folder.

## Provider command examples

Use the [example job file](command-line.md#settings-and-paths) for commands that
refer to `region.json`. Replace its bounds and elevation for your recording.
On Linux, use `./soundgeo-cli` in place of `soundgeo-cli.exe`.

Select the free Chicago airport source:

```powershell
soundgeo-cli.exe analyze --config "region.json" --input "recording.mp4" --date 2026-11-03 --provider webtrak-chicago --cache "flight-cache" --output "report.json"
```

To download a day before analysis, use `download`:

```powershell
soundgeo-cli.exe download --date 2026-11-03 --provider webtrak-chicago --output "flight-cache"
```

The [Chicago Department of Aviation](https://www.flychicago.com/community/ordnoise/flighttracker/pages/default.aspx) provides the public flight tracker.
For Los Angeles, use `--provider webtrak-lax` instead.
[Los Angeles World Airports](https://www.lawa.org/lawa-environment/noise-management/lawa-noise-management-lax/lax-internet-flight-tracking-system) provides that tracker.
These sources cover their local radar areas and keep about 90 days of data.
The program checks every 30-second part of the selected UTC day.
If a part is missing or invalid, the download fails and keeps the valid parts for the next attempt.

For the free first-of-month evaluation sample, specify a search area:

```powershell
soundgeo-cli.exe download --date 2026-11-01 --provider adsb-exchange-sample --south 17.85 --north 18.25 --west -63.35 --east -62.95 --output "flight-cache"
```

To download during analysis, use `--provider adsb-exchange-sample` and `--cache`.
Leave dates blank to discover available archives. Put the search bounds in the
job file. Leave `start_utc` as `null`.
The app uses the provider's [public sample access](https://www.adsbexchange.com/pull-data/).
The [sample page](https://www.adsbexchange.com/data-products/sample-data/)
sets out the dates and terms of use. Source gaps are listed in
`sample-manifest.json` and in the report warning.
The app checks cached file hashes and keeps damaged cache bytes before repair.
Repeat the download command to resume preparation. Verified completed days are
reused. Add `--refresh-gaps` to retry source files listed as unavailable.
In the desktop app, use **Retry unavailable source files** for this action.

For the sample's high-resolution flight traces, use
`--provider adsb-exchange-sample-hires` in the download or analysis command.
In the desktop app, select **Free evaluation sample: high resolution**.
Both options use the same discovery snapshots. Each keeps its own flight traces.
Prepared high-resolution data can be used with `--offline` and blank dates.

## Prepare data for offline use

To list available days without downloading flight files:

```powershell
soundgeo-cli.exe dates --provider webtrak-chicago --cache flight-cache --output available-dates.json
```

To prepare all available days, omit the dates:

```powershell
soundgeo-cli.exe download --provider webtrak-chicago --output flight-cache
```

Download flight data for the period you want to keep available. The worldwide and airport downloaders also
prepare the aircraft catalog. Add terrain bounds and a terrain cache if needed:

```powershell
soundgeo-cli.exe download --date 2026-09-01 --date-to 2026-10-31 --provider webtrak-chicago --output flight-cache --terrain-cache terrain-cache --south 41.65 --north 42.01 --west -87.98 --east -87.5
```

Keep the full cache folders. You can copy them to another computer with SoundGeo
and FFmpeg installed. Run the same download command to reuse complete files and
finish an interrupted download.

Analyze offline with the prepared cache:

```powershell
soundgeo-cli.exe analyze --config region.json --input recording.mp4 --cache flight-cache --provider webtrak-chicago --terrain-cache terrain-cache --offline --output report.json
```

Leave dates out of the command and job file to search every prepared date offline. The report estimates
the recording time from the matched sounds. Batched reports also list the dates searched.
Longer searches run in overlapping daily batches. This covers recordings across
midnight and keeps flight data for at most two adjacent days in memory at once.
The app compares results across all batches before reporting a location.

Offline mode disables network access during analysis. It reports missing or
invalid cache files. Prepare those files online, then repeat the offline run.

In the desktop app, use **Prepare data for offline use** with the selected flight
provider, date range, and terrain settings. Then select **Offline mode: use cached
data only**. Leave the dates blank to search the prepared cache.

## Download terrain

Set a search area in the job file. Add `--terrain-cache` to download its ground heights:

```powershell
soundgeo-cli.exe analyze --config "region.json" --date 2026-11-03 --cache "flight-cache" --terrain-cache "terrain-cache" --output "report.json"
```

To download terrain before analysis:

```powershell
soundgeo-cli.exe terrain --south 41.65 --north 42.01 --west -87.98 --east -87.5 --output "terrain-cache"
```

The program uses free [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/).
No account or API key is needed. Each tile covers one degree of latitude and longitude.

The program checks the compressed data and tile size before it saves a tile.
It calculates SHA-256 hashes and checks cached tiles before use.
A failed download stops the analysis. Valid earlier tiles remain in the cache.
The report records the source URL and file hash for each downloaded terrain tile.
Provider credits are saved as `TERRAIN-ATTRIBUTION.txt` in the cache.

Terrain supplies ground height. Missing samples use the configured fallback
elevation and add a report warning.

To use existing terrain without downloads, set `terrain` to its folder in the job file.
To allow missing tiles to download, also set `download_terrain` to `true`.
The desktop app has the same option under **Search area & terrain**.

## Source notices

The ADSB.lol archive uses the [ODbL 1.0 licence](https://opendatacommons.org/licenses/odbl/1-0/).
Other providers have separate terms. The downloader saves a source notice.
Follow each source's terms when you use or distribute its data.

See the [technical reference](technical-reference.md) for format details, altitude rules, search limits, and the sound model.

For long offline searches, see [checkpoint recovery](command-line.md#resume-an-interrupted-search).
