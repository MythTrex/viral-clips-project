"""Offline end-to-end integration test using local sample_stream.mp4 (no livestream download)."""

import argparse
import json
import os
import shutil
import sys

import psutil

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.audio_analyzer import AudioAnalyzer
from app.moment_detector import MomentDetector
from app.quality_control import QualityControl
from app.subtitle_gen import SubtitleGenerator
from app.transcriber import SpeechTranscriber
from app.video_editor import VideoEditor
from app.visual_analyzer import VisualAnalyzer


def resolve_ffmpeg_binaries(config: dict) -> tuple[str, str]:
    sys_cfg = config.get("system", {})
    local_ffmpeg_dir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "ffmpeg")

    ffmpeg = sys_cfg.get("ffmpeg_path")
    if not ffmpeg or not os.path.exists(ffmpeg):
        ffmpeg = shutil.which("ffmpeg") or os.path.join(local_ffmpeg_dir, "ffmpeg.exe")

    ffprobe = sys_cfg.get("ffprobe_path")
    if not ffprobe or not os.path.exists(ffprobe):
        ffprobe = shutil.which("ffprobe") or os.path.join(local_ffmpeg_dir, "ffprobe.exe")

    return ffmpeg, ffprobe


def run_e2e(video_path: str, output_dir: str, duration_sec: float = 8.0) -> bool:
    if not os.path.exists(video_path):
        print(f"ERROR: Sample video not found: {video_path}")
        return False

    cfg_path = os.path.join(BASE_DIR, "config", "settings.json")
    config = {}
    if os.path.exists(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as fh:
            config = json.load(fh)

    ffmpeg, ffprobe = resolve_ffmpeg_binaries(config)
    os.makedirs(output_dir, exist_ok=True)

    proc = psutil.Process(os.getpid())
    ram_start = proc.memory_info().rss / (1024 * 1024)
    print(f"E2E source: {video_path}")
    print(f"RAM start: {ram_start:.1f} MB RSS")

    aa = AudioAnalyzer(ffmpeg_path=ffmpeg)
    audio = aa.extract_pcm_audio(video_path)
    audio_metrics = aa.analyze_audio(audio)
    print(f"Audio extracted: {len(audio)} samples | intensity={audio_metrics['intensity_score']}")

    analysis_cfg = config.get("analysis", {})
    st = SpeechTranscriber(
        model_size=analysis_cfg.get("whisper_model", "tiny"),
        device=analysis_cfg.get("whisper_device", "cpu"),
        compute_type=analysis_cfg.get("whisper_compute_type", "int8"),
        cpu_threads=analysis_cfg.get("whisper_cpu_threads", 4),
    )
    transcript = st.transcribe_audio(audio)
    print(f"Transcript: {transcript['text']!r}")
    print(f"Words count: {len(transcript['words'])}")

    va = VisualAnalyzer(sample_fps=analysis_cfg.get("visual_sample_fps", 1.0))
    v_metrics = va.analyze_video_segment(video_path)
    print(f"Facecam crop: {v_metrics['facecam_crop']} | cuts={v_metrics['scene_cuts']}")

    md = MomentDetector(config=config)
    eval_result = md.score_candidate(audio_metrics, transcript, v_metrics, duration_sec)
    print(f"AI score: {eval_result['total_score']}/100 [{eval_result['category']}]")

    sub_cfg = config.get("subtitles", {})
    sg = SubtitleGenerator(pos_y=sub_cfg.get("vertical_margin", 580))
    ass_path = os.path.join(output_dir, "e2e_sub.ass")
    sg.generate_ass(transcript["words"], ass_path, clip_start_offset=0.0, watermark=None)

    ve = VideoEditor(ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
    test_out = os.path.join(output_dir, "e2e_render_out.mp4")
    ok = ve.render_clip(
        video_path,
        start_sec=0.0,
        duration_sec=duration_sec,
        output_path=test_out,
        facecam_crop=v_metrics["facecam_crop"],
        ass_subtitle_path=ass_path,
        watermark=None,
    )
    print(f"Render success: {ok}")
    if not ok:
        return False

    qc = QualityControl(ffprobe_path=ffprobe, ffmpeg_path=ffmpeg)
    passed, report = qc.verify_clip(test_out)
    qc_sheet = os.path.join(output_dir, "e2e_qc.jpg")
    qc.generate_contact_sheet(test_out, qc_sheet)

    ram_end = proc.memory_info().rss / (1024 * 1024)
    print(f"QC passed: {passed}")
    print(f"QC details: {report}")
    print(f"RAM end: {ram_end:.1f} MB RSS")
    return passed


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline E2E pipeline integration test")
    parser.add_argument(
        "--video",
        default=os.path.join(BASE_DIR, "sample_stream.mp4"),
        help="Local sample video path (defaults to sample_stream.mp4)",
    )
    parser.add_argument(
        "--output-dir",
        default=os.path.join(BASE_DIR, "processing", "e2e_test"),
        help="Local output directory for test artifacts",
    )
    parser.add_argument("--duration", type=float, default=8.0, help="Clip duration in seconds")
    args = parser.parse_args()
    return 0 if run_e2e(args.video, args.output_dir, duration_sec=args.duration) else 1


if __name__ == "__main__":
    sys.exit(main())
