use super::{App, MUTED, Message, ResponseHelp, readiness_ui};
use eframe::egui::{self, RichText};
use soundgeo::{Control, Job, scene};
use std::{collections::HashMap, sync::mpsc::Sender};

#[derive(Default)]
struct TextPreview {
    renderer: Option<soundgeo::speech::text::TextRenderer>,
    error: Option<String>,
    textures: HashMap<String, (egui::TextureHandle, bool)>,
    width: usize,
    scale: f32,
}
impl TextPreview {
    fn show(&mut self, ui: &mut egui::Ui, ctx: &egui::Context, text: &str) {
        // Use ordinary labels for Latin text; shape scripts the default UI font
        // cannot display, including right-to-left and Indic joining.
        if text.chars().all(|c| u32::from(c) < 0x500) {
            ui.label(text);
            return;
        }
        let scale = ctx.pixels_per_point();
        let width = (ui.available_width() * scale) as usize;
        if self.width != width || self.scale != scale || self.textures.len() >= 64 {
            self.textures.clear();
            self.width = width;
            self.scale = scale;
        }
        if self.renderer.is_none() && self.error.is_none() {
            match soundgeo::speech::text::TextRenderer::bundled() {
                Ok(renderer) => self.renderer = Some(renderer),
                Err(error) => self.error = Some(error.to_string()),
            }
        }
        if !self.textures.contains_key(text)
            && let Some(renderer) = &mut self.renderer
        {
            match renderer.render(text, width, scale) {
                Ok(rendered) => {
                    self.textures.insert(
                        text.into(),
                        (
                            ctx.load_texture(
                                "geographic-script-text",
                                rendered.image,
                                egui::TextureOptions::LINEAR,
                            ),
                            rendered.clipped || rendered.missing_glyphs > 0,
                        ),
                    );
                }
                Err(error) => self.error = Some(error.to_string()),
            }
        }
        if let Some((texture, incomplete)) = self.textures.get(text) {
            let size = texture.size_vec2() / scale;
            let response = ui.add(
                egui::Image::new(texture)
                    .fit_to_exact_size(size)
                    .sense(egui::Sense::click()),
            );
            response.widget_info(|| {
                egui::WidgetInfo::labeled(egui::WidgetType::Label, ui.is_enabled(), text)
            });
            response.help("Original geographic clue text. Right-click to copy the complete text, including anything missing from this preview.")
                .context_menu(|ui| {
                    if ui.button("Copy clue text").help("Copy the complete original text to the clipboard.").clicked() {
                        ctx.copy_text(text.into()); ui.close();
                    }
                });
            if *incomplete {
                ui.label("Some characters or lines could not be displayed. Right-click to copy the full text, or save the report.");
            }
        } else {
            ui.label(text);
            ui.label(format!(
                "Script preview unavailable: {}. Save the report to read the full original text.",
                self.error.as_deref().unwrap_or("unknown font error")
            ));
        }
    }
}

pub(super) struct State {
    pub options: scene::Options,
    pub report: Option<scene::Report>,
    pub error: Option<String>,
    pub key: Option<String>,
    pub media: std::path::PathBuf,
    radius_km: f64,
    textures: HashMap<usize, egui::TextureHandle>,
    text_preview: TextPreview,
}
impl Default for State {
    fn default() -> Self {
        Self {
            options: Default::default(),
            report: None,
            error: None,
            key: None,
            media: Default::default(),
            radius_km: 50.,
            textures: Default::default(),
            text_preview: Default::default(),
        }
    }
}
impl State {
    pub fn key(&self, job: &Job) -> String {
        format!(
            "{}|{}|{}|{:?}|{:?}",
            readiness_ui::key(job),
            self.options.frames,
            self.options.country,
            self.options.gazetteer,
            self.options
                .gazetteer
                .metadata()
                .ok()
                .and_then(|m| m.modified().ok())
        )
    }
    pub fn current(&self, job: &Job) -> bool {
        self.report.is_some() && self.key.as_ref() == Some(&self.key(job))
    }
    pub fn accept(&mut self, report: scene::Report, key: String, media: std::path::PathBuf) {
        self.report = Some(report);
        self.key = Some(key);
        self.media = media;
        self.error = None;
        self.textures.clear();
        self.text_preview.textures.clear();
    }
}

