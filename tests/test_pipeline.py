"""Unit tests for ClippingPipeline orchestration, windowing, and error handling (mocked)."""

import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.pipeline import ClippingPipeline


def _write_test_config(tmpdir: str) -> str:
    cfg = {
        "system": {
            "preferred_video_encoder": "h264_amf",
            "fallback_video_encoder": "libx264",
            "ffmpeg_path": "ffmpeg",
            "ffprobe_path": "ffprobe",
        },
        "video": {"target_width": 1080, "target_height": 1920},
        "subtitles": {
            "font_name": "Impact",
            "font_size": 70,
            "primary_color": "&H00FFFFFF&",
            "highlight_color": "&H0000E5FF&",
            "outline_color": "&H00000000&",
            "outline_width": 6,
            "shadow_depth": 3,
            "vertical_margin": 580,
            "words_per_group": 4,
        },
        "analysis": {
            "whisper_model": "tiny",
            "whisper_device": "cpu",
            "whisper_compute_type": "int8",
            "whisper_cpu_threads": 4,
            "visual_sample_fps": 1.0,
            "min_clip_duration_sec": 20,
            "max_clip_duration_sec": 60,
            "min_ai_score": 65.0,
            "weights": {
                "emotional_reaction": 20,
                "entertainment_value": 20,
                "surprising_moment": 15,
                "storytelling_context": 15,
                "audio_intensity": 10,
                "visual_interest": 10,
                "strong_hook": 10,
            },
        },
        "storage": {
            "min_free_disk_gb": 10.0,
            "recordings_dir": os.path.join(tmpdir, "recordings"),
            "processing_dir": os.path.join(tmpdir, "processing"),
            "output_dir": os.path.join(tmpdir, "output"),
            "metadata_dir": os.path.join(tmpdir, "metadata"),
            "reports_dir": os.path.join(tmpdir, "reports"),
            "logs_dir": os.path.join(tmpdir, "logs"),
        },
    }
    cfg_path = os.path.join(tmpdir, "settings.json")
    with open(cfg_path, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh)
    return cfg_path


