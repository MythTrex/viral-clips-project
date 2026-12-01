# ARCHITECTURE.md

## 1. High-Level Pipeline Architecture
The system operates in three modes orchestrated by `app/pipeline.py` (`ClippingPipeline`):
1. **Live Stream Mode (`--url` / interactive)**: Validates stream via `yt-dlp`, launches rolling 30-second `.ts` segment capture, and polls `recordings/<Streamer>/` for completed segments.
2. **Offline Video Mode (`--test-sample`)**: Slides a 30s analysis window (5s overlap) across a local video file.
3. **Forced Render Test (`--force-render --test-sample`)**: Bypasses audio/transcription/visual analysis with a 24-word dummy transcript to verify ASS generation, 9:16 rendering, and FFprobe QC.

```text
YouTube / Twitch URL  (or Local MP4)
        │
        ▼
[app/capture.py] StreamCapture
  ├─ get_stream_metadata()  ──▶ yt-dlp --dump-json
  └─ start_rolling_capture()──▶ yt-dlp | ffmpeg -f segment (30s .ts)
        │
        ▼
[app/pipeline.py] ClippingPipeline._process_segment_window()
  ├─ Extract temp_slice_X_Y.mp4 (ffmpeg -c copy)
  ├─ 1. [app/audio_analyzer.py] AudioAnalyzer
  │      └─ extract_pcm_audio() (16kHz f32le pipe) ─▶ analyze_audio()
  ├─ 2. [app/transcriber.py] SpeechTranscriber
  │      └─ faster-whisper (tiny, int8, CPU, VAD) ─▶ word timestamps + hook score
  ├─ 3. [app/visual_analyzer.py] VisualAnalyzer
  │      └─ OpenCV 1 fps sampling ─▶ motion/scene cuts + Haar facecam localization
  ├─ 4. [app/moment_detector.py] MomentDetector
  │      └─ score_candidate() (100-pt matrix) ─▶ threshold & is_duplicate()
  ├─ 5. [app/subtitle_gen.py] SubtitleGenerator
  │      └─ generate_ass() ─▶ 4-word grouped Hormozi karaoke (.ass)
  ├─ 6. [app/video_editor.py] VideoEditor
  │      └─ render_clip() ─▶ 1080x1920 9:16 filtergraph (h264_amf -> libx264 fallback)
  └─ 7. [app/quality_control.py] QualityControl
         └─ verify_clip() (ffprobe) + generate_contact_sheet() (3x3 JPG)
```

---

## 2. Module Inventory (`AI_Clipping_System/app/`)

| Module | Primary Class | Responsibility | Key Inputs / Outputs |
| :--- | :--- | :--- | :--- |
| `run.py` | — | CLI bootstrapper; re-execs with `.venv\Scripts\python.exe` if invoked from another Python interpreter | `sys.argv` → `app/pipeline.py` |
| `app/pipeline.py` | `ClippingPipeline` | Central orchestrator; loads `config/settings.json`, manages live polling, offline windowing, cleanup, and metadata output | Config JSON, URL/MP4 → MP4 + JSON + `_qc.jpg` |
| `app/capture.py` | `StreamCapture`, `CaptureProcess` | Platform detection (YouTube/Twitch), `yt-dlp` JSON metadata, piped `yt-dlp \| ffmpeg` rolling `.ts` capture | Stream URL → `seg_%05d.ts` + `playlist.m3u8` |
| `app/audio_analyzer.py` | `AudioAnalyzer` | Extracts 16 kHz mono PCM `float32` via FFmpeg stdout pipe; calculates 0.5s windowed RMS, spike ratio, silence ratio, intensity score (0–10) | Video file → `np.ndarray` + metrics dict |
| `app/transcriber.py` | `SpeechTranscriber` | Lazy-loads `faster-whisper` (`tiny`, `int8`, `cpu`, `cpu_threads=4`), runs `beam_size=1` with Silero VAD, builds sentences & detects opening hooks | 16 kHz PCM → `text`, `words[]`, `sentences[]`, `hook_score` |
| `app/visual_analyzer.py` | `VisualAnalyzer` | Samples video at `sample_fps` (default `1.0`); computes `480x270` grayscale frame diffs (`mean_diff > 35.0` = scene cut); runs Haar cascade (`haarcascade_frontalface_default.xml`) on `960x540` frames; clusters median face bbox expanded 2.5x (min `400x300`) | Video file → `facecam_crop`, `scene_cuts`, `visual_activity_score` |
| `app/moment_detector.py` | `MomentDetector` | Evaluates 100-point weighted scoring matrix; categorizes (`>=85` Exceptional, `>=75` Strong, `>=65` Potential, `<65` Rejected); generates Shorts title/desc/hashtags; checks timestamp overlap (`>50%`) | Multimodal metrics → score dict + metadata JSON |
| `app/subtitle_gen.py` | `SubtitleGenerator` | Generates ASS v4+ karaoke subtitles (`Impact`, 70px, electric yellow `#FFE500` -> `&H0000E5FF&`, scale pop `115% -> 100%`, `\pos(540, pos_y)`), groups up to 4 words or sentence punctuation | `words[]` → `.ass` file |
| `app/video_editor.py` | `VideoEditor` | Builds FFmpeg `filter_complex` for 1080x1920 (`boxblur=25:2`, `eq=brightness=-0.15`; Layout A: `620x480` facecam top + `1080x1440` gameplay bottom; Layout B: centered `1080x1440` fallback), burns ASS, normalizes audio (`dynaudnorm`), encodes via `h264_amf` (`-b:v 6M -quality speed`) with `libx264` fallback | Source video + `.ass` → 1080x1920 `.mp4` |
| `app/quality_control.py` | `QualityControl` | Runs `ffprobe -print_format json`; enforces `>=50 KB`, `h264` video at `1080x1920`, `aac` audio present, `duration >= 5.0s`; generates 3x3 thumbnail grid (`180x320` tiles) | `.mp4` → `(passed, report)` + `_qc.jpg` |

