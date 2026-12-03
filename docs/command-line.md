# Command-line guide

[Back to SoundGeo](../README.md) | [Installation and Windows console extraction](installation.md)

Use `soundgeo-cli.exe` for scripts and scheduled tasks.
Processing commands run without a window or interactive prompts.
The `view` command opens the desktop application.

On Linux, use `./soundgeo-cli` in place of `soundgeo-cli.exe`.

## Check a recording first

Check the audio with the default detectors, without a date, search area or flight cache:

```powershell
soundgeo-cli.exe check-audio --input recording.mp4 --output audio-check.json
```

This check always runs offline. It records the file hash, decoded duration,
detected tones and sound peaks, and whether each method has enough observations
to attempt a search. It preserves existing output files. Add `--require-searchable`
to return exit code 3 when both methods lack enough evidence.
The check does not establish a location. Review the source for edits, added audio
and camera movement before running a location search.

## Settings and paths

Use a job JSON file to set the search area, terrain, search limits, and aircraft filters.
For example, save this as `region.json` for an unknown start time near Chicago Midway:

```json
{
  "media": "recording.mp4",
  "analysis_method": "passage_timing",
  "start_utc": null,
  "bounds": {"south": 41.65, "north": 42.01, "west": -87.98, "east": -87.5},
  "ground_m": 180,
  "ground_datum": "egm96"
}
```

Use this file with the analysis and download command examples.
Replace the area and ground height for your recording. The height is in metres above mean sea level.
The program uses its default values for settings that are not listed.

The `demo` command creates a complete example in `demo/job.json`.

```powershell
soundgeo-cli.exe demo --output demo
soundgeo-cli.exe analyze --config demo/job.json --output reports/demo.json
```

Set `start_utc` to `null` when the recording start time is unknown.
For Doppler searches, set `bounds` to `null` to search the area covered by the imported flight data.
Flight passage timing requires a search area.

The flight-corridor search divides large jobs into batches automatically.
It checks each batch before it compares sound curves. Matching keeps access
to all flight tracks across batch boundaries.
Use `--max-hypotheses` to set the budget for each batch:

```powershell
soundgeo-cli.exe analyze --config "job.json" --max-hypotheses 50000000 --output "report-larger-search.json"
```

The limit can be between 100 and 100,000,000.
The report records the limit and each automatic division. Total work across
dates and proposal batches can exceed the limit for one batch.

Use `--search-threads` to set the maximum CPU workers for flight-corridor matching:

```powershell
soundgeo-cli.exe analyze --config "job.json" --search-threads 8 --output "report.json"
```

The default is up to four workers. The program caps the worker count at the
available CPU capacity. The progress log shows the count used. In the desktop
app, set **Flight-corridor workers** under **Advanced audio & search**.

Paths in a job file are relative to that file.
Paths supplied with `--input`, `--tracks`, `--cache`, and `--terrain-cache` are relative to the current directory.
These command-line options replace the related job settings.
The `--date` option selects automatic downloads. It takes priority over `--tracks`.

## Choose a matching method

To use flight passage timing, add `--method passage-timing`:

```powershell
soundgeo-cli.exe analyze --config "region.json" --input "recording.mp4" --method passage-timing --date 2026-11-04 --provider webtrak-chicago --cache "flight-cache" --output "report.json"
```

Set the search area in `region.json`. Leave `start_utc` empty or set it to `null`.
The app compares the result with 19 versions that shuffle blocks of sound peaks.
It also checks for competing locations across the searched area.
Timing details are in the report's `timing` field. For a result with status
`candidates_found`, read the area center from `timing.region.latitude` and
`timing.region.longitude`. The region covers the competitive search points.
Its `enclosing_radius_m` field gives the radius of that region.
Older reports can have no region field. Individual search candidates remain in
`timing.search.candidates`. The top-level `candidates` field is for Doppler results.
Reports preserve diagnostic results from failed checks.

In the desktop app, select **Flight passage timing** under **Sound matching method**.
Set a search area before you start. The default method for older jobs remains **Doppler curves**.

