use soundgeo::{AnalysisMethod, Control, Job, archive::ArchiveRequest, geo::Bounds};

fn broad_area() -> Bounds {
    Bounds {
        south: -0.45,
        north: 0.45,
        west: -0.45,
        east: 0.45,
    }
}

#[test]
fn oversized_timing_grid_fails_before_decode_or_archive_download() {
    let temp = tempfile::tempdir().unwrap();
    let media = temp.path().join("recording.mkv");
    // Deliberately not decodable: configuration rejection must happen first.
    std::fs::write(&media, b"not decoded").unwrap();
    let cache = temp.path().join("empty-flight-cache");
    let job = Job {
        media,
        analysis_method: AnalysisMethod::PassageTiming,
        bounds: Some(broad_area()),
        archive: Some(ArchiveRequest {
            date_from: "2026-11-22".into(),
            date_to: None,
            cache: cache.clone(),
            provider: Default::default(),
        }),
        ..Default::default()
    };
    let progress = std::sync::Mutex::new(Vec::new());
    let error = soundgeo::analyze(&job, &Control::default(), &|message, _| {
        progress.lock().unwrap().push(message.to_owned());
    })
    .unwrap_err()
    .to_string();
    assert!(error.contains("112225 grid points"), "{error}");
    assert!(error.contains("50000 point limit"), "{error}");
    assert!(error.contains("Advanced audio & search"), "{error}");
    assert!(progress.lock().unwrap().is_empty());
    assert!(!cache.exists());
    assert_eq!(job.timing_options.grid_m, 300.);
    assert_eq!(job.bounds.unwrap().south, -0.45);
}

#[test]
fn explicit_coarser_timing_grid_keeps_the_same_area_and_fits() {
    let options = soundgeo::timing::Options {
        grid_m: 500.,
        ..Default::default()
    };
    let area = broad_area();
    options.validate(area).unwrap();
    let (points, spacing) = area.grid(options.grid_m, options.maximum_grid_points);
    assert_eq!(points.len(), 40804);
    assert_eq!(spacing, 500.);
    assert_eq!(points.first().unwrap().lat, area.south);
    assert_eq!(points.last().unwrap().lat, area.north);
    assert_eq!(points.last().unwrap().lon, area.east);
    assert_eq!(area.grid_point_count(spacing), points.len());
}

#[test]
fn timing_grid_preflight_covers_exact_budget_and_invalid_options() {
    let area = broad_area();
    let mut options = soundgeo::timing::Options {
        grid_m: 500.,
        maximum_grid_points: 40804,
        ..Default::default()
    };
    options.validate(area).unwrap();
    options.maximum_grid_points -= 1;
    assert!(
        options
            .validate(area)
            .unwrap_err()
            .to_string()
            .contains("40804 grid points")
    );
    options.maximum_grid_points += 1;
    options.timing_sigma_s = f64::NAN;
    assert!(
        options
            .validate(area)
            .unwrap_err()
            .to_string()
            .contains("Invalid passage-timing")
    );
}
