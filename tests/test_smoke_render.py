"""Genuine local rendering + QC smoke test using sample_stream.mp4 (offline, no livestream download)."""

import json
import os
import shutil
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.quality_control import QualityControl
from app.subtitle_gen import SubtitleGenerator
from app.video_editor import VideoEditor


def _resolve_ffmpeg_tools():
    cfg_path = os.path.join(PROJECT_ROOT, "config", "settings.json")
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    if os.path.exists(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as fh:
            sys_cfg = json.load(fh).get("system", {})
        cfg_ffmpeg = sys_cfg.get("ffmpeg_path")
        cfg_ffprobe = sys_cfg.get("ffprobe_path")
        if cfg_ffmpeg and os.path.exists(cfg_ffmpeg):
            ffmpeg_path = cfg_ffmpeg
        if cfg_ffprobe and os.path.exists(cfg_ffprobe):
            ffprobe_path = cfg_ffprobe
    return ffmpeg_path, ffprobe_path


class TestLocalRenderSmoke(unittest.TestCase):
    def test_genuine_render_and_qc_on_sample_stream(self):
        sample_video = os.path.join(PROJECT_ROOT, "sample_stream.mp4")
        if not os.path.exists(sample_video):
            self.skipTest("sample_stream.mp4 not present")

        ffmpeg_path, ffprobe_path = _resolve_ffmpeg_tools()
        if not ffmpeg_path or not ffprobe_path:
            self.skipTest("ffmpeg/ffprobe executables not found")

        dummy_words = [
            {"word": "Smoke", "start": 0.2, "end": 0.8},
            {"word": "test", "start": 0.8, "end": 1.4},
            {"word": "render", "start": 1.4, "end": 2.0},
            {"word": "check!", "start": 2.0, "end": 2.8},
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            ass_path = os.path.join(tmpdir, "smoke.ass")
            out_mp4 = os.path.join(tmpdir, "smoke_clip.mp4")
            qc_jpg = os.path.join(tmpdir, "smoke_qc.jpg")

            sub_gen = SubtitleGenerator(pos_y=580)
            self.assertTrue(sub_gen.generate_ass(dummy_words, ass_path, clip_start_offset=0.0, watermark=None))

            editor = VideoEditor(ffmpeg_path=ffmpeg_path, ffprobe_path=ffprobe_path)
            rendered = editor.render_clip(
                source_video=sample_video,
                start_sec=0.0,
                duration_sec=6.0,
                output_path=out_mp4,
                facecam_crop=None,
                ass_subtitle_path=ass_path,
                watermark=None,
            )
            self.assertTrue(rendered, "VideoEditor.render_clip failed on sample_stream.mp4")

            qc = QualityControl(ffprobe_path=ffprobe_path, ffmpeg_path=ffmpeg_path)
            passed, report = qc.verify_clip(out_mp4)
            self.assertTrue(passed, f"QC failed: {report.get('errors')}")
            self.assertEqual(report["width"], 1080)
            self.assertEqual(report["height"], 1920)
            self.assertEqual(report["video_codec"], "h264")
            self.assertEqual(report["audio_codec"], "aac")
            self.assertGreaterEqual(report["duration"], 5.0)

            sheet_ok = qc.generate_contact_sheet(out_mp4, qc_jpg)
            self.assertTrue(sheet_ok)
            self.assertTrue(os.path.exists(qc_jpg))


if __name__ == "__main__":
    unittest.main()