The search area must fit the timing grid budget. SoundGeo checks this before
downloading flight data. If the area is too large, reduce it or choose coarser
**Grid spacing (m)** under **Advanced audio & search**. For example, a 50 km
visual search radius fits the default 50,000-point budget at 500 m spacing;
the default 300 m spacing needs a smaller area. The app preserves your choices.

The timing search uses aircraft within 500 m of each candidate position by default.
To include more distant aircraft, add this setting to the job file:

```json
"timing_options": {
  "maximum_passage_distance_m": 1000
}
```

This is the three-dimensional distance from the aircraft to the candidate position.
Set it between 100 and 5,000 m.

## Run and export an analysis

Use existing flight data:

```powershell
soundgeo-cli.exe analyze --input "recording.mp4" --tracks "flight-data" --output "report.json"
```

Download missing flight data. Use the search area and other settings in `region.json`:

```powershell
soundgeo-cli.exe analyze --config "region.json" --input "recording.mp4" --date 2026-11-03 --cache "flight-cache" --output "report.json"
```

See [flight data and offline use](flight-data.md) for provider-specific downloads,
terrain preparation and cache recovery.

To search more than one possible date, add `--date-to`:

```powershell
soundgeo-cli.exe analyze --config "region.json" --date 2026-11-01 --date-to 2026-11-03 --cache "flight-cache" --output "report.json"
```

To write only JSON to standard output, use `--output - --quiet`:

```powershell
soundgeo-cli.exe analyze --config "job.json" --input "next.mp4" --output - --quiet
```

Progress messages go to standard error. The `--quiet` option removes progress messages but keeps errors.
Use `soundgeo-cli.exe --help` or `soundgeo-cli.exe analyze --help` to see the available options.

## Results and exit codes

The report contains possible locations, detected sounds, matched flights, warnings, and the settings used.
Each possible location includes an estimated recording start time and the evidence for each match.

To reject ambiguous results in a script, add `--require-unambiguous`:

```powershell
soundgeo-cli.exe analyze --config "job.json" --output "report.json" --require-unambiguous --quiet
```

The program saves the report before it returns a result code.
This option checks the report status.

| Report status | Meaning |
| --- | --- |
| `insufficient_evidence` | No location passed the model checks. |
| `ambiguous` | More evidence is necessary, or different answers fit the recording. |
| `candidates_found` | A result passed the current model checks. |

| Exit code | Meaning |
| --- | --- |
| `0` | Analysis finished. This can include an empty result. |
| `1` | An input, processing, or file error occurred. |
| `2` | A command-line argument was invalid. |
| `3` | Analysis found no candidate, and `--require-match` was set. |
| `4` | A result remained ambiguous, and `--require-unambiguous` was set. |

The `--require-unambiguous` option also returns code `3` when there is no candidate.

For Doppler analysis, the location screen uses the current 1 km target and
allows a two-thirds sound consensus. Competitive recording times can remain
uncertain even when the location screen passes; see `doppler_assessment` in
the JSON report and the [screening limits](limitations.md#search-and-result-interpretation).
The program writes the report before it returns code `3` or `4`.
The `--require-match` option checks for candidates.
Check the report status and supporting evidence in automation.

## Resume an interrupted search

For offline Doppler archive searches, including a single prepared date, add
`--date-checkpoints checkpoints` to the
`analyze` command. Repeat the same command after an interruption to reuse fully
refined flight-proposal batches. Searches across multiple dates also reuse complete
date batches. Passage-timing checkpoints support multiple dates.
The proposal batch running at interruption is repeated. The final report still
requires every planned proposal batch and date. Keep the checkpoint folder
outside the flight and terrain folders.
The SoundGeo executable, recording, settings, dates, reference files and terrain
must stay unchanged. Audio is decoded again on each run; its extracted observations
must also match before results are reused. Use a new checkpoint folder after
changing these inputs. The program checks every planned date batch before returning
a location report.