class TestClippingPipelineErrorHandling(unittest.TestCase):
    def test_process_offline_video_missing_file_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pipeline = ClippingPipeline(config_path=_write_test_config(tmpdir))
            clips = pipeline.process_offline_video(os.path.join(tmpdir, "missing.mp4"))
        self.assertEqual(clips, [])

    def test_process_offline_video_invalid_duration_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            dummy_mp4 = os.path.join(tmpdir, "bad.mp4")
            with open(dummy_mp4, "wb") as fh:
                fh.write(b"not a video")
            pipeline = ClippingPipeline(config_path=_write_test_config(tmpdir))
            with patch.object(pipeline.qc, "inspect_file", return_value={}):
                clips = pipeline.process_offline_video(dummy_mp4)
        self.assertEqual(clips, [])

    def test_process_offline_video_sliding_windows_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            dummy_mp4 = os.path.join(tmpdir, "sample.mp4")
            with open(dummy_mp4, "wb") as fh:
                fh.write(b"\x00")
            pipeline = ClippingPipeline(config_path=_write_test_config(tmpdir))

            windows_seen = []

            def fake_window(video_path, start_sec, duration_sec, streamer_name, min_score=75.0):
                windows_seen.append((start_sec, duration_sec))
                return None

            with patch.object(pipeline.qc, "inspect_file", return_value={"format": {"duration": "55.0"}}), \
                 patch.object(pipeline, "_process_segment_window", side_effect=fake_window):
                clips = pipeline.process_offline_video(dummy_mp4, segment_duration=30.0, overlap_sec=5.0)

        self.assertEqual(clips, [])
        # 0..30 (len 30), 25..55 (len 30); next start 50 has len 5 < min_clip_duration (20) -> stops
        self.assertEqual(windows_seen, [(0.0, 30.0), (25.0, 30.0)])

    def test_process_segment_window_rejects_low_score_and_cleans_temp_slice(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            os.makedirs(os.path.join(tmpdir, "processing"), exist_ok=True)
            dummy_mp4 = os.path.join(tmpdir, "src.mp4")
            with open(dummy_mp4, "wb") as fh:
                fh.write(b"\x00")
            pipeline = ClippingPipeline(config_path=_write_test_config(tmpdir))

            def fake_slice_run(cmd, stdout=None, stderr=None):
                with open(cmd[-1], "wb") as fh:
                    fh.write(b"slice")
                return SimpleNamespace(returncode=0)

            with patch("app.pipeline.subprocess.run", side_effect=fake_slice_run), \
                 patch.object(pipeline.audio_analyzer, "extract_pcm_audio", return_value=np.zeros(100, dtype=np.float32)), \
                 patch.object(pipeline.audio_analyzer, "analyze_audio", return_value={"energy_spike_ratio": 1.0, "silence_ratio": 1.0, "intensity_score": 0.0}), \
                 patch.object(pipeline.transcriber, "transcribe_audio", return_value={"text": "", "words": [], "sentences": [], "hook_detected": False, "hook_score": 0.0}), \
                 patch.object(pipeline.visual_analyzer, "analyze_video_segment", return_value={"facecam_detected": False, "facecam_crop": None, "scene_cuts": 0, "visual_activity_score": 2.0}):
                out = pipeline._process_segment_window(dummy_mp4, 0.0, 30.0, "Tester", min_score=75.0)

            self.assertIsNone(out)
            self.assertFalse(os.path.exists(os.path.join(tmpdir, "processing", "temp_slice_0_30.mp4")))

    def test_process_segment_window_returns_none_on_render_or_qc_failure(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            os.makedirs(os.path.join(tmpdir, "processing"), exist_ok=True)
            dummy_mp4 = os.path.join(tmpdir, "src.mp4")
            with open(dummy_mp4, "wb") as fh:
                fh.write(b"\x00")
            pipeline = ClippingPipeline(config_path=_write_test_config(tmpdir))

            with patch("app.pipeline.subprocess.run", return_value=SimpleNamespace(returncode=0)), \
                 patch.object(pipeline.audio_analyzer, "extract_pcm_audio", return_value=np.zeros(100, dtype=np.float32)), \
                 patch.object(pipeline.audio_analyzer, "analyze_audio", return_value={"energy_spike_ratio": 3.0, "silence_ratio": 0.1, "intensity_score": 8.0}), \
                 patch.object(pipeline.transcriber, "transcribe_audio", return_value={"text": "Wait what!", "words": [{"word": "Wait", "start": 0.2, "end": 0.6}], "sentences": [{"text": "Wait what!"}], "hook_detected": True, "hook_score": 10.0}), \
                 patch.object(pipeline.visual_analyzer, "analyze_video_segment", return_value={"facecam_detected": False, "facecam_crop": None, "scene_cuts": 2, "visual_activity_score": 8.0}), \
                 patch.object(pipeline.moment_detector, "score_candidate", return_value={"total_score": 88.0, "category": "Exceptional Candidate", "is_approved": True, "breakdown": {}, "explanation": "mock"}), \
                 patch.object(pipeline.video_editor, "render_clip", return_value=True), \
                 patch.object(pipeline.qc, "verify_clip", return_value=(False, {"errors": ["mock qc error"]})):
                out = pipeline._process_segment_window(dummy_mp4, 0.0, 30.0, "Tester", min_score=65.0)

            self.assertIsNone(out)

    def test_run_live_aborts_on_metadata_failure_without_network(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pipeline = ClippingPipeline(config_path=_write_test_config(tmpdir))
            with patch.object(pipeline.capture, "get_stream_metadata", return_value=(False, {"error": "offline"})), \
                 patch.object(pipeline.capture, "start_rolling_capture") as mock_cap:
                pipeline.run_live("https://www.youtube.com/watch?v=offline")
            mock_cap.assert_not_called()

    def test_run_live_aborts_on_low_disk_space(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pipeline = ClippingPipeline(config_path=_write_test_config(tmpdir))
            meta = {"streamer_name": "Tester", "title": "Test", "platform": "YouTube"}
            low_disk = (100 * 1024**3, 98 * 1024**3, 2 * 1024**3)
            with patch.object(pipeline.capture, "get_stream_metadata", return_value=(True, meta)), \
                 patch("app.pipeline.shutil.disk_usage", return_value=low_disk), \
                 patch.object(pipeline.capture, "start_rolling_capture") as mock_cap:
                pipeline.run_live("https://www.youtube.com/watch?v=lowdisk")
            mock_cap.assert_not_called()


if __name__ == "__main__":
    unittest.main()