pub(super) fn analyze(
    tx: &Sender<Message>,
    job: &Job,
    options: &scene::Options,
    key: String,
    control: &Control,
    terminal: bool,
) {
    let _ = tx.send(Message::Stage("Geographic clues"));
    let result = scene::analyze(
        &job.media,
        job.ffmpeg.as_deref(),
        options,
        control,
        &|m, p| {
            let _ = tx.send(Message::Progress(m.into(), p));
        },
    );
    let message = match result {
        Ok(Some(report)) => {
            Message::SceneReport(Box::new(report), key, job.media.clone(), terminal)
        }
        Ok(None) => Message::SceneError("Visual reasoning is disabled".into(), terminal),
        Err(error) => Message::SceneError(format!("{error:#}"), terminal),
    };
    let _ = tx.send(message);
}

impl App {
    pub(super) fn scene_controls(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        self.scene.options.country.clone_from(&self.visual_country);
        self.scene
            .options
            .gazetteer
            .clone_from(&self.visual_options.gazetteer);
        self.scene
            .options
            .place_cache
            .clone_from(&self.visual_cache);
        ui.separator();
        ui.checkbox(&mut self.scene.options.enabled, "Inspect geographic clues in frames")
            .help("Analyze recording also examines sampled frames locally for signs, road design, landmarks and landscape. Suggestions require your review before they can change the aircraft search area. This uses an open-source vision model; no API key or frame upload.");
        ui.label("First use downloads about 6.6 GB of model files. Allow about 12 GB of free RAM and several minutes of processing. Review suggestions before using an area.");
        ui.add(egui::Slider::new(&mut self.scene.options.frames, 1..=6).text("Frames to inspect"))
            .help("Sample this many evenly spaced frames in chronological order. More frames take longer and use more memory. Brief signs and scene changes can be missed; inspect the shown evidence.");
        if ui.button("Inspect frames only").help("Run or repeat visual reasoning without flight data, speech or aircraft analysis. Downloads verified models on first use. The results appear as suggestions to review; nothing changes your search area automatically.").clicked() {
            let mut options = self.scene.options.clone(); options.enabled = true;
            let job = self.job.clone(); let key = self.scene.key(&job);
            self.scene.error = None;
            self.worker(ctx, "Inspecting geographic clues", move |tx, control| analyze(&tx, &job, &options, key, &control, true));
            self.activity.as_mut().unwrap().plan(vec!["Geographic clues"]);
        }
        if let Some(prior) = &self.job.visual_prior {
            self.scene.text_preview.show(
                ui,
                ctx,
                &format!(
                    "Reviewed search area: {} · {}",
                    prior.place_name,
                    prior.scope()
                ),
            );
            if ui.button("Clear visual area").help("Remove the reviewed visual prior and turn off its search bounds. The visual report remains available. Choose a new search area before running a method that requires bounds.").clicked() {
                self.job.visual_prior = None; self.job.bounds = None; self.use_bounds = false;
                self.status = "Visual area cleared. Choose a search area before starting a location method that requires bounds.".into();
            }
        }
        ui.label(RichText::new("Existing visual evidence is reused by Analyze recording until the recording or visual inputs change. Use Inspect frames only to repeat it.").small().color(MUTED));
        if ui.small_button("Choose visual model cache…").help("Choose a folder with room for about 6.6 GB of downloaded vision models. Existing downloads are kept in their original folder. Use the same folder to reuse them offline.").clicked()
            && let Some(folder) = rfd::FileDialog::new().pick_folder() { self.scene.options.cache = folder; }
        ui.label(
            RichText::new(self.scene.options.cache.display().to_string())
                .small()
                .color(MUTED),
        );
    }

