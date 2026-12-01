# Autonomous AI Live Stream Clipping System

An intelligent, continuous AI clipping pipeline engineered specifically for Windows with AMD Ryzen / Radeon hardware.

## Intended Workflow
```text
Paste URL  ──▶  Automatic Rolling Analysis  ──▶  Multimodal AI Scoring  ──▶  1080x1920 Viral Shorts
```

Simply provide **ONE** link (YouTube Live or Twitch Live) and the system automatically:
1. Identifies the streaming platform (YouTube / Twitch).
2. Validates live status, streamer name, and quality parameters.
3. Captures rolling resilient `.ts` media segments without risking corrupted video fragments.
4. Performs continuous, low-memory multimodal analysis (audio energy, speech transcription via `faster-whisper`, visual scene analysis via OpenCV).
5. Detects viral candidate moments using a 100-point multimodal scoring matrix.
6. Refines context boundaries to preserve full conversational sentences and reactions.
7. Generates dynamic word-by-word Hormozi-style animated karaoke subtitles (`#FFE500` electric yellow active-word pop).
8. Applies viral 9:16 vertical editing (blurred background + enlarged facecam top / gameplay bottom, or smart centered crop fallback).
9. Renders final MP4 files using hardware-accelerated AMD AMF (`h264_amf`) with automatic multi-threaded CPU fallback (`libx264 -preset veryfast`).
10. Validates every deliverable with automated FFprobe technical and visual Quality Control.

---

## Hardware Profile & Benchmark Results

- **Processor**: AMD Ryzen 5 5500U (6 Cores, 12 Threads)
- **Graphics**: AMD Radeon™ Integrated Graphics APU
- **Physical RAM**: 8.00 GB (Samsung DDR4-3200)
- **OS Visible Memory**: 5.85 GB (2.15 GB hardware-reserved for APU VRAM)
- **Active Memory Footprint**:
  - `faster-whisper` (tiny INT8 CPU): **~139 MB** total process RSS during active inference.
  - Video rendering: **h264_amf** hardware acceleration verified at **37 fps (1.24x realtime)** on 1080x1920 vertical canvas.
  - OpenCV visual analysis: **< 35 MB** peak memory allocation via 1.0 fps sampling.

---

## Directory Organization

```text
AI_Clipping_System/
│
├── app/
│   ├── capture.py         # YouTube & Twitch stream extraction and rolling capture
│   ├── audio_analyzer.py  # Audio RMS dynamics, volume spike ratios, silence detection
│   ├── transcriber.py     # faster-whisper word-level transcription & opening hook detection
│   ├── visual_analyzer.py # OpenCV scene cut detection, visual activity, facecam localization
│   ├── moment_detector.py # 100-point AI viral scoring matrix & deduplication
│   ├── subtitle_gen.py    # Word-by-word Hormozi karaoke ASS subtitle generator
│   ├── video_editor.py    # 9:16 vertical canvas (1080x1920) with blurred background & AMF/CPU encoding
│   ├── quality_control.py # Automated FFprobe validation & 3x3 preview contact sheet generator
│   └── pipeline.py        # Central continuous live orchestration engine
│
├── config/
│   └── settings.json      # Configurable thresholds, layout geometry, font and weights
│
├── output/                # Exclusively completed, QC-verified .mp4 deliverable Shorts
│   └── <Streamer_Name>/
│       └── Clip_001.mp4
│
├── metadata/              # JSON metadata (Titles, descriptions, hashtags, moment scores)
│   └── <Streamer_Name>/
│       └── Clip_001.json
│
├── reports/               # 3x3 contact sheet previews & QC reports
│   └── <Streamer_Name>/
│       └── Clip_001_qc.jpg
│
├── recordings/            # Rolling stream fragments (preserved until clips are verified)
├── processing/            # Temporary scratch files and .ass subtitles (auto-cleaned)
├── models/                # Local faster-whisper model weights
├── logs/                  # Continuous pipeline diagnostics
├── run.py                 # Direct Python launcher
└── start_clipping.bat     # Windows double-click launcher
```

---

## How to Run

### Interactive One-Link Mode
Double-click `start_clipping.bat` or run:
```powershell
python run.py
```
Paste your YouTube Live or Twitch Live link when prompted:
```text
Enter YouTube Live or Twitch Live URL: https://www.youtube.com/watch?v=VIDEO_ID
```

### CLI Mode
```powershell
python run.py --url "https://www.twitch.tv/CHANNEL_NAME"
```

### Offline Test Mode
Test on any local MP4 sample video:
```powershell
python run.py --test-sample "path/to/sample.mp4"
```
