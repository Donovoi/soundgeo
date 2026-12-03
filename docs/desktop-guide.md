# Desktop guide

[Back to getting started](../README.md#how-to-get-started) | [Installation](installation.md)

## Choose a recording and check its minimums

Hover over any app button for an explanation of its action and what to do next.
Tooltips also cover disabled buttons, checkboxes, dropdown choices, result tabs,
links and expandable section headings.

**Recording requirements** is visible immediately. Choosing, dropping or
downloading a recording starts a local duration and sound check automatically.
It shows the measured duration, detected sound counts and whether each method
meets its input minimum:

| Method | Minimum for desktop location analysis |
| --- | --- |
| Doppler curves | 20 seconds of audio and 2 separate detected pitch curves. |
| Flight passage timing | 8 minutes of continuous audio and 6 detected sound peaks; a search area is also required. |

The default is **Doppler curves**. If only passage timing meets the minimum,
scroll down the left sidebar to **Sound matching method** and choose
**Flight passage timing**. It also needs a search area; a reviewed visual
suggestion can provide one.

Both methods support at most 2 hours of audio. Stream metadata gives an early
duration estimate; the completed check uses decoded audio. Detected sounds can
come from music or speech. Meeting these minimums permits a search and does not
verify aircraft, uninterrupted recording, or a location within 1 km.
The check downloads no flight data. Analysis reuses the scan after verifying
the file and detector settings. A changed file or settings requires another check.
Below-minimum recordings can still run checked video-clue or speech options;
their location search is skipped without downloading flight data.

## Run an analysis

1. Start the downloaded SoundGeo application.
2. Select a recording, drag a file into the window, or open **Or paste a video / page URL**. Paste the link, select **Find media**, choose the clip, then **Download and use selected clip**.
3. Keep **Download missing flight data automatically** selected.
4. Leave the dates blank to find and search available days. You can also enter a UTC date range.
5. Use the default flight cache, or select another folder in the flight-data settings.
6. Leave **Recording time** empty if you do not know the start time.
7. Set a search area if you know the region.
8. Enter an approximate ground elevation, or select **Download missing terrain from free sources**.
9. Select **Analyze recording**.
10. Read the result and its warnings. Export the JSON report if necessary.

If the timing search reports too many grid points, open **Advanced audio &
search** and increase **Grid spacing (m)**. This keeps the same area and evaluates
fewer locations. For example, a 50 km visual radius uses about 40,000 points at
500 m spacing, within the 50,000-point limit. You can instead review a smaller
area if the evidence supports it. The app checks this limit before downloading
flight data.

Select **Try a synthetic demo** to create a test recording and example flight data.
The demo runs offline.

## Downloads and background progress

While a task runs, the main panel shows **Working in the background**, its current
operation, elapsed time and the time since the worker last sent an update.
Combined analysis lists video clues, speech and location search in order, with
each stage marked waiting, working, complete or needing attention. **Cancel task**
stays visible. Progress bars describe the current operation and can restart for
another stage or file. Completion, cancellation and errors remain visible.
An optional clue failure does not stop the other stages; cancellation stops the
remaining work. A finished analysis can still report no location or ambiguity.

URL discovery and download progress, cancellation and errors appear beside the
URL controls. A completed download shows its title, size and duration and selects
it as the recording and starts the local requirements check. Once the check
finishes, choose **Analyze downloaded recording** or **Analyze recording**.
Both buttons use the same input checks and selected options.

If the site blocks the download, follow the message beside the URL controls.
You can continue with **Choose recording** and a local copy. See
[blocked downloads](url-intake.md#if-a-download-is-blocked) for recovery steps.

Flight downloads are enabled by default. When an eligible location search needs
data, SoundGeo verifies and reuses cached files and downloads missing files
automatically, with progress. **Offline mode** explicitly blocks downloads;
the requirements panel shows this and offers **Go online and download missing
flight data**. That action changes the setting; **Analyze recording** starts
the search. Selecting local flight files also shows that automatic downloads
are off, with an action to enable them.
New desktop caches use the user's SoundGeo cache folder instead of the launch
folder. An existing `flight-cache` folder in the launch folder is reused. You
can still choose an existing cache in the flight-data settings.

Doppler shows the total planned hypotheses and batches before matching and keeps
that summary beside live progress. Broad searches with an unknown recording time
can take hours; every batch must finish before a location report is available.
For command-line recovery, see [resumable searches](command-line.md#resume-an-interrupted-search).

## Optional analysis

- [Visual geographic clues](visual-geolocation.md): inspect frames, review suggested places and apply a search area. Use **Inspect frames only** first when you want those clues to guide the aircraft search.
- [Visible names and clocks](video-clues.md): read text with local OCR.
- [Speech and English translation](speech.md): tick **Transcribe speech and translate to English**.

Large speech and vision models download on demand and stay in a reusable cache.
The linked guides list download sizes and memory requirements.

## Review the result

Inspect matched and unmatched sounds, competing locations, inferred times and
warnings before exporting the JSON report. A map link sends the selected
coordinates to OpenStreetMap when opened. See [result statuses](command-line.md#results-and-exit-codes),
[limitations](limitations.md) and the [validation record](../validation/README.md).

See [flight data and offline use](flight-data.md) for providers, cache preparation,
terrain and download recovery.
