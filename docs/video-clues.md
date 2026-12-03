# Visible names and clocks

[Back to SoundGeo](../README.md) | [Visual geographic reasoning](visual-geolocation.md)

SoundGeo can read visible place names and clocks from a video. This option uses
local text recognition. It produces a separate JSON report with the text, frame
times, and matching places on a map. Audio searches keep their own results.

In the desktop app, open **Video clues (optional)** and tick **Read video clues
during analysis**, then choose **Analyze recording**. SoundGeo checks for a video
stream, prepares missing place data, reads the text, and continues the location
analysis. Progress appears as it works. A video-clue error is shown alongside the
results and does not stop location analysis. Completed clues remain available if
the flight-data setup needs attention.

The default **ALL** catalog covers the world and is a large download. Enter a
two-letter country code such as `GB`, `US` or `AU` for a smaller catalog when
appropriate. This selects the place names that can match; it does not set the
location-search area. Downloaded data is verified and reused from the app's cache,
including in offline mode. Audio-only recordings do not download place data.

## Controls and exports

Use **Read video clues only** to scan a video without running location analysis.
Hover over each control for instructions. **Advanced video settings** contains
optional overrides:

| Control | Purpose |
| --- | --- |
| Choose GeoNames .txt… | Use an already extracted place-name database instead of automatic preparation. |
| Use automatic place data | Clear the database override and use the selected country's cache. |
| Prepare place data… | Prepare the selected country's data in a chosen folder, for example before going offline. |
| Choose Tesseract… | Select an OCR executable if the bundled or system tool is unsuitable. |
| Choose Tesseract language folder… | Select the folder containing `eng.traineddata`. Video OCR currently uses English. |
| Use default OCR tools | Clear the OCR overrides and return to the bundled or system tools. |

The **Save video clue report…** button exports the text, frame times, matches and
source hashes as JSON. Review the text and named places alongside the location
results; see the [video-clue limitations](limitations.md).

## Prepare OCR and place data for offline use

The Windows EXE includes Tesseract and English language data. On other platforms,
install [Tesseract 5](https://tesseract-ocr.github.io/tessdoc/Installation.html)
with its English model and keep FFmpeg and FFprobe together. Prepare free
[GeoNames](https://www.geonames.org/) place data before going offline:

```powershell
soundgeo-cli.exe video-data --country ALL --output video-data
```

Use a two-letter country code such as `US` to prepare one country. GeoNames data
uses the [CC BY 4.0 license](https://creativecommons.org/licenses/by/4.0/).
Copy the `.txt` and `.source.json` files to the offline computer. The Windows EXE
contains the required tools; other installations also need Tesseract, its
`tessdata` folder, FFmpeg and FFprobe on that computer.

```powershell
soundgeo-cli.exe video-clues --input recording.mp4 --gazetteer video-data/allCountries.txt --offline --output video-clues.json
```

Use `--tesseract`, `--tessdata`, and `--ffmpeg` to set tool paths if needed.
Use `--frames 6` to read more frames. Use `--output -` for JSON on standard output.
Read JSON output as UTF-8.
The `--require-match` option returns exit code 3 if no place names match.
Read all entries in `places` and the source text in `frames`.
