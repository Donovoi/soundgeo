use crate::{Control, geo::Bounds};
use anyhow::{Context, Result, ensure};
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::{collections::BTreeSet, io::BufRead};

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Clue {
    pub id: usize,
    pub category: String,
    pub description: String,
    pub frames: Vec<usize>,
    /// A model judgment, not verified geographic specificity. Older reports lack it.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub distinctive: Option<bool>,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Scale {
    Country,
    Region,
    Locality,
    Landmark,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Hypothesis {
    pub place: String,
    pub country_code: String,
    pub scale: Scale,
    pub clue_ids: Vec<usize>,
    pub reason: String,
    #[serde(rename = "uncertainty", alias = "against")]
    pub against: String,
    #[serde(
        rename = "verification",
        alias = "checks",
        deserialize_with = "deserialize_checks"
    )]
    pub checks: Vec<String>,
}
// Generated actions use an enum plus an ordinary JSON string. Saved reports
// keep their existing string format, and older reports remain readable.
#[derive(Deserialize)]
enum CheckAction {
    Compare,
    Check,
    Inspect,
    Verify,
}
impl CheckAction {
    fn as_str(&self) -> &'static str {
        match self {
            Self::Compare => "Compare",
            Self::Check => "Check",
            Self::Inspect => "Inspect",
            Self::Verify => "Verify",
        }
    }
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct StructuredCheck {
    action: CheckAction,
    detail: String,
}
#[derive(Deserialize)]
#[serde(untagged)]
enum CheckInput {
    Saved(String),
    Generated(StructuredCheck),
}
fn deserialize_checks<'de, D: serde::Deserializer<'de>>(
    deserializer: D,
) -> std::result::Result<Vec<String>, D::Error> {
    Vec::<CheckInput>::deserialize(deserializer).map(|checks| {
        checks
            .into_iter()
            .map(|check| match check {
                CheckInput::Saved(text) => text,
                CheckInput::Generated(check) => {
                    format!("{} {}", check.action.as_str(), check.detail)
                }
            })
            .collect()
    })
}
impl Hypothesis {
    pub fn repeats_support_as_uncertainty(&self) -> bool {
        normalize(&self.reason) == normalize(&self.against)
    }
}
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Interpretation {
    pub clues: Vec<Clue>,
    pub hypotheses: Vec<Hypothesis>,
    pub limitations: String,
}
const CATEGORIES: &[&str] = &[
    "text",
    "roads",
    "infrastructure",
    "architecture",
    "landscape",
    "vegetation",
    "landmarks",
    "environment",
    "other",
];

pub(super) fn schema(frames: usize) -> serde_json::Value {
    let text = json!({"type":"string","minLength":1,"maxLength":400});
    // Regex dots in the pinned converter can escape JSON string boundaries.
    // An action enum enforces the future-action prefix without regex, while
    // its ordinary string grammar escapes the free-form detail safely.
    let check = json!({"type":"object","additionalProperties":false,
    "required":["action","detail"],"properties":{
        "action":{"type":"string","enum":["Compare","Check","Inspect","Verify"]},
        "detail":{"type":"string","minLength":1,"maxLength":392}
    }});
    json!({"type":"object","additionalProperties":false,"required":["clues","hypotheses","limitations"],"properties":{
        "clues":{"type":"array","maxItems":8,"items":{"type":"object","additionalProperties":false,
            "required":["id","category","description","frames","distinctive"],"properties":{
                "id":{"type":"integer","minimum":1,"maximum":12},
                "distinctive":{"type":"boolean"},
                "category":{"type":"string","enum":CATEGORIES},"description":text,
                "frames":{"type":"array","minItems":1,"maxItems":frames,"items":{"type":"integer","enum":(1..=frames).collect::<Vec<_>>()}}
            }}},
        "hypotheses":{"type":"array","maxItems":3,"items":{"type":"object","additionalProperties":false,
            "required":["place","country_code","scale","clue_ids","reason","uncertainty","verification"],"properties":{
                "place":{"type":"string","minLength":1,"maxLength":120},"country_code":{"type":"string","maxLength":2},
                "scale":{"type":"string","enum":["country","region","locality","landmark"]},
                "clue_ids":{"type":"array","minItems":1,"maxItems":12,"items":{"type":"integer","minimum":1,"maximum":12}},
                "reason":text,"uncertainty":text,
                "verification":{"type":"array","minItems":1,"maxItems":4,"items":check}
            }}},
        "limitations":text
    }})
}

