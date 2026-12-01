# PROJECT_CONTEXT.md

## 1. Project Overview
The **Autonomous AI Live Stream Clipping System** (`AI_Clipping_System`) is a Windows-based, local-first automated pipeline that ingests YouTube Live or Twitch Live streams (or local MP4 recordings), detects high-energy / viral moments using multimodal scoring (audio dynamics, speech transcription, and visual scene/facecam analysis), and renders 9:16 vertical Shorts (`1080x1920`, H.264/AAC) with burned-in Hormozi-style word-by-word karaoke ASS subtitles and automated FFprobe quality control.

An accompanying set of ad-hoc batch scripts and PowerShell branding generators also exists in the parent scratch workspace (see Section 5) for curated VOD moment extraction and channel branding (`wiral-clips-branding`).

---

## 2. Multi-Agent Development Workflow & Roles
This project uses a two-agent workflow designed to preserve existing functionality and keep changes auditable:

- **Primary Implementation Agent (Antigravity)**:
  - Inspects source code, implements scoped changes on isolated Git branches, writes/runs tests, maintains project documentation, and prepares handoff packages.
- **Independent Research & Code-Review Agent (ChatGPT)**:
  - Reviews proposed designs, inspects diffs, validates acceptance criteria and edge cases, and provides research/recommendations.

### Operating Rules
1. **Preserve working functionality**: Do not redesign or rewrite working pipeline modules unnecessarily.
2. **Pre-implementation specification**: Before implementing any task, document its **Objective**, **Files Affected**, and **Acceptance Criteria** in `TASKS.md`.
3. **Isolated Git workflow**: Work on dedicated feature/fix branches (`feat/...`, `fix/...`, `docs/...`) with atomic commits; never overwrite another agent's changes without reviewing them first.
4. **Honest verification**: Only report tests or checks as passing if they were actually executed after the final edit, and record actual command output.
5. **Change tracking**: Record every meaningful code or workflow change in `CHANGELOG.md`.
6. **Handoff discipline**: When a task is ready for review, update `AGENT_HANDOFF.md` with exact files changed, reasoning, actual test output, and unresolved risks.
7. **Security & privacy**: Never expose API keys, credentials, tokens, or personal information (including user-identifying paths) in documentation or commits.
8. **Data & production safety**: Never delete project media/data, alter production output settings, or publish videos without explicit user approval.

---

## 3. Hardware Constraints
Observed directly on the host machine during the initial audit:

| Resource | Specification / Observed State | Operational Impact |
| :--- | :--- | :--- |
| **CPU** | AMD Ryzen 5 5500U (6 Cores, 12 Logical Processors) | `faster-whisper` configured with `cpu_threads: 4`; `libx264` fallback uses `-threads 4` |
| **GPU / APU** | AMD Radeon Integrated Graphics (APU) | Uses `h264_amf` hardware encoder in FFmpeg as preferred encoder |
| **Physical RAM** | 8.00 GB total; **5.85 GB OS-visible** (2.15 GB reserved for APU VRAM) | **Critical constraint.** Observed free RAM as low as **0.51 GB** during idle inspection. Pipeline must run analysis stages sequentially and call `gc.collect()` aggressively; never load larger Whisper models (`small`/`medium`) or run parallel heavy encodes. |
| **Disk (`C:`)** | 475.92 GB total, **276.95 GB free** (at audit time) | Config enforces `min_free_disk_gb: 10.0` before live capture; live mode deletes processed `.ts` segments to bound disk usage. |

---

## 4. Environment & Dependencies

### Runtime & System Tools
- **OS**: Windows (PowerShell / Batch launcher `start_clipping.bat`)
- **Python**: `3.11.9` inside local virtual environment `.venv/`
- **Git**: `2.56.1.windows.1`
- **FFmpeg / FFprobe**: `N-129166-gae9f4540cb-20261121` installed at `%LOCALAPPDATA%\Programs\ffmpeg\ffmpeg.exe` and `ffprobe.exe`
  - Verified compiled encoders: `h264_amf`, `libx264`, `aac`
  - Verified subtitle support: `--enable-libass`, `--enable-fontconfig`, `--enable-libfreetype`
- **System Font**: `Impact` (referenced by `config/settings.json` and `app/subtitle_gen.py`)
- **Network**: Required by `yt-dlp` for live stream metadata/capture and VOD section downloads (live capture fails with `getaddrinfo failed` when offline).
- **Local ML Weights**: `Systran/faster-whisper-tiny` cached locally in `models/models--Systran--faster-whisper-tiny/`.

### Python Dependencies (`.venv`)
Key packages observed via `pip list`:
- `faster-whisper==1.2.1` (`ctranslate2==4.9.0`, `tokenizers==0.23.3`, `onnxruntime==1.32.0`, `huggingface_hub==2.4.0`, `av==18.1.1`)
- `opencv-python==4.14.0.94`
- `numpy==2.4.6`
- `yt-dlp==2026.10.26`
- `psutil==7.2.2`
- `pillow==13.0.0`
- `PyYAML==6.0.4`

*(Note: No `requirements.txt` or `pyproject.toml` currently exists in the repository; tracked as a task in `TASKS.md`.)*

---

## 5. Workspace Layout & External Sibling Artifacts
The core system lives in `AI_Clipping_System/`, while several ad-hoc scripts and media assets sit in the parent `scratch/` directory:

- **`AI_Clipping_System/`** (Core Application):
  - `app/` — Core pipeline package (9 Python modules)
  - `config/settings.json` — System, video layout, subtitle styling, scoring weights, and storage configuration
  - `run.py`, `start_clipping.bat` — Entry points (auto-delegates to `.venv\Scripts\python.exe`)
  - `test_e2e_pipeline.py` — Standalone integration test script (currently references missing `test_slice.mp4`)
  - `parse_stream_events.py`, `batch_render_easter_eggs.py`, `ranked_moments.json`, `speed_sub.en.vtt` — VOD VTT keyword mining and batch rendering utilities
  - `sample_stream.mp4`, `test_audio.wav` — Local test media
  - `recordings/`, `processing/`, `output/`, `metadata/`, `reports/`, `logs/`, `models/` — Runtime directories (Note: configured `output_dir` in `settings.json` points to `%USERPROFILE%\Desktop\AI_Clips`)
- **Parent `scratch/` Sibling Files** (Outside `AI_Clipping_System/`, preserved untouched):
  - `find_top_stream_moments.py`, `inspect_moments.py`, `download_5_raw_slices.py`, `render_all_5_shorts.py`, `render_stream_clips.py` — Ad-hoc scripts importing `AI_Clipping_System/app` modules for VOD highlight clipping
  - `raw_slices/`, `stream_info.json`, `top_5_moments.json`, `speed_kai_sub.en.vtt`, `uploaded_frame.jpg`
  - `wiral-clips-branding/` — PowerShell `System.Drawing` scripts (`generate_assets.ps1`, `generate_branding.ps1`, `generate_5_thumbnails.ps1`, `generate_quirky_thumbnails.ps1`, `generate_watermarks.ps1`) and generated PNG/MP4 assets.
  - `backups/viral_clipping_backup_20261201.zip` — Pre-workflow backup archive created during initial audit.