---

## 3. Auxiliary & Ad-Hoc Scripts
Outside the core `ClippingPipeline` execution path, the project contains VOD highlight scripts that import `app.*` directly:
- `AI_Clipping_System/parse_stream_events.py`: Parses YouTube `.en.vtt` captions (`speed_sub.en.vtt`), clusters keyword hits within 75s, outputs `ranked_moments.json`.
- `AI_Clipping_System/batch_render_easter_eggs.py`: Hardcoded 4-clip batch downloader/renderer for a specific stream using `yt-dlp --download-sections` + `app.*` modules; outputs to `%USERPROFILE%\Desktop\AI_Clips\IShowSpeed`.
- `../find_top_stream_moments.py`, `../inspect_moments.py`, `../download_5_raw_slices.py`, `../render_all_5_shorts.py`, `../render_stream_clips.py`: Similar ad-hoc scripts for a second stream (`speed_kai_sub.en.vtt`), writing to `wiral-clips-branding/clips/` and `%USERPROFILE%\Desktop\AI_Clips\IShowSpeed_Kai`.

---

## 4. Configuration (`config/settings.json`) & Observed Discrepancies
Many keys in `config/settings.json` are currently **not wired** into `VideoEditor`, `SubtitleGenerator`, or `MomentDetector` (they are hardcoded inside the Python classes instead):

- **Unused / Partially Wired Keys**:
  - `system.audio_codec` (`"aac"`), `system.audio_bitrate` (`"192k"`) — hardcoded in `VideoEditor._execute_ffmpeg`.
  - `video.target_fps` (`30`), `video.background_blur` (`"boxblur=25:2"`), `video.background_brightness` (`-0.15`), `video.top_area_height` (`480`), `video.bottom_area_height` (`1440`), `video.facecam_target_width` (`620`), `video.facecam_target_height` (`480`) — hardcoded in `VideoEditor._build_filtergraph`.
  - `analysis.preferred_clip_duration_sec` (`35`), `analysis.exceptional_clip_duration_sec` (`90`) — unused in `MomentDetector` / `ClippingPipeline`.
  - `subtitles.alignment` (`2`) — unused in `pipeline.py`; `SubtitleGenerator._build_header` hardcodes `Alignment=2`, while `generate_ass()` overrides coordinates with `\pos(540, <pos_y>)` using `config["subtitles"]["vertical_margin"]` (`580` in `settings.json`, vs `620` default in `SubtitleGenerator` and ad-hoc scripts).

---

## 5. Known Bugs, Technical Debt & Risks (Verified from Source & Logs)