pub(super) fn parse_generated(text: &str, frames: usize) -> Result<Interpretation> {
    let report = parse(text, frames)?;
    ensure!(
        report.clues.iter().all(|c| c.distinctive.is_some()),
        "Visual model omitted geographic specificity judgments"
    );
    ensure!(
        report
            .hypotheses
            .iter()
            .flat_map(|h| &h.checks)
            .all(|check| ["Compare ", "Check ", "Inspect ", "Verify "]
                .iter()
                .any(|prefix| check
                    .strip_prefix(prefix)
                    .is_some_and(|action| !action.trim().is_empty()))),
        "Visual model did not return verification actions. No external checks were performed; inspect fewer frames and retry."
    );
    Ok(report)
}

pub(super) fn parse(text: &str, frames: usize) -> Result<Interpretation> {
    ensure!(
        text.len() <= 64 * 1024,
        "Visual model response exceeded its limit"
    );
    let report: Interpretation = serde_json::from_str(text.trim())
        .context("Visual model did not finish a valid evidence report; retry with fewer frames")?;
    let valid_text = |s: &str, max: usize| {
        !s.trim().is_empty()
            && s.chars().count() <= max
            && !s.chars().any(|c| c.is_control() && !c.is_whitespace())
    };
    ensure!(
        report.clues.len() <= 12 && report.hypotheses.len() <= 3,
        "Visual model returned too many clues or suggestions; inspect fewer frames and retry"
    );
    ensure!(
        !report.limitations.trim().is_empty(),
        "Visual model omitted its limitations. No visual area was applied. Run Inspect frames only again; if this repeats, reduce Frames to inspect."
    );
    ensure!(
        valid_text(&report.limitations, 400),
        "Visual model returned invalid limitations text (maximum 400 characters). No visual area was applied. Inspect fewer frames and retry."
    );
    let mut ids = BTreeSet::new();
    for c in &report.clues {
        ensure!(
            (1..=12).contains(&c.id) && ids.insert(c.id),
            "Repeated or invalid visual clue ID"
        );
        ensure!(
            CATEGORIES.contains(&c.category.as_str()) && valid_text(&c.description, 400),
            "Invalid visual clue"
        );
        let unique: BTreeSet<_> = c.frames.iter().collect();
        ensure!(
            !c.frames.is_empty()
                && unique.len() == c.frames.len()
                && c.frames.iter().all(|n| (1..=frames).contains(n)),
            "Visual clue refers to a missing or repeated frame"
        );
    }
    for h in &report.hypotheses {
        ensure!(
            valid_text(&h.place, 120) && valid_text(&h.reason, 400) && valid_text(&h.against, 400),
            "Incomplete geographic hypothesis"
        );
        ensure!(
            h.country_code.is_empty()
                || (h.country_code.len() == 2
                    && h.country_code.bytes().all(|b| b.is_ascii_uppercase())),
            "Country must be an uppercase two-letter code or unknown"
        );
        let unique: BTreeSet<_> = h.clue_ids.iter().collect();
        ensure!(
            !h.clue_ids.is_empty()
                && unique.len() == h.clue_ids.len()
                && h.clue_ids.iter().all(|i| ids.contains(i)),
            "Geographic hypothesis has no valid supporting clues"
        );
        ensure!(
            (1..=4).contains(&h.checks.len()) && h.checks.iter().all(|s| valid_text(s, 400)),
            "Missing independent verification steps"
        );
    }
    Ok(report)
}

