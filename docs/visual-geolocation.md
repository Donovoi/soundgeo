# Visual geographic clues

The optional frame workflow uses local Qwen3.5-9B vision inference through the
pinned llama.cpp multimodal helper. Both use open-source licenses. No hosted AI
service or API key is involved. The default is off. Model weights download on
first use and are checked against their pinned size and SHA-256. The manifest
is in `src/scene/models.json`. Downloads use SoundGeo's existing resumable model
cache and parallel downloader when available.

The Q4_K_M language model and F16 visual encoder occupy 6,598,688,544 bytes
combined. Allow about 12 GB of free RAM. Processing defaults to two CPU threads.
Allow several minutes for a
run; time and memory use depend on frame count and hardware. Choose a different
cache folder before downloading if the system drive has insufficient space.
The helper executable and its libraries belong in the application bundle;
the large model files remain separate downloads.

## Workflow

Use the clearest available copy. Small signs, aircraft liveries and distant
buildings can be misread in low-resolution footage; enlarging a frame does not
restore missing detail. Compare each claim with the saved frame before using it.

1. Select a video or use the URL downloader. Open **Video clues (optional)**.
2. Select **Inspect frames only**, or check **Inspect geographic clues in
   frames** before **Analyze recording**. Three evenly spaced frames are the
   default; the control allows one to six.
3. Inspect the exact sampled frames and timestamps. Check that quoted text is
   readable and that described objects are present.
4. Review the hypotheses, contradictory or missing evidence, and map checks.
   Compare spatial relationships such as a road beside a river, coastline
   direction, intersections and landmark placement. Repeated views of one
   object add context but are not independent clues.
5. Choose an area only after review. GeoNames supplies named-feature coordinates.
   Homonymous places remain separate matches. For a name such as
   `Los Angeles International Airport (LAX)`, both parts must match names or
   aliases on the same GeoNames feature; qualifiers are never simply discarded.
   A locality or landmark can supply
   the center of a user-chosen search radius. GeoNames administrative features
   cannot supply that center even if the model labels them as a locality. Country and region suggestions
   require manually selected bounds. The model cannot supply coordinates.
6. Select **Analyze recording** for the aircraft search. Existing visual evidence
   is reused when its inputs are unchanged. The date, recording clock and audio
   evidence requirements still apply. Missing flight data downloads under the
   normal online settings when a valid search needs it.
   For passage timing, the selected area must also fit its grid budget. A warning
   appears beside Analyze when it does not. Choose a smaller reviewed radius or
   coarser grid spacing in **Advanced audio & search** before starting the aircraft
   search. Invalid grids stop before flight downloads; optional clue stages can
   still run.

The combined workflow examines frames, reads optional OCR, transcribes optional
speech, and runs the aircraft search in order. Until a suggestion is reviewed,
the search uses its existing settings. A visual error is shown without discarding
completed reports. Cancel stops the helper process and skips pending stages.
No network upload is performed during inference. Offline mode blocks model and
place-data downloads; missing place data retains the visual evidence with a
lookup warning.

## Apply or export a reviewed area

Review the suggestions first. For a matched locality or landmark, choose a
search radius and select **Use reviewed area**. For a broad region, set the
search bounds in the sidebar and select **Use current bounds for reviewed
suggestion**. Then select **Analyze recording**. These actions record a visual
prior in the aircraft report. The radius defines the search scope. It is not
an accuracy estimate. Neither the recording date nor its clock is inferred.

