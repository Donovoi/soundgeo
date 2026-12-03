//! Local frame interpretation. Suggestions become search priors only after review.
mod evidence;
use crate::{
    Control, Job, Progress, audio,
    speech::{ModelFile, runtime},
    visual,
};
use anyhow::{Context, Result, ensure};
use base64::{Engine as _, engine::general_purpose::STANDARD};
pub use evidence::{Clue, Hypothesis, Interpretation, PlaceMatch, ReviewedArea, Scale};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    io::Write,
    path::{Path, PathBuf},
    time::Duration,
};

#[derive(Clone, Debug)]
pub struct Options {
    pub enabled: bool,
    pub frames: usize,
    pub threads: usize,
    pub cache: PathBuf,
    pub gazetteer: PathBuf,
    pub country: String,
    pub place_cache: PathBuf,
}
impl Default for Options {
    fn default() -> Self {
        Self {
            enabled: false,
            frames: 3,
            threads: 2,
            cache: crate::visual_data::default_cache().join("vision"),
            gazetteer: PathBuf::new(),
            country: "ALL".into(),
            place_cache: crate::visual_data::default_cache(),
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Frame {
    pub number: usize,
    pub offset_s: f64,
    pub sha256: String,
    /// Embedded evidence makes the report portable without external image paths.
    pub png_base64: String,
}
impl Frame {
    pub fn image(&self) -> Result<image::RgbaImage> {
        ensure!(
            self.png_base64.len() <= 8 * 1024 * 1024,
            "Frame exceeds display limit"
        );
        let bytes = STANDARD.decode(&self.png_base64)?;
        ensure!(
            format!("{:x}", Sha256::digest(&bytes)) == self.sha256,
            "Frame hash mismatch"
        );
        let mut reader =
            image::ImageReader::with_format(std::io::Cursor::new(bytes), image::ImageFormat::Png);
        let mut limits = image::Limits::default();
        limits.max_image_width = Some(1280);
        limits.max_image_height = Some(960);
        limits.max_alloc = Some(16 * 1024 * 1024);
        reader.limits(limits);
        let image = reader.decode()?;
        ensure!(
            image.width() <= 1280 && image.height() <= 960,
            "Frame exceeds image dimensions"
        );
        Ok(image.into_rgba8())
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct InferenceSettings {
    pub seed: u32,
    pub temperature: f32,
    pub top_p: f32,
    pub top_k: usize,
    pub min_p: f32,
    pub presence_penalty: f32,
    pub repeat_penalty: f32,
    pub repeat_last_n: usize,
    pub context_tokens: usize,
    pub max_output_tokens: usize,
    pub image_max_tokens: usize,
    pub threads: usize,
    pub thinking: bool,
}
impl InferenceSettings {
    fn for_frames(frames: usize, threads: usize) -> Self {
        Self {
            seed: 42,
            temperature: 0.7,
            top_p: 0.8,
            top_k: 20,
            min_p: 0.,
            presence_penalty: 1.5,
            repeat_penalty: 1.,
            repeat_last_n: 1024,
            context_tokens: (4096 + 2048 + 768 * frames).div_ceil(1024) * 1024,
            max_output_tokens: 4096,
            image_max_tokens: 768,
            threads,
            thinking: false,
        }
    }
    fn arguments(&self) -> Vec<String> {
        [
            ("--seed", self.seed.to_string()),
            ("--temp", self.temperature.to_string()),
            ("--top-p", self.top_p.to_string()),
            ("--top-k", self.top_k.to_string()),
            ("--min-p", self.min_p.to_string()),
            ("--presence-penalty", self.presence_penalty.to_string()),
            ("--repeat-penalty", self.repeat_penalty.to_string()),
            ("--repeat-last-n", self.repeat_last_n.to_string()),
            ("-c", self.context_tokens.to_string()),
            ("-n", self.max_output_tokens.to_string()),
            ("--image-max-tokens", self.image_max_tokens.to_string()),
            ("-t", self.threads.to_string()),
            ("-tb", self.threads.to_string()),
        ]
        .into_iter()
        .flat_map(|(flag, value)| [flag.to_owned(), value])
        .collect()
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Report {
    pub method: String,
    pub status: String,
    pub media_sha256: String,
    pub created_utc: String,
    pub models: Vec<ModelFile>,
    pub runtime_sha256: String,
    pub prompt_sha256: String,
    pub chat_template_sha256: String,
    pub network_disabled: bool,
    /// Older reports did not record sampler settings; never guess their values.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub inference: Option<InferenceSettings>,
    pub frames: Vec<Frame>,
    pub interpretation: Interpretation,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub withheld_suggestions: Vec<Hypothesis>,
    pub places: Vec<PlaceMatch>,
    pub gazetteer_sha256: Option<String>,
    pub gazetteer_source: Option<crate::visual_data::Source>,
    pub warnings: Vec<String>,
}

impl Report {
    /// No catalog result is available; this is different from a completed lookup
    /// that found no matching names. Older mapped reports remain readable.
    pub fn place_lookup_incomplete(&self) -> bool {
        !self.interpretation.hypotheses.is_empty()
            && self.places.is_empty()
            && self.gazetteer_sha256.is_none()
    }

    pub fn validate(&self) -> Result<()> {
        ensure!(
            (1..=6).contains(&self.frames.len()),
            "Visual report needs 1 to 6 evidence frames"
        );
        let mut all = self.interpretation.clone();
        all.hypotheses
            .extend(self.withheld_suggestions.iter().cloned());
        evidence::parse(&serde_json::to_string(&all)?, self.frames.len())?;
        if self
            .interpretation
            .clues
            .iter()
            .all(|clue| clue.distinctive.is_some())
        {
            let mut accepted = self.interpretation.clone();
            ensure!(
                evidence::withhold_unsupported(&mut accepted).is_empty(),
                "Visual report offers a suggestion without a distinctive supporting clue"
            );
        }
        for (index, frame) in self.frames.iter().enumerate() {
            ensure!(
                frame.number == index + 1 && frame.offset_s.is_finite() && frame.offset_s >= 0.,
                "Invalid visual frame identity or time"
            );
            frame.image()?;
        }
        ensure!(
            self.places.len() <= 300
                && self
                    .places
                    .iter()
                    .all(|p| p.hypothesis < self.interpretation.hypotheses.len()
                        && p.latitude.is_finite()
                        && p.longitude.is_finite()
                        && p.latitude.abs() <= 90.
                        && p.longitude.abs() <= 180.
                        && p.source_url == format!("https://www.geonames.org/{}", p.geoname_id)),
            "Invalid mapped visual places"
        );
        Ok(())
    }
}

pub fn models() -> Result<Vec<ModelFile>> {
    let entries: Vec<ModelFile> = serde_json::from_str(include_str!("scene/models.json"))?;
    ensure!(
        entries.len() == 2,
        "Vision requires a language model and a visual encoder"
    );
    for entry in &entries {
        entry.validate()?;
    }
    Ok(entries)
}

/// Disabled means no media access, model load, or download.
pub fn analyze(
    media: &Path,
    ffmpeg: Option<&Path>,
    options: &Options,
    control: &Control,
    progress: &Progress<'_>,
) -> Result<Option<Report>> {
    if !options.enabled {
        return Ok(None);
    }
    ensure!(
        (1..=6).contains(&options.frames),
        "Choose 1 to 6 frames for visual reasoning"
    );
    ensure!(
        (1..=16).contains(&options.threads),
        "Choose 1 to 16 visual reasoning workers"
    );
    progress("Checking video before downloading visual models", 0.);
    let video = visual::Options {
        media: media.into(),
        ffmpeg: ffmpeg.map(Path::to_path_buf),
        frames: options.frames,
        ..Default::default()
    };
    let (start, duration, packets) = visual::probe_video(&video, control)?;
    let count = options.frames.min(packets);
    ensure!(count > 0, "No video frames are available");
    let (mut inference, helper) = runtime::command("llama", "llama-mtmd-cli")?;
    let model_files = models()?;
    let model = model_files[0].ensure(&options.cache, control, progress)?;
    let projector = model_files[1].ensure(&options.cache, control, progress)?;
    progress("Hashing the recording for visual evidence", 0.);
    let media_sha256 = visual::hash_file(media, control)?;
    let temporary = tempfile::tempdir()?;
    let ffmpeg = audio::ffmpeg_path(&Job {
        ffmpeg: ffmpeg.map(Path::to_path_buf),
        ..Default::default()
    });
    let canonical = media.canonicalize()?;
    let mut frames = Vec::new();
    let mut paths = Vec::new();
    for i in 0..count {
        control.check()?;
        let offset = duration * (i as f64 + 0.5) / count as f64;
        progress(
            &format!(
                "Preparing visual evidence: frame {} of {count} at {offset:.1}s",
                i + 1
            ),
            i as f32 / count as f32,
        );
        let path = temporary.path().join(format!("frame-{}.png", i + 1));
        extract_frame(&canonical, &ffmpeg, start + offset, &path, control)?;
        let bytes = std::fs::read(&path).context("No frame was available at the sampled time")?;
        ensure!(
            !bytes.is_empty() && bytes.len() <= 6 * 1024 * 1024,
            "Invalid visual evidence frame"
        );
        frames.push(Frame {
            number: i + 1,
            offset_s: offset,
            sha256: format!("{:x}", Sha256::digest(&bytes)),
            png_base64: STANDARD.encode(bytes),
        });
        paths.push(path);
    }
    let schema = evidence::schema(count).to_string();
    let prompt = format!(
        "{}\nThere are {count} frames, in chronological order. Frame numbers are 1 through {count}.\nThe required JSON schema is:\n{schema}",
        include_str!("scene/prompt.txt")
    );
    let settings = InferenceSettings::for_frames(count, options.threads);
    inference
        .arg("-m")
        .arg(model)
        .arg("--mmproj")
        .arg(projector)
        .args([
            "-ngl",
            "0",
            "--no-mmproj-offload",
            "--jinja",
            "--chat-template",
            include_str!("scene/chat.jinja"),
            "--no-warmup",
        ])
        .args(settings.arguments())
        .arg("--json-schema")
        .arg(schema)
        .arg("-p")
        .arg(&prompt);
    for path in &paths {
        inference.arg("--image").arg(path);
    }
    let output = runtime::capture(
        &mut inference,
        temporary.path(),
        "Examining frames locally: signs, roads, landmarks and landscape",
        control,
        progress,
        Duration::from_secs(3600),
        || Ok(()),
    )?;
    let mut interpretation = evidence::parse_generated(&output, count)
        .map_err(|error| retain_rejected_output(&output, &options.cache, error))?;
    let (duplicate_clues, duplicate_hypotheses) = evidence::deduplicate(&mut interpretation);
    let withheld_suggestions = evidence::withhold_unsupported(&mut interpretation);
    let mut warnings = vec![
        "Visual descriptions and geographic suggestions are model output and need human review. They are not verified facts, probabilities or a 1 km location result.".into(),
        "Frames are sampled at evenly spaced times. Brief clues and edits can be missed. Repeated views are not independent evidence.".into(),
        "GeoNames matches establish that a named feature exists, not that the camera was there. Review alternatives, map geometry and contradictory clues.".into(),
        "The model has not searched maps, street view or external photographs. Any wording that claims confirmation is unverified model output. Verification suggestions are checks still to do, and the camera viewpoint remains unverified.".into(),
        "No video frames are uploaded. Optional model and place-data downloads use the network; inference runs locally. No aircraft search, date or bounds are set automatically.".into()];
    if duplicate_clues + duplicate_hypotheses > 0 {
        warnings.push(format!("Merged {duplicate_clues} repeated observations and {duplicate_hypotheses} repeated suggestions. Repetition is not additional evidence."));
    }
    if !withheld_suggestions.is_empty() {
        warnings.push(format!("Withheld {} suggestions because none of their supporting observations was rated distinctive by the model. The original guesses remain in withheld_suggestions for inspection. Specificity ratings also need human review.", withheld_suggestions.len()));
    }
    if interpretation
        .hypotheses
        .iter()
        .any(Hypothesis::repeats_support_as_uncertainty)
    {
        warnings.push("The model repeated support as uncertainty for a suggestion. It did not provide independent counterevidence; review that suggestion especially carefully.".into());
    }
    let mut places = Vec::new();
    let mut gazetteer_sha256 = None;
    let mut gazetteer_source = None;
    if !interpretation.hypotheses.is_empty() {
        progress("Looking up suggested names in local place data", 0.9);
        let lookup = (|| -> Result<_> {
            let path = crate::visual_data::resolve(
                &options.gazetteer,
                &options.country,
                &options.place_cache,
                control,
                progress,
            )?;
            let hash = visual::hash_file(&path, control)?;
            let source = crate::visual_data::verify_source(&path, &hash)?;
            let found = evidence::match_places(
                std::io::BufReader::new(std::fs::File::open(path)?),
                &interpretation,
                control,
            )?;
            Ok((found, hash, source))
        })();
        match lookup {
            Ok((found, hash, source)) => {
                places = found;
                gazetteer_sha256 = Some(hash);
                gazetteer_source = source;
            }
            Err(error) => {
                control.check()?;
                warnings.push(format!(
                    "Place lookup needs attention; visual evidence was retained: {error:#}"
                ));
            }
        }
    }
    ensure!(
        visual::hash_file(media, control)? == media_sha256,
        "Recording changed during visual analysis. Repeat with an unchanged file."
    );
    let report = Report {
        method: "local_visual_reasoning".into(),
        status: if interpretation.hypotheses.is_empty() {
            "insufficient_visual_evidence"
        } else {
            "suggestions_for_review"
        }
        .into(),
        media_sha256,
        created_utc: chrono::Utc::now().to_rfc3339(),
        models: model_files,
        runtime_sha256: visual::hash_file(&helper, control)?,
        prompt_sha256: format!("{:x}", Sha256::digest(prompt.as_bytes())),
        chat_template_sha256: format!("{:x}", Sha256::digest(include_bytes!("scene/chat.jinja"))),
        network_disabled: control.offline,
        inference: Some(settings),
        frames,
        interpretation,
        withheld_suggestions,
        places,
        gazetteer_sha256,
        gazetteer_source,
        warnings,
    };
    progress(
        if report.place_lookup_incomplete() {
            "Visual clues retained, but place lookup did not finish. Review the report warnings before retrying."
        } else {
            "Visual evidence ready. Review suggested regions before using a search area."
        },
        1.,
    );
    Ok(Some(report))
}

fn retain_rejected_output(output: &str, cache: &Path, error: anyhow::Error) -> anyhow::Error {
    let save = || -> Result<PathBuf> {
        let directory = cache.join("diagnostics");
        std::fs::create_dir_all(&directory)?;
        let mut file = tempfile::Builder::new()
            .prefix("rejected-visual-")
            .suffix(".txt")
            .tempfile_in(directory)?;
        // Bound diagnostic storage even if the helper exceeds the report limit.
        let bytes = output.as_bytes();
        file.write_all(&bytes[..bytes.len().min(64 * 1024)])?;
        let (_, path) = file.keep()?;
        Ok(path)
    };
    match save() {
        Ok(path) => error.context(format!(
            "Visual evidence was not accepted. No visual area was applied. Model output saved locally to {}",
            path.display()
        )),
        Err(save_error) => error.context(format!(
            "Visual evidence was not accepted. No visual area was applied. Could not save diagnostic output: {save_error}"
        )),
    }
}

fn extract_frame(
    media: &Path,
    ffmpeg: &Path,
    timestamp: f64,
    destination: &Path,
    control: &Control,
) -> Result<()> {
    visual::run(
        audio::quiet_command(ffmpeg)
            .args([
                "-nostdin",
                "-v",
                "error",
                "-protocol_whitelist",
                "file,pipe",
                "-seek_timestamp",
                "1",
                "-ss",
            ])
            .arg(timestamp.to_string())
            .arg("-i")
            .arg(media)
            .args([
                "-map",
                "0:v:0",
                "-an",
                "-sn",
                "-dn",
                "-frames:v",
                "1",
                "-vf",
                "scale=w=1280:h=960:force_original_aspect_ratio=decrease",
                "-threads",
                "2",
            ])
            .arg(destination),
        destination.parent().context("Missing frame folder")?,
        control,
    )?;
    Ok(())
}

pub fn write_report(report: &Report, output: &Path, media: &Path) -> Result<()> {
    if output == Path::new("-") {
        serde_json::to_writer_pretty(std::io::stdout().lock(), report)?;
        println!();
        return Ok(());
    }
    ensure!(
        !output
            .canonicalize()
            .ok()
            .is_some_and(|p| media.canonicalize().is_ok_and(|m| m == p)),
        "Report cannot overwrite the recording"
    );
    let (mut temp, destination) = crate::atomic_file::prepare(output)?;
    serde_json::to_writer_pretty(&mut temp, report)?;
    temp.write_all(b"\n")?;
    temp.persist_noclobber(destination)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    #[test]
    fn rejected_visual_output_is_retained_locally_with_its_original_error() {
        let cache = tempfile::tempdir().unwrap();
        let raw = r#"{"unexpected_key":"unexpected_value"}"#;
        let error = super::evidence::parse_generated(raw, 1).unwrap_err();
        let error = super::retain_rejected_output(raw, cache.path(), error);
        assert!(format!("{error:#}").contains("unknown field"));
        let files = std::fs::read_dir(cache.path().join("diagnostics"))
            .unwrap()
            .collect::<Result<Vec<_>, _>>()
            .unwrap();
        assert_eq!(files.len(), 1);
        assert_eq!(std::fs::read_to_string(files[0].path()).unwrap(), raw);
        assert!(format!("{error:#}").contains("No visual area was applied"));
    }

    use super::*;
    #[test]
    fn inference_reserves_output_space_for_all_supported_frame_counts() {
        for frames in 1..=6 {
            let settings = InferenceSettings::for_frames(frames, 2);
            assert!(
                settings.context_tokens
                    >= settings.image_max_tokens * frames + settings.max_output_tokens + 1024
            );
            assert!(settings.context_tokens <= 10240);
            assert_eq!(settings.context_tokens % 1024, 0);
            let args = settings.arguments();
            assert!(
                args.windows(2)
                    .any(|pair| pair == ["--presence-penalty", "1.5"])
            );
            assert!(args.windows(2).any(|pair| pair == ["--temp", "0.7"]));
        }
    }
    #[test]
    fn frame_extraction_uses_the_probed_stream_even_when_another_is_larger() {
        let dir = tempfile::tempdir().unwrap();
        let media = dir.path().join("two-streams.mkv");
        let image = dir.path().join("sample.png");
        let ffmpeg = audio::ffmpeg_path(&Job::default());
        let control = Control::default();
        // The packaged FFmpeg omits lavfi. Use real image inputs so this also
        // exercises the same decoder and demuxer shipped to Windows users.
        let red = dir.path().join("red.png");
        let blue = dir.path().join("blue.png");
        image::RgbImage::from_pixel(16, 16, image::Rgb([255, 0, 0]))
            .save(&red)
            .unwrap();
        image::RgbImage::from_pixel(32, 32, image::Rgb([0, 0, 255]))
            .save(&blue)
            .unwrap();
        visual::run(
            audio::quiet_command(&ffmpeg)
                .args(["-nostdin", "-v", "error", "-loop", "1", "-i"])
                .arg(&red)
                .args(["-loop", "1", "-i"])
                .arg(&blue)
                .args([
                    "-t", "2", "-r", "1", "-map", "0:v", "-map", "1:v", "-c:v", "ffv1", "-threads",
                    "2",
                ])
                .arg(&media),
            dir.path(),
            &control,
        )
        .unwrap();
        extract_frame(&media, &ffmpeg, 0.5, &image, &control).unwrap();
        let decoded = image::ImageReader::open(image)
            .unwrap()
            .decode()
            .unwrap()
            .to_rgb8();
        let pixel = decoded.get_pixel(0, 0);
        assert!(
            pixel[0] > 200 && pixel[2] < 10,
            "Expected the first red stream, got {pixel:?}"
        );
    }
    #[test]
    fn frame_evidence_rejects_changed_bytes_and_excessive_dimensions() {
        let make = |width| {
            let pixels = image::RgbaImage::new(width, 1);
            let mut bytes = std::io::Cursor::new(Vec::new());
            pixels
                .write_to(&mut bytes, image::ImageFormat::Png)
                .unwrap();
            Frame {
                number: 1,
                offset_s: 0.,
                sha256: format!("{:x}", Sha256::digest(bytes.get_ref())),
                png_base64: STANDARD.encode(bytes.get_ref()),
            }
        };
        assert_eq!(make(100).image().unwrap().width(), 100);
        assert!(make(1281).image().is_err());
        let mut changed = make(100);
        changed.sha256 = "0".repeat(64);
        assert!(changed.image().is_err());
    }
    #[test]
    fn audio_only_and_cancelled_jobs_do_not_download_vision_models() {
        let directory = tempfile::tempdir().unwrap();
        let media = directory.path().join("audio.wav");
        let mut writer = hound::WavWriter::create(
            &media,
            hound::WavSpec {
                channels: 1,
                sample_rate: 16000,
                bits_per_sample: 16,
                sample_format: hound::SampleFormat::Int,
            },
        )
        .unwrap();
        for _ in 0..16000 {
            writer.write_sample(0i16).unwrap();
        }
        writer.finalize().unwrap();
        let options = Options {
            enabled: true,
            cache: directory.path().join("models"),
            place_cache: directory.path().join("places"),
            ..Default::default()
        };
        let error = analyze(&media, None, &options, &Control::default(), &|_, _| {}).unwrap_err();
        assert!(
            format!("{error:#}").contains("readable video stream"),
            "{error:#}"
        );
        assert!(!options.cache.exists() && !options.place_cache.exists());
        let control = Control::default();
        control.stop();
        assert_eq!(
            analyze(&media, None, &options, &control, &|_, _| {})
                .unwrap_err()
                .to_string(),
            "Cancelled"
        );
        assert!(!options.cache.exists());
    }
}