/// Merge exact repeated observations and hypotheses without inventing evidence.
/// Validate references before calling this so invalid IDs cannot be repaired silently.
pub(super) fn deduplicate(report: &mut Interpretation) -> (usize, usize) {
    use std::collections::BTreeMap;
    let (original_clues, original_hypotheses) = (report.clues.len(), report.hypotheses.len());
    let mut aliases = BTreeMap::new();
    let mut keys = BTreeMap::new();
    let mut clues: Vec<Clue> = Vec::new();
    for clue in std::mem::take(&mut report.clues) {
        let key = (clue.category.clone(), normalize(&clue.description));
        if let Some(&index) = keys.get(&key) {
            let existing: &mut Clue = &mut clues[index];
            aliases.insert(clue.id, existing.id);
            existing.frames.extend(clue.frames);
            existing.frames.sort_unstable();
            existing.frames.dedup();
            existing.distinctive = existing
                .distinctive
                .zip(clue.distinctive)
                .map(|(a, b)| a && b);
        } else {
            aliases.insert(clue.id, clue.id);
            keys.insert(key, clues.len());
            clues.push(clue);
        }
    }
    report.clues = clues;
    let mut keys = BTreeMap::new();
    let mut hypotheses: Vec<Hypothesis> = Vec::new();
    for mut hypothesis in std::mem::take(&mut report.hypotheses) {
        hypothesis.clue_ids = hypothesis.clue_ids.iter().map(|id| aliases[id]).collect();
        hypothesis.clue_ids.sort_unstable();
        hypothesis.clue_ids.dedup();
        let key = format!(
            "{:?}|{}|{}|{}|{}|{:?}",
            hypothesis.scale,
            normalize(&hypothesis.place),
            hypothesis.country_code,
            normalize(&hypothesis.reason),
            normalize(&hypothesis.against),
            hypothesis
                .checks
                .iter()
                .map(|s| normalize(s))
                .collect::<BTreeSet<_>>()
        );
        if let Some(&index) = keys.get(&key) {
            let existing: &mut Hypothesis = &mut hypotheses[index];
            existing.clue_ids.extend(hypothesis.clue_ids);
            existing.clue_ids.sort_unstable();
            existing.clue_ids.dedup();
        } else {
            keys.insert(key, hypotheses.len());
            hypotheses.push(hypothesis);
        }
    }
    report.hypotheses = hypotheses;
    (
        original_clues - report.clues.len(),
        original_hypotheses - report.hypotheses.len(),
    )
}

