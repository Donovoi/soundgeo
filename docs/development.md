# Build and test

[Back to SoundGeo](../README.md) | [Release process](releasing.md)

Run builds and tests inside a VM. Install Rust stable, Python 3.14, CMake, Git,
the native build tools for your platform, and FFmpeg.
Windows requires the MSVC C++ build tools.
Linux requires X11, Wayland, and OpenGL development libraries, plus a file dialog portal.
The [CI configuration](../.github/workflows/ci.yml) lists the platform dependencies.

Prepare the pinned speech helpers, small detectors and fonts before testing.
This does not download the large recognition or translation weights:

```powershell
python scripts/build_speech_tools.py
python scripts/prepare_speech_test_tools.py
$env:SOUNDGEO_TEST_SPEECH_FONTS = (Resolve-Path "target/release/assets/speech-fonts").Path
```

On Linux, use `python3` and set
`export SOUNDGEO_TEST_SPEECH_FONTS="$PWD/target/release/assets/speech-fonts"`.
URL tests also need the downloaders described in the
[installation instructions](installation.md#linux-x64) on PATH; CI prepares
their pinned versions before testing.

```powershell
cargo fmt --all -- --check
cargo clippy --release --all-targets --locked -- -D warnings
cargo test --release --locked --all-targets
cargo test --release --locked --doc
cargo build --release --locked --bins
```

The build creates `soundgeo` and `soundgeo-cli` in `target/release`. Windows adds the `.exe` extension.
Run `cargo run --release` to start the desktop application from source.

Tests include generated videos, unknown recording times, missing data, damaged downloads, cancellation, and command-line use.
Real-recording accuracy tests are described separately in the [validation record](../validation/README.md).

Keep WSL checkouts, caches, logs and build artifacts on the native Linux filesystem.
Use each checkout's own `target/` directory. See [repository instructions](../AGENTS.md)
for test-log auditing and validation requirements.