    pub(super) fn scene_results(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        if let Some(error) = &self.scene.error {
            ui.heading("Geographic clues need attention");
            ui.label(error);
            ui.label("Review Video clues settings and retry Inspect frames only. Completed evidence is kept.");
        }
        let current = self.scene.current(&self.job);
        let busy = self.busy();
        let Some(report) = &self.scene.report else {
            return;
        };
        let text_preview = &mut self.scene.text_preview;
        ui.heading("Geographic clues — review first");
        if report.place_lookup_incomplete() {
            ui.colored_label(egui::Color32::LIGHT_YELLOW, "Place lookup did not finish. The visual clues are retained, but mapped areas are not ready.");
            ui.label("Review the download details, then retry Inspect frames only. You can also select a prepared GeoNames file in Video clues.");
            ui.collapsing("Place download details", |ui| {
                for warning in &report.warnings {
                    if warning.starts_with("Place lookup needs attention;") {ui.label(warning);}
                }
            }).header_response.help("Show the place-data error retained with these clues. A failed lookup does not mean the named places are absent from the catalog.");
        }
        ui.label("Model observations and place suggestions need independent checking. A matching place name does not establish the camera location.");
        ui.label("SoundGeo has not checked external maps, street view or photographs. Treat claims of confirmation below as unverified model output.");
        if self.scene.key.is_none() {
            ui.label("Saved evidence report. To use a suggested area, select the recording and run Inspect frames only again.");
        } else if !current {
            ui.colored_label(egui::Color32::LIGHT_YELLOW, "These results use different recording or visual settings. Inspect frames again before applying an area.");
        }
        ui.collapsing("Sampled frames and timestamps", |ui| {
            for frame in &report.frames {
                ui.label(format!("Frame {} · {:.1} seconds into video", frame.number, frame.offset_s));
                if let std::collections::hash_map::Entry::Vacant(entry) = self.scene.textures.entry(frame.number) {
                    match frame.image() {
                        Ok(image) => { let size = [image.width() as usize, image.height() as usize];
                            entry.insert(ctx.load_texture(format!("scene-{}-{}",frame.number,frame.sha256), egui::ColorImage::from_rgba_unmultiplied(size, image.as_raw()), egui::TextureOptions::LINEAR)); }
                        Err(error) => { ui.label(format!("Cannot display evidence frame: {error}")); }
                    }
                }
                if let Some(texture) = self.scene.textures.get(&frame.number) { ui.add(egui::Image::new(texture).max_width(ui.available_width().min(720.))); }
            }
        }).header_response.help("Inspect exactly the frames given to the local model. Times are offsets into this recording, not a recording date or wall clock.");
        for clue in &report.interpretation.clues {
            let specificity = match clue.distinctive {
                Some(true) => " · model considers this distinctive",
                Some(false) => " · generic clue",
                None => "",
            };
            text_preview.show(
                ui,
                ctx,
                &format!(
                    "Clue {} · {} · frames {:?}{}: {}",
                    clue.id, clue.category, clue.frames, specificity, clue.description
                ),
            );
        }
        if report.interpretation.hypotheses.is_empty() {
            ui.label(
                "No sufficiently specific geographic suggestion. More distinctive frames may help.",
            );
        }
        text_preview.show(ui, ctx, &report.interpretation.limitations);
        if !report.withheld_suggestions.is_empty() {
            ui.label("Some model guesses were withheld because they lack a distinctive supporting clue. They cannot set a search area.");
            ui.collapsing("Withheld guesses — for inspection only", |ui| {
                for hypothesis in &report.withheld_suggestions {
                    text_preview.show(ui, ctx, &format!("Withheld: {}. Model explanation: {}. Model's stated uncertainty: {}", hypothesis.place, hypothesis.reason, hypothesis.against));
                }
            }).header_response.help("Show the original unsupported model guesses for audit. They are excluded from place lookup and cannot be applied to the aircraft search.");
        }
        let mut selected = None;
        let mut manual = None;
        for (i, hypothesis) in report.interpretation.hypotheses.iter().enumerate() {
            ui.separator();
            text_preview.show(
                ui,
                ctx,
                &format!("Suggested: {} ({:?})", hypothesis.place, hypothesis.scale),
            );
            text_preview.show(
                ui,
                ctx,
                &format!(
                    "Model explanation · clues {:?}: {}",
                    hypothesis.clue_ids, hypothesis.reason
                ),
            );
            if hypothesis.repeats_support_as_uncertainty() {
                ui.colored_label(egui::Color32::LIGHT_YELLOW, "The model repeated its supporting reasons instead of assessing uncertainty. Check contradictory evidence independently.");
            } else {
                text_preview.show(
                    ui,
                    ctx,
                    &format!("Model's stated uncertainty: {}", hypothesis.against),
                );
            }
            ui.label("Before applying an area, check the camera viewpoint, whether labels describe this view, and whether independent map geometry agrees.");
            for check in &hypothesis.checks {
                text_preview.show(
                    ui,
                    ctx,
                    &format!("Independently check this model suggestion: {check}"),
                );
            }
            let mut url = reqwest::Url::parse("https://www.openstreetmap.org/search").unwrap();
            url.query_pairs_mut()
                .append_pair("query", &hypothesis.place);
            ui.hyperlink_to("Find the named place on OpenStreetMap", url.as_str()).help("Open a public map search. Compare roads, coastline, buildings and sign positions with the actual frames. A search result is a lead to check.");
            if matches!(
                hypothesis.scale,
                scene::Scale::Country | scene::Scale::Region
            ) {
                ui.label("This suggestion is broad. Review it on a map and choose bounds manually; a country or region center cannot define the camera's search area.");
            }
            if ui.add_enabled(current && !busy && self.use_bounds, egui::Button::new("Use current bounds for reviewed suggestion"))
                .help("First set the search bounds in the sidebar after independently reviewing the suggestion. This records that your chosen area uses visual evidence and applies it to the next aircraft search. It does not start analysis or confirm a location.").clicked() { manual = Some(i); }
            for (index, place) in report
                .places
                .iter()
                .enumerate()
                .filter(|(_, p)| p.hypothesis == i)
            {
                text_preview.show(
                    ui,
                    ctx,
                    &format!(
                        "{} · {} · {} · {:.4}, {:.4}",
                        place.name,
                        place.country,
                        place.feature_code,
                        place.latitude,
                        place.longitude
                    ),
                );
                ui.hyperlink_to("Inspect this GeoNames feature", &place.source_url)
                    .help("Open this GeoNames feature. Coordinates come from the place database. Names may refer to several places; review each match and nearby map geometry.");
                if place.supports_radius()
                    && matches!(
                        hypothesis.scale,
                        scene::Scale::Locality | scene::Scale::Landmark
                    )
                {
                    ui.push_id(index, |ui| {
                        ui.add(egui::Slider::new(&mut self.scene.radius_km, 1. ..=250.).text("Search radius (km)"))
                            .help("Choose the area to search around the mapped feature after review. This is a search scope, not an accuracy estimate or a claim that the camera is within this radius.");
                        if ui.add_enabled(current && !busy, egui::Button::new("Use reviewed area"))
                            .help("After independently checking this hypothesis, use a bounding box around this named feature for the next aircraft analysis. Records the visual prior in the location report. This does not verify the location or start analysis; choose Analyze recording next.").clicked() { selected = Some(index); }
                    });
                }
            }
            if !report.places.iter().any(|p| p.hypothesis == i) {
                ui.label(if report.place_lookup_incomplete() {
                    "Place lookup did not finish, so no catalog match result is available."
                } else {
                    "No exact match in the selected place catalog. Review the name and map manually; coordinates are not invented."
                });
            }
        }
        ui.collapsing("Method and limitations", |ui| { for warning in &report.warnings { ui.label(warning); } })
            .header_response.help("Show sampling, model and place-database limitations. The saved report includes model, runtime, frame and recording hashes.");
        if ui.add_enabled(!busy, egui::Button::new("Save geographic clue report…")).help("Save a new JSON evidence report with the sampled images, timestamps, clues, alternatives, verification steps and source hashes. Existing files are preserved.").clicked()
            && let Some(path) = rfd::FileDialog::new().set_file_name("geographic-clues.json").save_file()
            && let Err(error) = scene::write_report(report, &path, &self.scene.media) { self.error = Some(format!("{error:#}")); }
        let prior = selected
            .map(|index| scene::ReviewedArea::from_match(report, index, self.scene.radius_km))
            .or_else(|| {
                manual.map(|index| scene::ReviewedArea::from_bounds(report, index, self.bounds))
            });
        if let Some(prior) = prior {
            match prior {
                Ok(prior) => {
                    self.bounds = prior.bounds;
                    self.job.bounds = Some(prior.bounds);
                    self.use_bounds = true;
                    self.job.visual_prior = Some(prior);
                    self.status = "Reviewed visual area selected. Choose Analyze recording to run a visual-assisted aircraft search.".into();
                }
                Err(error) => self.error = Some(format!("{error:#}")),
            }
        }
        ui.separator();
    }
}
