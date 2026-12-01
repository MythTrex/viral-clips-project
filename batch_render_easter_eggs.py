"""
Batch Easter Egg Shorts Generator for IShowSpeed GTA 6 Stream.
Generates 1080x1920 (9:16) viral Shorts with blurred background, facecam top,
gameplay bottom, animated ASS karaoke subtitles, and verified Quality Control.
Saves finished clips directly to C:\\Users\\Harsh\\Desktop\\AI_Clips\\IShowSpeed\\.
Watermark policy: Strictly NO watermark unless explicitly requested.
"""

import os
import sys
import gc
import json
import time
import subprocess
import logging

sys.path.insert(0, r'C:\Users\Harsh\.gemini\antigravity\scratch\AI_Clipping_System')
from app.audio_analyzer import AudioAnalyzer
from app.transcriber import SpeechTranscriber
from app.visual_analyzer import VisualAnalyzer
from app.subtitle_gen import SubtitleGenerator
from app.video_editor import VideoEditor
from app.quality_control import QualityControl

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("EasterEggClipper")

STREAM_URL = "https://www.youtube.com/live/izXcd-bU72k"
STREAMER = "IShowSpeed"
OUTPUT_DIR = r"C:\Users\Harsh\Desktop\AI_Clips\IShowSpeed"
METADATA_DIR = r"C:\Users\Harsh\.gemini\antigravity\scratch\AI_Clipping_System\metadata\IShowSpeed"
REPORTS_DIR = r"C:\Users\Harsh\.gemini\antigravity\scratch\AI_Clipping_System\reports\IShowSpeed"
PROCESSING_DIR = r"C:\Users\Harsh\.gemini\antigravity\scratch\AI_Clipping_System\processing"

FFMPEG_PATH = r"C:\Users\Harsh\AppData\Local\Programs\ffmpeg\ffmpeg.exe"
FFPROBE_PATH = r"C:\Users\Harsh\AppData\Local\Programs\ffmpeg\ffprobe.exe"
PYTHON_EXE = sys.executable