1. **Live Mode Duplicate Detection Timestamp Collision (`app/pipeline.py:358`, `app/moment_detector.py:218`)**:
   - `run_live` passes each individual `seg_XXXXX.ts` file to `process_offline_video()`. Each `.ts` segment has `reset_timestamps=1` and starts at `0.0s`.
   - `MomentDetector.is_duplicate(start_sec, ...)` and `register_approved_moment(clip_start, ...)` store segment-local `0.0..30.0s` timestamps rather than stream-global offsets. Consequently, an approved clip from `seg_00001.ts` at `[0..30s]` can cause genuine moments in later `.ts` segments (`seg_00002.ts`, etc.) to be falsely rejected as >50% overlapping duplicates.

2. **ASS Subtitle Desync When `clip_start` Is Trimmed (`app/pipeline.py:224-245`)**:
   - `_process_segment_window` transcribes `temp_slice_path` (producing word timestamps relative to `start_sec`), then adjusts `clip_start = max(0.0, start_sec + first_word_time - 0.5)`.
   - Line 243 passes `clip_start_offset=0.0 if analysis_target == temp_slice_path else (clip_start - start_sec)`.
   - Because `VideoEditor.render_clip` cuts `video_path` starting at `clip_start` (not `start_sec`), any segment where `first_word_time > 0.5` will have subtitles shifted late by `(first_word_time - 0.5)` seconds.

3. **Live Mode Segment Boundary Splitting (`app/pipeline.py:354-363`)**:
   - Rolling capture creates 30-second `.ts` files and analyzes each one in isolation. Any viral moment spanning across a 30s `.ts` file boundary is split, and clips cannot reach the configured 35–60s preferred/max duration in live mode.

4. **Substring Keyword False Positives (`app/moment_detector.py:64,71,80`, `app/transcriber.py:118`)**:
   - Keyword detection checks `term in text` without word boundaries (`\b`), causing common words like `"know"`/`"now"`/`"not"` to match `"no"`, `"window"` to match `"win"`, `"bigger"` to match `"gg"`, etc., inflating scores.

5. **Watermark Logic Gap (`app/subtitle_gen.py:74`, `app/video_editor.py:138-153`)**:
   - When `ass_subtitle_path` is provided, `VideoEditor._build_filtergraph` takes the `if ass_subtitle_path` branch and skips the `drawtext` watermark fallback.
   - `SubtitleGenerator.generate_ass` only handles text watermarks (`not os.path.isfile(watermark)`). Therefore, passing an image file path as `--watermark` alongside subtitles silently applies no watermark at all.

6. **ASS Special Character Unescaped (`app/subtitle_gen.py:118-127`)**:
   - Transcribed words are inserted into ASS Dialogue lines without escaping `{`, `}`, or newlines.

7. **Broken `test_e2e_pipeline.py` & Missing Automated Test Suite**:
   - `test_e2e_pipeline.py` points to `AI_Clipping_System\test_slice.mp4`, which does not exist in the workspace (`sample_stream.mp4` exists instead). There are no unit tests (`pytest`/`unittest`) yet.

8. **Relative Log Path Sensitivity (`app/capture.py:123`)**:
   - `StreamCapture.start_rolling_capture` opens `os.path.join("logs", ...)` relative to CWD instead of `base_dir`, failing if launched from outside `AI_Clipping_System`.

9. **Silent Audio Handling Mismatch (`app/video_editor.py:177`, `app/quality_control.py:95-100`)**:
   - `VideoEditor` uses optional audio mapping (`-map 0:a?`), while `QualityControl.verify_clip` strictly requires an AAC audio stream. A video-only input renders successfully in `VideoEditor` and then fails QC.

10. **Facecam Detection Multi-Face Median Drift (`app/visual_analyzer.py:86-149`)**:
    - Haar cascade runs on the entire `960x540` frame; if in-game character faces or co-streamers are detected alongside the webcam, `np.median` can pull `facecam_crop` away from the actual webcam corner.

11. **Dead Loop Condition (`app/pipeline.py:344`)**:
    - `while capture_proc.poll() is None or True:` is always truthy; loop termination relies on an internal `break` check.

12. **Hardcoded User-Specific Absolute Paths & Uncleaned Runtime Artifacts**:
    - `config/settings.json` and ad-hoc scripts embed user-specific absolute paths (`%USERPROFILE%\...`).
    - `processing/` holds leftover `subtitles_*.ass` and `temp_slice_0_30.mp4`; `recordings/IShowSpeed/` holds 55 `.ts` files (~724 MB) from the interrupted 2026-11-24 run. (Do not delete without explicit approval.)
