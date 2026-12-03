# SoundGeo

SoundGeo searches for where an audio or video recording was made by comparing
aircraft sounds with historical flight paths. It can work with an unknown
recording start time. Optional local tools read visual clues and transcribe
speech with English translation.

**Experimental:** the location target is within 1 km. Results are hypotheses to
review; see the [limitations](docs/limitations.md) and [validation record](validation/README.md).

## How to get started

1. **Download and open SoundGeo.** Get the Windows x64 EXE from
   [Releases](https://github.com/Donovoi/soundgeo/releases) and run it; its media,
   download and OCR tools are included. For Linux or console scripts, follow
   [installation](docs/installation.md). To explore first, choose **Try a synthetic demo**.
2. **Choose a recording.** Select or drop an audio/video file, or expand
   **Or paste a video / page URL**, paste the link, select **Find media**, choose
   a clip, then **Download and use selected clip**.
3. **Check Recording requirements.** SoundGeo automatically checks duration
   and detected sounds. The minimums are listed below. Choose an eligible method
   under **Sound matching method**.
4. **Set the search inputs.** Keep **Download missing flight data automatically**
   enabled. Enter a possible UTC date range, or leave dates blank to search
   available days. Leave **Recording time** empty if unknown. Set a search area
   when known; flight passage timing requires one. Set ground elevation or enable
   **Download missing terrain from free sources**.
5. **Choose optional clues.** Tick speech translation or video-text reading to
   include them in analysis. To use visual geography, run **Inspect frames only**
   under **Video clues (optional)**, review the suggestions and apply a reviewed
   area before the aircraft search. Large speech and vision models download on demand.
6. **Select Analyze recording.** Watch the background status and download
   progress; **Cancel task** remains available. Review candidates, competing
   locations and warnings, then export the JSON report.

Processing stays on your computer. Required flight data downloads automatically
and verified cached files are reused. New archives can take several GB, and
broad searches with an unknown recording time can take hours. Use
[offline preparation](docs/flight-data.md#prepare-data-for-offline-use) before
working without internet. Hover over controls for explanations.

## Recording minimums

| Method | Minimum to attempt desktop location analysis |
| --- | --- |
| Doppler curves | 20 seconds and 2 separate detected pitch curves |
| Flight passage timing | 8 continuous minutes, 6 detected sound peaks and a search area |

Both methods support up to 2 hours of audio. These checks do not establish that
sounds are aircraft or that a location is correct. Optional speech and video
clues can still run when the recording does not meet the location minimums.
See the [desktop guide](docs/desktop-guide.md) for checks, progress and result handling.

## Documentation

| I want to... | Read |
| --- | --- |
| Install, verify a download or use the Windows console tools | [Installation](docs/installation.md) |
| Understand the desktop workflow and background status | [Desktop guide](docs/desktop-guide.md) |
| Download a recording from a link | [URL downloads](docs/url-intake.md) |
| Choose flight sources, prepare offline data or download terrain | [Flight data and offline use](docs/flight-data.md) |
| Run commands, configure jobs, resume searches or interpret exit codes | [Command-line guide](docs/command-line.md) |
| Review geographic clues from video frames | [Visual geographic clues](docs/visual-geolocation.md) |
| Read visible place names and clocks | [Video text clues](docs/video-clues.md) |
| Transcribe speech and translate to English | [Local speech analysis](docs/speech.md) |
| Understand the sound model and search rules | [How the search works](docs/technical-reference.md#how-the-search-works) |
| Check accuracy, known limits and test evidence | [Limitations](docs/limitations.md) · [Validation](validation/README.md) |
| Build, test or release SoundGeo | [Development](docs/development.md) · [Releasing](docs/releasing.md) |

## Method inspiration

SoundGeo is an independent implementation inspired by
[colsto's explanation](https://www.youtube.com/watch?v=UytYrhYLOKI).
The [original audio recording](https://www.youtube.com/watch?v=4CxVxuMVkMc) is also available.