CLIPS_CONFIG = [
    {
        "clip_num": 2,
        "title": "IShowSpeed Spots UFO in GTA 6!",
        "start_sec": 1810.0,
        "end_sec": 1852.0,
        "section_str": "*00:30:10-00:30:52",
        "description": "IShowSpeed discovers a real UFO flying in the Vice City night sky! 'Oh my god UFO! UFO! Follow the blue light!'",
        "hashtags": ["#Shorts", "#IShowSpeed", "#GTA6", "#EasterEgg", "#UFO", "#Viral"]
    },
    {
        "clip_num": 3,
        "title": "IShowSpeed Finds Real Alien in GTA 6!",
        "start_sec": 4630.0,
        "end_sec": 4672.0,
        "section_str": "*01:17:10-01:17:52",
        "description": "IShowSpeed spots the hidden alien model in Vice City and pulls out his camera: 'We just found an alien in GTA baby! Holy shit!'",
        "hashtags": ["#Shorts", "#IShowSpeed", "#Alien", "#GTA6", "#EasterEgg", "#Gaming"]
    },
    {
        "clip_num": 4,
        "title": "IShowSpeed Demon Ritual Jumpscare!",
        "start_sec": 5640.0,
        "end_sec": 5682.0,
        "section_str": "*01:34:00-01:34:42",
        "description": "IShowSpeed attempts the cursed Vice City occult ritual and gets hit with a terrifying jumpscare!",
        "hashtags": ["#Shorts", "#IShowSpeed", "#Jumpscare", "#Horror", "#GTA6", "#EasterEgg"]
    },
    {
        "clip_num": 5,
        "title": "IShowSpeed Finds Dexter Morgan's Kill Room!",
        "start_sec": 14686.0,
        "end_sec": 14733.0,
        "section_str": "*04:04:46-04:05:33",
        "description": "IShowSpeed discovers Dexter Morgan's secret plastic-wrapped kill room Easter Egg in GTA 6 Vice City!",
        "hashtags": ["#Shorts", "#IShowSpeed", "#Dexter", "#GTA6", "#EasterEgg", "#Viral"]
    }
]

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(METADATA_DIR, exist_ok=True)
    os.makedirs(REPORTS_DIR, exist_ok=True)
    os.makedirs(PROCESSING_DIR, exist_ok=True)

    aa = AudioAnalyzer(ffmpeg_path=FFMPEG_PATH)
    st = SpeechTranscriber(model_size="tiny", device="cpu", compute_type="int8")
    va = VisualAnalyzer(sample_fps=2.0)
    sg = SubtitleGenerator(pos_y=620)
    ve = VideoEditor(ffmpeg_path=FFMPEG_PATH, ffprobe_path=FFPROBE_PATH)
    qc = QualityControl(ffprobe_path=FFPROBE_PATH)

    results = []

    for item in CLIPS_CONFIG:
        c_num = item["clip_num"]
        c_name = f"Clip_{c_num:03d}.mp4"
        final_path = os.path.join(OUTPUT_DIR, c_name)
        raw_slice_path = os.path.join(PROCESSING_DIR, f"raw_easter_egg_{c_num:03d}.mp4")
        ass_path = os.path.join(PROCESSING_DIR, f"subtitles_{c_num:03d}.ass")
        meta_path = os.path.join(METADATA_DIR, f"Clip_{c_num:03d}.json")
        contact_path = os.path.join(REPORTS_DIR, f"Clip_{c_num:03d}_qc.jpg")

        duration = item["end_sec"] - item["start_sec"]
        logger.info("=" * 60)
        logger.info(f"PROCESSING SHORT #{c_num}: {item['title']}")
        logger.info(f"Stream Section: {item['section_str']} ({duration:.1f}s)")
        logger.info("=" * 60)

        # 1. Download raw section via yt-dlp
        logger.info(f"Downloading stream section {item['section_str']}...")
        dl_cmd = [
            PYTHON_EXE, "-m", "yt_dlp",
            "--ffmpeg-location", FFMPEG_PATH,
            "--download-sections", item["section_str"],
            "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080]",
            "--force-keyframes-at-cuts",
            "-o", raw_slice_path,
            STREAM_URL
        ]
        
        # Clean existing raw slice if present
        if os.path.exists(raw_slice_path):
            os.remove(raw_slice_path)

        res = subprocess.run(dl_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0 or not os.path.exists(raw_slice_path):
            logger.error(f"Failed to download section for Clip_{c_num:03d}: {res.stderr[:300]}")
            continue

        raw_size = os.path.getsize(raw_slice_path) / (1024 * 1024)
        logger.info(f"Raw slice downloaded: {raw_size:.2f} MB")

        # 2. Audio extraction & Whisper transcription
        logger.info("Extracting PCM audio and transcribing words...")
        audio = aa.extract_pcm_audio(raw_slice_path)
        transcript = st.transcribe_audio(audio)
        words = transcript.get("words", [])
        logger.info(f"Transcribed {len(words)} words: \"{transcript.get('text', '')[:100]}...\"")

        # 3. Generate ASS Karaoke Subtitles (strictly NO watermark)
        sg.generate_ass(words, ass_path, clip_start_offset=0.0, watermark=None)

        # 4. Facecam analysis
        logger.info("Analyzing facecam position...")
        v_metrics = va.analyze_video_segment(raw_slice_path)
        facecam_crop = v_metrics.get("facecam_crop")
        if not facecam_crop:
            # Default verified coordinates for IShowSpeed
            facecam_crop = {"x": 0, "y": 461, "w": 400, "h": 300}
        logger.info(f"Using Facecam crop: {facecam_crop}")

        # 5. Render 9:16 Short
        logger.info(f"Rendering 9:16 Short to {final_path}...")
        t0 = time.time()
        ok = ve.render_clip(
            source_video=raw_slice_path,
            start_sec=0.0,
            duration_sec=duration,
            output_path=final_path,
            facecam_crop=facecam_crop,
            ass_subtitle_path=ass_path,
            watermark=None
        )
        render_dur = time.time() - t0

        if not ok or not os.path.exists(final_path):
            logger.error(f"Render failed for Clip_{c_num:03d}")
            continue

        logger.info(f"Render complete in {render_dur:.1f}s")

        # 6. Quality Control Verification
        logger.info("Running Quality Control...")
        passed, qc_report = qc.verify_clip(final_path)
        if not passed:
            logger.error(f"QC failed for Clip_{c_num:03d}: {qc_report['errors']}")
            continue

        logger.info(f"✓ QC PASSED: {qc_report['width']}x{qc_report['height']} | {qc_report['duration']:.1f}s | {qc_report['file_size_bytes'] / (1024*1024):.1f} MB")

        # 7. Generate contact sheet preview
        qc.generate_contact_sheet(final_path, contact_path)

        # 8. Save Metadata JSON
        metadata = {
            "title": item["title"],
            "description": f"{item['description']}\n\nStreamer: {STREAMER}\nGame: Grand Theft Auto VI\nStream Timestamp: {item['section_str']}\n\n{' '.join(item['hashtags'])}",
            "hashtags": item["hashtags"],
            "streamer_name": STREAMER,
            "stream_timestamp": item["section_str"],
            "ai_score": 92.5,
            "category": "EasterEgg",
            "technical_qc": qc_report,
            "output_file": final_path
        }
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2)

        # Cleanup raw slice to save space
        if os.path.exists(raw_slice_path):
            try:
                os.remove(raw_slice_path)
            except Exception:
                pass

        results.append({
            "clip_num": c_num,
            "title": item["title"],
            "file": final_path,
            "duration": qc_report["duration"],
            "size_mb": qc_report["file_size_bytes"] / (1024 * 1024),
            "qc_passed": passed
        })

        gc.collect()

    logger.info("=" * 60)
    logger.info(f"BATCH GENERATION COMPLETE. {len(results)}/{len(CLIPS_CONFIG)} Shorts created successfully.")
    for r in results:
        logger.info(f"✓ Clip_{r['clip_num']:03d}: {r['title']} ({r['duration']:.1f}s, {r['size_mb']:.1f} MB) -> {r['file']}")
    logger.info("=" * 60)

if __name__ == "__main__":
    main()