**Save geographic clue report…** exports the sampled images, clues, alternatives,
map checks and source hashes as JSON. **Clear visual area** removes the prior
and its active bounds. See [limitations](limitations.md#visual-geographic-reasoning).

## Command line

```powershell
soundgeo-cli.exe scene-clues --input recording.mp4 --frames 3 --output geographic-clues.json
soundgeo-cli.exe view-scene geographic-clues.json
```

Use `--cache` to choose the model folder, `--country` to select a place catalog,
or `--gazetteer` for an existing GeoNames file. `--offline` requires cached models
and place data. The CLI writes suggestions; it does not apply a search area.
Model files are downloaded separately from the application. Source builds need
the pinned `llama-mtmd-cli` helper produced by `scripts/build_speech_tools.py`.

## Evidence and review

Each observation cites numbered frames. Hypotheses cite those observations and
include possible contradictions and independent verification steps. The parser
rejects unknown fields, nonexistent frame references, unsupported clue references,
invented coordinate fields and incomplete JSON. Exact repeated observations are
merged with their frame references; exact repeated hypotheses are merged after
remapping their supporting clues. The report records when this happened.
If uncertainty merely repeats a supporting reason, the app flags it for review.
New model output must phrase verification as actions still to do. The app has
not opened external maps or photographs; the UI explicitly labels model claims
as unverified, including when an older report asserts confirmation. Camera
viewpoint, overlays and map geometry still require independent checking.
Each new observation also records whether the model considers it geographically
distinctive. Generic sand, waves and sky should lead to abstention. Suggestions
that cite no observation rated distinctive are withheld from place lookup and
area selection. Their original text remains in `withheld_suggestions` and an
inspection-only panel. A distinctive rating is still a model judgment, not a
verified geographic fact. Older reports leave that rating unspecified.
These structural checks do not
establish that the model's observations or geographic conclusions are correct.
Quoted signs and place names use the bundled fonts for Chinese, Arabic and Indic
scripts. Right-click a script preview to copy its full text. Missing characters
or clipped lines are labelled, and the JSON retains the original text.

The JSON report embeds bounded PNG frames and records their hashes, media hash,
model revisions, runtime hash, prompt and chat-template hashes, inference settings, place-data source,
warnings and network setting. Save it with **Save geographic clue report…**.
Exports preserve existing files and the recording.
Use `soundgeo-cli view-scene geographic-clues.json` to inspect a saved report
without loading models. Saved reports open for review; applying an area requires
a fresh analysis of the selected recording.

An applied area records the evidence-report hash, media hash, model, prompt,
place, review time and bounds in `job.visual_prior`. Location reports identify
the search as visual-assisted. Changing those bounds invalidates the prior until
it is cleared or reviewed again. The recording hash is checked before aircraft
analysis. Keep visual-assisted accuracy measurements separate from audio-only
benchmarks. See [limitations](limitations.md#visual-geographic-reasoning).

## Local inference settings

The model runs without thinking output using the publisher's general-purpose
non-thinking sampling values: temperature 0.7, top-p 0.8, top-k 20, min-p 0,
presence penalty 1.5 and repetition penalty 1.0. The last 1,024 tokens are used
for the presence penalty. SoundGeo records seed 42, a 4,096-token output limit,
768 image tokens per frame and a context budget that grows with frame count.
A fixed seed helps repeat a run on the same runtime; different machines or
backends may produce different results. Older reports leave these settings
unspecified rather than filling in current defaults.

## Method sources

The inspection sequence follows public geolocation practice: observe visible
features, form alternatives, then verify their spatial relationships. Useful
references are Bellingcat's [feature-based OpenStreetMap search guide](https://www.bellingcat.com/resources/how-tos/2023/05/08/finding-geolocation-leads-with-bellingcats-openstreetmap-search-tool/)
and its [evaluation of model-assisted geolocation](https://www.bellingcat.com/resources/how-tos/2025/06/06/have-llms-finally-mastered-geolocation/).
The app does not connect to those services automatically or incorporate their
articles as runtime data.

Model information: [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B),
[pinned Unsloth GGUF conversion](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/tree/3885219b6810b007914f3a7950a8d1b469d598a5),
and [llama.cpp](https://github.com/ggml-org/llama.cpp).

If place lookup cannot finish, the report keeps the visual clues and shows an
attention message. This is different from a successful lookup with no matching
names. Review the download details, then retry **Inspect frames only**, or choose
a prepared GeoNames file in **Video clues**. Mapped areas require a completed
lookup; independently reviewed manual bounds remain a separate choice.

If the model returns a malformed report, SoundGeo applies no visual area and
saves up to 64 KiB of its raw text under the vision cache's `diagnostics` folder.
The error shows the saved path. These local files can contain text described
from your recording; inspect them before sharing. Retry **Inspect frames only**
or reduce **Frames to inspect**. Place suggestions still require review.
