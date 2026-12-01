# TASKS.md

> **Workflow Rule**: Before implementing any task below, its **Objective**, **Files Affected**, and **Acceptance Criteria** must be reviewed and confirmed. Work must happen on an isolated Git branch and be verified with actual test execution before updating `AGENT_HANDOFF.md` and `CHANGELOG.md`.

---

## Completed Tasks

### TASK-001: Initial Architecture Audit, Backup & Multi-Agent Workflow Setup
- **Status**: `ACCEPTED` (Reviewed by ChatGPT)
- **Objective**: Inspect existing codebase, hardware/environment constraints, and sibling scripts without modifying application code; create a clean pre-workflow backup; initialize Git and create the 5 core governance documentation files.
- **Files Affected**:
  - Added: `.gitignore`, `PROJECT_CONTEXT.md`, `ARCHITECTURE.md`, `TASKS.md`, `CHANGELOG.md`, `AGENT_HANDOFF.md`
  - Backup created outside repo: `../backups/viral_clipping_backup_20261201.zip`
  - Application code modified: **None**
- **Acceptance Criteria**:
  - [x] All `app/*.py`, `config/settings.json`, entrypoints, logs, and sibling scripts inspected.
  - [x] Pre-workflow backup archive created and verified (`65` files).
  - [x] All 5 documentation files created without exposing credentials, API keys, or PII.
  - [x] Zero application code modifications made during audit.
  - [x] Git repository initialized with baseline commit and clean status.

### TASK-002: Baseline Test Harness & Fix `test_e2e_pipeline.py`
- **Status**: `READY_FOR_REVIEW` (Branch `feat/task-002-test-harness`)
- **Objective**: Establish a lightweight, offline, repeatable `unittest` suite covering moment detection/scoring, timestamp handling, subtitle generation, video rendering, quality control, and pipeline error handling (with mocked expensive/network components plus a separate genuine local render smoke test), and fix `test_e2e_pipeline.py` to reference `sample_stream.mp4` and output to a local `processing/e2e_test` directory instead of Desktop.
- **Files Affected**:
  - Modified: `test_e2e_pipeline.py`, `TASKS.md`, `CHANGELOG.md`, `AGENT_HANDOFF.md`
  - Added: `tests/__init__.py`, `tests/test_audio_and_transcriber.py`, `tests/test_moment_detector.py`, `tests/test_subtitle_gen.py`, `tests/test_video_editor.py`, `tests/test_quality_control.py`, `tests/test_pipeline.py`, `tests/test_smoke_render.py`
  - Application code (`app/*.py`) modified: **None**
- **Acceptance Criteria**:
  - [x] Offline `unittest` suite passes in `.venv` within memory limits (`56.7 MB` RSS across 38 tests).
  - [x] Separate genuine local rendering + QC smoke test (`tests/test_smoke_render.py`) passes on `sample_stream.mp4` (`h264_amf`, `1080x1920`, `aac`).
  - [x] `test_e2e_pipeline.py` runs offline on `sample_stream.mp4` (no `test_slice.mp4` reference, no livestream download) and passes `QualityControl.verify_clip` (`243.4 MB` final RSS).
  - [x] Existing clipping architecture and scoring algorithm remain unmodified.

---

## Backlog (Prioritized Candidates — Do Not Implement Until Scoped & Approved)

### TASK-003: Fix ASS Subtitle Offset Desync in `_process_segment_window`
- **Status**: `PROPOSED`
- **Objective**: Fix the subtitle timing offset bug in `app/pipeline.py` (`line 243`) so that when `clip_start` is advanced to `start_sec + first_word_time - 0.5`, `clip_start_offset` subtracts `(clip_start - start_sec)` even when `analysis_target == temp_slice_path`.
- **Files Affected**: `app/pipeline.py`, `tests/`.
- **Acceptance Criteria**:
  - When a segment starts with 4 seconds of silence before the first spoken word, the generated `.ass` first word starts at `~0.5s`, matching the trimmed MP4 audio.
  - Existing behavior when `first_word_time <= 0.5` remains unchanged.

### TASK-004: Fix Live Mode Timestamp Tracking & Duplicate Collision (`run_live`)
- **Status**: `PROPOSED`
- **Objective**: Track cumulative stream offset across rolling `.ts` segments in `ClippingPipeline.run_live()` so `MomentDetector.is_duplicate()` and `register_approved_moment()` operate on stream-global timestamps instead of colliding at `0.0..30.0s` for every segment.
- **Files Affected**: `app/pipeline.py`, `app/moment_detector.py`, `tests/`.
- **Acceptance Criteria**:
  - Sequential 30s `.ts` segments receive monotonically increasing stream-global timestamps in `MomentDetector` and metadata JSON (`start_time_sec`).
  - Two distinct viral segments across consecutive `.ts` files are not falsely rejected as duplicates.

### TASK-005: Word-Boundary Keyword Matching & ASS Character Escaping
- **Status**: `PROPOSED`
- **Objective**: Replace substring `term in text` checks in `MomentDetector` and `SpeechTranscriber` with word-boundary regex matching, and escape `{`, `}`, and newlines in `SubtitleGenerator.generate_ass`.
- **Files Affected**: `app/moment_detector.py`, `app/transcriber.py`, `app/subtitle_gen.py`, `tests/`.
- **Acceptance Criteria**:
  - Words like `"know"`, `"window"`, `"bigger"` no longer trigger `"no"`, `"win"`, `"gg"`.
  - Multi-word phrases (`"oh my god"`, `"no way"`, `"look at this"`) still match accurately.
  - Braces in transcript words do not corrupt ASS override tags.

### TASK-006: Wire Unused `config/settings.json` Parameters & Fix Relative Log Path
- **Status**: `PROPOSED`
- **Objective**: Wire `video.*` and `system.audio_*` config values from `config/settings.json` into `VideoEditor` (preserving current defaults when omitted), make `StreamCapture` resolve `logs/` relative to project root, and fix `while capture_proc.poll() is None:` in `app/pipeline.py`.
- **Files Affected**: `app/video_editor.py`, `app/capture.py`, `app/pipeline.py`, `tests/`.
- **Acceptance Criteria**:
  - Default behavior with current `settings.json` produces identical FFmpeg commands.
  - Launching `run.py` from outside `AI_Clipping_System/` writes capture logs into `AI_Clipping_System/logs/`.

### TASK-007: Support Image/Overlay Watermarks Alongside ASS Subtitles (Optional / Feature)
- **Status**: `PROPOSED`
- **Objective**: Allow optional text or PNG watermark (e.g., from `wiral-clips-branding/`) to render cleanly even when ASS subtitles are active, while preserving strict default `watermark=None` policy.
- **Files Affected**: `app/video_editor.py`, `app/subtitle_gen.py`, `tests/`.
- **Acceptance Criteria**:
  - `watermark=None` produces zero watermark (default preserved).
  - Image PNG watermark overlays cleanly in top/bottom safe area alongside burned-in ASS subtitles.