/// Preserve unsupported guesses for inspection, but never map them or offer an
/// area-application action. The model's specificity rating can itself be wrong.
pub(super) fn withhold_unsupported(report: &mut Interpretation) -> Vec<Hypothesis> {
    let anchors: BTreeSet<_> = report
        .clues
        .iter()
        .filter(|clue| clue.distinctive == Some(true))
        .map(|clue| clue.id)
        .collect();
    let (supported, withheld) = std::mem::take(&mut report.hypotheses)
        .into_iter()
        .partition(|hypothesis| hypothesis.clue_ids.iter().any(|id| anchors.contains(id)));
    report.hypotheses = supported;
    withheld
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct PlaceMatch {
    pub hypothesis: usize,
    pub geoname_id: u64,
    pub name: String,
    pub country: String,
    #[serde(default)]
    pub feature_class: String,
    pub feature_code: String,
    pub latitude: f64,
    pub longitude: f64,
    pub source_url: String,
}
impl PlaceMatch {
    pub fn supports_radius(&self) -> bool {
        matches!(self.feature_class.as_str(), "P" | "S" | "T")
    }
}
fn normalize(s: &str) -> String {
    s.chars()
        .flat_map(char::to_lowercase)
        .map(|c| if c.is_alphanumeric() { c } else { ' ' })
        .collect::<String>()
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
}

pub(super) fn match_places(
    reader: impl BufRead,
    report: &Interpretation,
    control: &Control,
) -> Result<Vec<PlaceMatch>> {
    let names: Vec<_> = report
        .hypotheses
        .iter()
        .map(|h| {
            let paired = h
                .place
                .trim()
                .strip_suffix(')')
                .and_then(|name| name.rsplit_once('('))
                .map(|(name, alias)| (normalize(name), normalize(alias)))
                .filter(|(name, alias)| !name.is_empty() && !alias.is_empty());
            (normalize(&h.place), paired)
        })
        .collect();
    let mut found = Vec::new();
    for line in reader.lines() {
        control.check()?;
        let line = line?;
        let fields: Vec<_> = line.split('\t').collect();
        ensure!(fields.len() >= 19, "Invalid GeoNames row");
        for (i, h) in report.hypotheses.iter().enumerate() {
            if names[i].0.len() < 3 || (!h.country_code.is_empty() && fields[8] != h.country_code) {
                continue;
            }
            // A parenthesized alias is accepted only when BOTH parts name this
            // same feature. Never discard a qualifier such as "(Texas)".
            let (mut base_found, mut alias_found) = (false, false);
            if ![fields[1], fields[2]]
                .into_iter()
                .chain(fields[3].split(','))
                .any(|n| {
                    let name = normalize(n);
                    if let Some((base, alias)) = &names[i].1 {
                        base_found |= name == *base;
                        alias_found |= name == *alias;
                    }
                    name == names[i].0 || (base_found && alias_found)
                })
            {
                continue;
            }
            let latitude: f64 = fields[4].parse()?;
            let longitude: f64 = fields[5].parse()?;
            ensure!(
                latitude.is_finite()
                    && longitude.is_finite()
                    && latitude.abs() <= 90.
                    && longitude.abs() <= 180.,
                "Invalid GeoNames coordinates"
            );
            let id: u64 = fields[0].parse()?;
            found.push(PlaceMatch {
                hypothesis: i,
                geoname_id: id,
                name: fields[1].into(),
                country: fields[8].into(),
                feature_class: fields[6].into(),
                feature_code: fields[7].into(),
                latitude,
                longitude,
                source_url: format!("https://www.geonames.org/{id}"),
            });
            ensure!(
                found.len() <= 300,
                "Too many homonyms; choose a country catalog or review a more specific name"
            );
        }
    }
    found.sort_by_key(|p| (p.hypothesis, p.geoname_id));
    found.dedup_by_key(|p| (p.hypothesis, p.geoname_id));
    Ok(found)
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ReviewedArea {
    pub media_sha256: String,
    pub model_id: String,
    pub prompt_sha256: String,
    pub place_name: String,
    pub geoname_id: Option<u64>,
    pub radius_km: Option<f64>,
    pub evidence_sha256: String,
    pub bounds: Bounds,
    pub reviewed_utc: String,
}
impl ReviewedArea {
    /// Deliberate review action, never called from the background model worker.
    pub fn from_match(report: &super::Report, selected: usize, radius_km: f64) -> Result<Self> {
        let place = report
            .places
            .get(selected)
            .context("Choose a named place to review")?;
        let h = report
            .interpretation
            .hypotheses
            .get(place.hypothesis)
            .context("Missing hypothesis")?;
        ensure!(
            matches!(h.scale, Scale::Locality | Scale::Landmark) && place.supports_radius(),
            "Country and region hypotheses need manually chosen map bounds; their center is not a search area"
        );
        ensure!(
            radius_km.is_finite() && (1. ..=250.).contains(&radius_km),
            "Choose a search radius between 1 and 250 km"
        );
        let angle = radius_km / 6371.;
        let dlat = angle.to_degrees();
        let ratio = angle.sin() / place.latitude.to_radians().cos();
        ensure!(
            ratio.abs() < 1.,
            "Choose map bounds manually near the poles"
        );
        let dlon = ratio.asin().to_degrees();
        let bounds = Bounds {
            south: place.latitude - dlat,
            north: place.latitude + dlat,
            west: place.longitude - dlon,
            east: place.longitude + dlon,
        };
        bounds
            .validate()
            .context("Choose map bounds manually for an area crossing a pole or the date line")?;
        let mut prior = Self::from_bounds(report, place.hypothesis, bounds)?;
        prior.place_name.clone_from(&place.name);
        prior.geoname_id = Some(place.geoname_id);
        prior.radius_km = Some(radius_km);
        Ok(prior)
    }
    /// Record a manually drawn search area after review of a broad hypothesis.
    pub fn from_bounds(report: &super::Report, hypothesis: usize, bounds: Bounds) -> Result<Self> {
        use sha2::{Digest, Sha256};
        bounds.validate()?;
        let h = report
            .interpretation
            .hypotheses
            .get(hypothesis)
            .context("Missing hypothesis")?;
        ensure!(
            report
                .interpretation
                .clues
                .iter()
                .any(|clue| h.clue_ids.contains(&clue.id) && clue.distinctive != Some(false)),
            "This suggestion has no distinctive supporting clue; inspect different frames or choose bounds independently without a visual prior"
        );
        let evidence_sha256 = format!("{:x}", Sha256::digest(serde_json::to_vec(report)?));
        Ok(Self {
            media_sha256: report.media_sha256.clone(),
            model_id: report
                .models
                .first()
                .context("Missing model provenance")?
                .id
                .clone(),
            prompt_sha256: report.prompt_sha256.clone(),
            place_name: h.place.clone(),
            geoname_id: None,
            radius_km: None,
            evidence_sha256,
            bounds,
            reviewed_utc: chrono::Utc::now().to_rfc3339(),
        })
    }
    pub fn scope(&self) -> String {
        self.radius_km.map_or_else(
            || "manually chosen bounds".into(),
            |r| format!("{r:.0} km search radius"),
        )
    }
    pub fn validate(&self, bounds: Option<Bounds>) -> Result<()> {
        let same = bounds.is_some_and(|b| {
            b.south == self.bounds.south
                && b.north == self.bounds.north
                && b.west == self.bounds.west
                && b.east == self.bounds.east
        });
        ensure!(
            same,
            "Search bounds changed after visual review. Clear the visual prior or review the area again."
        );
        ensure!(
            self.media_sha256.len() == 64
                && self.media_sha256.bytes().all(|b| b.is_ascii_hexdigit()),
            "Invalid visual recording fingerprint"
        );
        ensure!(
            self.evidence_sha256.len() == 64
                && self.evidence_sha256.bytes().all(|b| b.is_ascii_hexdigit()),
            "Invalid visual evidence fingerprint"
        );
        ensure!(
            self.radius_km
                .is_none_or(|r| r.is_finite() && (1. ..=250.).contains(&r)),
            "Invalid reviewed search radius"
        );
        self.bounds.validate()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn generated_text_requires_the_nonempty_fields_checked_by_the_parser() {
        let schema = schema(3);
        for pointer in [
            "/properties/limitations",
            "/properties/clues/items/properties/description",
            "/properties/hypotheses/items/properties/place",
            "/properties/hypotheses/items/properties/reason",
            "/properties/hypotheses/items/properties/uncertainty",
        ] {
            assert_eq!(
                schema.pointer(pointer).unwrap()["minLength"],
                1,
                "{pointer}"
            );
        }
        // Unknown country remains a supported empty string.
        assert!(
            schema
                .pointer("/properties/hypotheses/items/properties/country_code/minLength")
                .is_none()
        );
    }

    #[test]
    fn verification_generation_keeps_json_boundaries_and_parser_action_checks() {
        let schema = schema(3);
        let check =
            &schema["properties"]["hypotheses"]["items"]["properties"]["verification"]["items"];
        assert_eq!(check["additionalProperties"], false);
        assert_eq!(
            check["properties"]["action"]["enum"],
            json!(["Compare", "Check", "Inspect", "Verify"])
        );
        assert_eq!(
            check["properties"]["detail"],
            json!({"type":"string","minLength":1,"maxLength":392})
        );
        let mut value = example();
        value["hypotheses"][0]["checks"] = json!(["Check the sign marked \"Example\"."]);
        parse_generated(&value.to_string(), 1).unwrap();
        value["hypotheses"][0]["distinctive_clue_ids"] = json!([1]);
        let error = parse_generated(&value.to_string(), 1).unwrap_err();
        assert!(format!("{error:#}").contains("unknown field"));
        value["hypotheses"][0]
            .as_object_mut()
            .unwrap()
            .remove("distinctive_clue_ids");
        for invalid in ["Already confirmed by maps.", "Check ", ""] {
            value["hypotheses"][0]["checks"] = json!([invalid]);
            assert!(parse_generated(&value.to_string(), 1).is_err());
        }
    }

    #[test]
    fn structured_verification_actions_preserve_saved_reports_and_reject_invalid_actions() {
        let mut value = example();
        value["hypotheses"][0]["checks"] = json!([
            {"action":"Compare","detail":"the road layout with public maps."},
            {"action":"Check","detail":"the sign marked \"Example\"."}
        ]);
        let report = parse_generated(&value.to_string(), 1).unwrap();
        assert_eq!(
            report.hypotheses[0].checks,
            [
                "Compare the road layout with public maps.",
                "Check the sign marked \"Example\"."
            ]
        );
        let saved = serde_json::to_value(&report).unwrap();
        assert!(saved["hypotheses"][0]["verification"][0].is_string());
        parse_generated(&saved.to_string(), 1).unwrap();
        for invalid in [
            json!({"action":"Confirmed","detail":"the location."}),
            json!({"action":"Check","detail":"   "}),
            json!({"action":"Check","detail":"x","unexpected_key":"unexpected_value"}),
            json!({"action":"Check"}),
        ] {
            value["hypotheses"][0]["checks"] = json!([invalid]);
            assert!(parse_generated(&value.to_string(), 1).is_err());
        }
    }

    #[test]
    fn empty_visual_limitations_explain_recovery_without_accepting_the_report() {
        let raw = include_str!("../../tests/fixtures/visual-empty-limitations.json");
        let error = parse_generated(raw, 3).unwrap_err().to_string();
        assert!(error.contains("omitted its limitations"), "{error}");
        // Isolate the field mismatch; no geographic claim is verified by this test.
        let mut repaired: serde_json::Value = serde_json::from_str(raw).unwrap();
        repaired["limitations"] = json!("Sampled frames do not establish the camera position.");
        parse_generated(&repaired.to_string(), 3).unwrap();
        let mut value = example();
        for empty in ["", "   ", "\n\t"] {
            value["limitations"] = json!(empty);
            let message = parse_generated(&value.to_string(), 1)
                .unwrap_err()
                .to_string();
            assert!(message.contains("omitted its limitations"), "{message}");
            assert!(message.contains("Inspect frames only"), "{message}");
        }
        value["limitations"] = json!("x".repeat(401));
        assert!(
            parse_generated(&value.to_string(), 1)
                .unwrap_err()
                .to_string()
                .contains("maximum 400 characters")
        );
    }

    fn report() -> super::super::Report {
        let interpretation = parse(&example().to_string(), 1).unwrap();
        super::super::Report {
            method: "local_visual_reasoning".into(),
            status: "suggestions_for_review".into(),
            media_sha256: "a".repeat(64),
            created_utc: String::new(),
            models: super::super::models().unwrap(),
            runtime_sha256: "b".repeat(64),
            prompt_sha256: "c".repeat(64),
            chat_template_sha256: "d".repeat(64),
            inference: None,
            network_disabled: true,
            frames: vec![],
            interpretation,
            withheld_suggestions: vec![],
            places: vec![PlaceMatch {
                hypothesis: 0,
                geoname_id: 1,
                name: "Oxford".into(),
                country: "GB".into(),
                feature_class: "P".into(),
                feature_code: "PPL".into(),
                latitude: 51.75,
                longitude: -1.25,
                source_url: "https://www.geonames.org/1".into(),
            }],
            gazetteer_sha256: None,
            gazetteer_source: None,
            warnings: vec![],
        }
    }
    #[test]
    fn review_records_scope_without_claiming_one_km_accuracy() {
        let report = report();
        let prior = ReviewedArea::from_match(&report, 0, 50.).unwrap();
        assert_eq!(prior.radius_km, Some(50.));
        assert!(prior.bounds.south < 51.4 && prior.bounds.north > 52.1);
        prior.validate(Some(prior.bounds)).unwrap();
        let mut changed = prior.bounds;
        changed.north += 0.01;
        assert!(prior.validate(Some(changed)).is_err());
        assert!(prior.validate(None).is_err());
        assert!(ReviewedArea::from_match(&report, 0, 0.5).is_err());
        let mut pole = report.clone();
        pole.places[0].latitude = 89.99;
        assert!(ReviewedArea::from_match(&pole, 0, 50.).is_err());
        let mut date_line = report.clone();
        date_line.places[0].longitude = 179.99;
        assert!(ReviewedArea::from_match(&date_line, 0, 50.).is_err());
    }
    #[test]
    fn broad_suggestion_requires_reviewed_manual_bounds_not_country_center() {
        let mut report = report();
        report.interpretation.hypotheses[0].scale = Scale::Country;
        assert!(ReviewedArea::from_match(&report, 0, 50.).is_err());
        report.interpretation.hypotheses[0].scale = Scale::Locality;
        report.places[0].feature_class = "A".into();
        report.places[0].feature_code = "PCLI".into();
        assert!(ReviewedArea::from_match(&report, 0, 50.).is_err());
        let bounds = Bounds {
            south: 50.,
            north: 52.,
            west: -2.,
            east: 0.,
        };
        let prior = ReviewedArea::from_bounds(&report, 0, bounds).unwrap();
        assert!(prior.radius_km.is_none() && prior.geoname_id.is_none());
        prior.validate(Some(bounds)).unwrap();
        let first = prior.evidence_sha256;
        report.interpretation.clues[0].description = "Changed visible evidence".into();
        assert_ne!(
            first,
            ReviewedArea::from_bounds(&report, 0, bounds)
                .unwrap()
                .evidence_sha256
        );
    }
    #[test]
    fn visual_report_preserves_recording_and_existing_output() {
        let dir = tempfile::tempdir().unwrap();
        let media = dir.path().join("video.mp4");
        std::fs::write(&media, "original").unwrap();
        let report = report();
        assert!(super::super::write_report(&report, &media, &media).is_err());
        let output = dir.path().join("report.json");
        super::super::write_report(&report, &output, &media).unwrap();
        let saved = std::fs::read(&output).unwrap();
        assert!(super::super::write_report(&report, &output, &media).is_err());
        assert_eq!(std::fs::read(output).unwrap(), saved);
        assert_eq!(std::fs::read_to_string(media).unwrap(), "original");
    }
    fn example() -> serde_json::Value {
        json!({"clues":[{"id":1,"category":"text","description":"A public sign reads Oxford.","frames":[1],"distinctive":true}],"hypotheses":[{"place":"Oxford","country_code":"GB","scale":"locality","clue_ids":[1],"reason":"Visible place name.","against":"The sign could refer to another place.","checks":["Compare the street layout with a map."]}],"limitations":"A place name alone does not locate the camera."})
    }
    #[test]
    fn model_cannot_invent_frame_provenance_or_coordinates() {
        let good = example();
        assert!(parse(&good.to_string(), 1).is_ok());
        let mut bad = good.clone();
        bad["clues"][0]["frames"] = json!([2]);
        assert!(parse(&bad.to_string(), 1).is_err());
        let mut bad = good.clone();
        bad["hypotheses"][0]["clue_ids"] = json!([9]);
        assert!(parse(&bad.to_string(), 1).is_err());
        let mut bad = good.clone();
        bad["hypotheses"][0]["latitude"] = json!(51.7);
        assert!(parse(&bad.to_string(), 1).is_err());
        let mut bad = good;
        bad["clues"][0]["frames"] = json!([1, 1]);
        assert!(parse(&bad.to_string(), 1).is_err());
    }
    #[test]
    fn truncated_or_narrative_model_output_is_not_a_success() {
        assert!(parse("{\"clues\":[]", 1).is_err());
        assert!(parse(&format!("It is Oxford! {}", example()), 1).is_err());
        assert!(
            parse(
                r#"{"clues":[],"hypotheses":[],"limitations":"Only generic waves are visible."}"#,
                3
            )
            .is_ok()
        );
    }
    #[test]
    fn new_generation_requires_future_checks_while_old_reports_remain_readable() {
        let mut data = example();
        assert!(parse_generated(&data.to_string(), 1).is_ok());
        data["hypotheses"][0]["checks"] = json!(["Maps confirm this location."]);
        assert!(parse_generated(&data.to_string(), 1).is_err());
        assert!(parse(&data.to_string(), 1).is_ok());
        data["hypotheses"][0]["checks"] = json!(["Compare "]);
        assert!(parse_generated(&data.to_string(), 1).is_err());
        let mut old = example();
        old["clues"][0]
            .as_object_mut()
            .unwrap()
            .remove("distinctive");
        assert!(parse_generated(&old.to_string(), 1).is_err());
        assert!(
            parse(&old.to_string(), 1).unwrap().clues[0]
                .distinctive
                .is_none()
        );
    }
    #[test]
    fn generic_guesses_are_retained_separately_without_becoming_search_suggestions() {
        let mut data = example();
        data["clues"][0]["distinctive"] = json!(false);
        let mut anchor = data["clues"][0].clone();
        anchor["id"] = json!(2);
        anchor["distinctive"] = json!(true);
        data["clues"].as_array_mut().unwrap().push(anchor);
        let mut supported = data["hypotheses"][0].clone();
        supported["place"] = json!("A distinct public landmark");
        supported["clue_ids"] = json!([2]);
        data["hypotheses"].as_array_mut().unwrap().push(supported);
        let mut parsed = parse_generated(&data.to_string(), 1).unwrap();
        let withheld = withhold_unsupported(&mut parsed);
        assert_eq!(withheld.len(), 1);
        assert_eq!(withheld[0].place, "Oxford");
        assert_eq!(parsed.clues.len(), 2);
        assert_eq!(parsed.hypotheses.len(), 1);
        assert_eq!(parsed.hypotheses[0].clue_ids, [2]);
        parsed.clues[1].distinctive = Some(false);
        assert_eq!(withhold_unsupported(&mut parsed).len(), 1);
        assert!(parsed.hypotheses.is_empty());
    }
    #[test]
    fn repeated_evidence_is_merged_and_hypothesis_references_are_preserved() {
        let mut input = example();
        let mut duplicate = input["clues"][0].clone();
        duplicate["id"] = json!(2);
        duplicate["frames"] = json!([2]);
        duplicate["distinctive"] = json!(false);
        input["clues"].as_array_mut().unwrap().push(duplicate);
        input["hypotheses"][0]["clue_ids"] = json!([1, 2]);
        let duplicate = input["hypotheses"][0].clone();
        input["hypotheses"].as_array_mut().unwrap().push(duplicate);
        let mut parsed = parse(&input.to_string(), 2).unwrap();
        assert_eq!(deduplicate(&mut parsed), (1, 1));
        assert_eq!(parsed.clues.len(), 1);
        assert_eq!(parsed.clues[0].frames, [1, 2]);
        assert_eq!(parsed.clues[0].distinctive, Some(false));
        assert_eq!(parsed.hypotheses[0].clue_ids, [1]);
        assert!(parse(&serde_json::to_string(&parsed).unwrap(), 2).is_ok());
        parsed.hypotheses[0].against = parsed.hypotheses[0].reason.clone();
        assert!(parsed.hypotheses[0].repeats_support_as_uncertainty());
        assert_eq!(withhold_unsupported(&mut parsed).len(), 1);
    }
    #[test]
    fn lookup_retains_homonyms_and_uses_country_not_model_coordinates() {
        let report = parse(&example().to_string(), 1).unwrap();
        let row = |id, country, lat| {
            format!(
                "{id}\tOxford\tOxford\t\t{lat}\t-1.2\tP\tPPL\t{country}\t\t\t\t\t\t0\t0\t0\tUTC\t2026-01-01\n"
            )
        };
        let text = row(1, "GB", 51.7) + &row(2, "US", 34.3) + &row(3, "GB", 52.0);
        let matches = match_places(text.as_bytes(), &report, &Control::default()).unwrap();
        assert_eq!(
            matches.iter().map(|p| p.geoname_id).collect::<Vec<_>>(),
            [1, 3]
        );
        assert_eq!(matches[0].latitude, 51.7);
    }
    #[test]
    fn parenthesized_names_require_both_aliases_on_the_same_feature() {
        let mut report = parse(&example().to_string(), 1).unwrap();
        report.hypotheses[0].place = "Los Angeles International Airport (LAX)".into();
        report.hypotheses[0].country_code = "US".into();
        let row = |id, name, aliases| {
            format!(
                "{id}\t{name}\t{name}\t{aliases}\t33.94\t-118.41\tS\tAIRP\tUS\t\t\t\t\t\t0\t0\t0\tUTC\t2026-01-01\n"
            )
        };
        let data = row(1, "Los Angeles International Airport", "LAX,KLAX")
            + &row(2, "Los Angeles International Airport", "OTHER")
            + &row(3, "Another airport", "LAX");
        let found = match_places(data.as_bytes(), &report, &Control::default()).unwrap();
        assert_eq!(found.iter().map(|p| p.geoname_id).collect::<Vec<_>>(), [1]);
        report.hypotheses[0].place = "Los Angeles International Airport (Texas)".into();
        assert!(
            match_places(data.as_bytes(), &report, &Control::default())
                .unwrap()
                .is_empty()
        );
    }
    #[test]
    fn disabled_visual_reasoning_does_not_read_or_download() {
        assert!(
            super::super::analyze(
                std::path::Path::new("missing.mp4"),
                None,
                &super::super::Options::default(),
                &Control::default(),
                &|_, _| panic!("disabled progress")
            )
            .unwrap()
            .is_none()
        );
    }
}
