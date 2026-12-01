# CHANGELOG.md

All notable changes to the **Autonomous AI Live Stream Clipping System** are documented in this file.

---

## [1.0.2-tests] - 2026-12-02 (`TASK-002` Offline Test Foundation)

### Added
- Offline `unittest` suite under `tests/`:
  - `tests/__init__.py`
  - `tests/test_audio_and_transcriber.py` (AudioAnalyzer, mocked SpeechTranscriber, VisualAnalyzer missing-file, mocked StreamCapture)
  - `tests/test_moment_detector.py` (100-point scoring matrix, metadata generation, overlap deduplication)
  - `tests/test_subtitle_gen.py` (ASS timestamp formatting, offset shifting/clamping, word grouping, scale pop, watermark handling)
  - `tests/test_video_editor.py` (Windows ASS path escaping, Layout A/B filtergraphs, mocked `h264_amf` -> `libx264` fallback)
  - `tests/test_quality_control.py` (FFprobe pass/fail checks and missing-video contact sheet handling)
  - `tests/test_pipeline.py` (windowing, cleanup, and offline/live abort & error handling)
  - `tests/test_smoke_render.py` (separate genuine local FFmpeg render + QC smoke test against `sample_stream.mp4`)

### Changed
- Fixed `test_e2e_pipeline.py` to target local `sample_stream.mp4` (removing nonexistent `test_slice.mp4` and hardcoded user paths), resolve FFmpeg binaries dynamically, output to local `processing/e2e_test/`, report RSS memory usage, and return explicit exit codes (`0` pass / `1` fail).
- **No `app/*.py` clipping logic or scoring algorithm was modified.**

---

## [1.0.1-audit] - 2026-12-01 (Workflow Initialization & Baseline Audit)

### Added
- Created multi-agent governance and architecture documentation at project root:
  - `PROJECT_CONTEXT.md`
  - `ARCHITECTURE.md`
  - `TASKS.md`
  - `CHANGELOG.md`
  - `AGENT_HANDOFF.md`
- Added `.gitignore` to exclude `.venv/`, `models/`, `recordings/`, `processing/`, `output/`, `logs/`, and binary media artifacts from Git tracking.
- Created pre-workflow backup archive outside the repository (`../backups/viral_clipping_backup_20261201.zip`, 65 files).
- Initialized Git repository on branch `main` with baseline snapshot commit.

### Changed
- **No application source code or configuration files were modified.**

---

## [1.0.0] - 2026-11-22 to 2026-11-26 (Pre-Workflow Existing State)
*Reconstructed from existing files and `logs/pipeline.log` during initial audit:*
- Core 9-module pipeline in `app/` (`capture.py`, `audio_analyzer.py`, `transcriber.py`, `visual_analyzer.py`, `moment_detector.py`, `subtitle_gen.py`, `video_editor.py`, `quality_control.py`, `pipeline.py`).
- Verified `h264_amf` hardware-accelerated 1080x1920 vertical rendering + QC on `TestStreamer` (`2026-11-22`, `2026-11-23`) and `IShowSpeed` (`2026-11-24`).
- Added VTT moment-parsing and batch VOD clipping scripts (`parse_stream_events.py`, `batch_render_easter_eggs.py`) and sibling workspace scripts/branding assets.
