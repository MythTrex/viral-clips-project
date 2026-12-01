"""Unit tests for QualityControl FFprobe verification and contact sheet handling."""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.quality_control import QualityControl


class TestQualityControl(unittest.TestCase):
    def setUp(self):
        self.qc = QualityControl(ffprobe_path="ffprobe", ffmpeg_path="ffmpeg")

    def _valid_probe_payload(self, width=1080, height=1920, vcodec="h264", acodec="aac", duration="15.0", include_audio=True):
        streams = [{"codec_type": "video", "codec_name": vcodec, "width": width, "height": height}]
        if include_audio:
            streams.append({"codec_type": "audio", "codec_name": acodec})
        return {"streams": streams, "format": {"duration": duration}}

    def test_verify_clip_missing_file(self):
        passed, report = self.qc.verify_clip("does_not_exist_123.mp4")
        self.assertFalse(passed)
        self.assertIn("File does not exist.", report["errors"])

    def test_verify_clip_too_small_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tiny = os.path.join(tmpdir, "tiny.mp4")
            with open(tiny, "wb") as fh:
                fh.write(b"123")
            with patch.object(self.qc, "inspect_file", return_value=self._valid_probe_payload()):
                passed, report = self.qc.verify_clip(tiny)
        self.assertFalse(passed)
        self.assertTrue(any("too small" in e for e in report["errors"]))

    def test_verify_clip_passes_valid_stream_metadata(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            clip = os.path.join(tmpdir, "good.mp4")
            with open(clip, "wb") as fh:
                fh.write(b"\x00" * (60 * 1024))
            with patch.object(self.qc, "inspect_file", return_value=self._valid_probe_payload()):
                passed, report = self.qc.verify_clip(clip)
        self.assertTrue(passed)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["width"], 1080)
        self.assertEqual(report["height"], 1920)
        self.assertEqual(report["video_codec"], "h264")
        self.assertEqual(report["audio_codec"], "aac")

    def test_verify_clip_rejects_bad_resolution_codec_audio_and_duration(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            clip = os.path.join(tmpdir, "bad.mp4")
            with open(clip, "wb") as fh:
                fh.write(b"\x00" * (60 * 1024))
            bad_payload = self._valid_probe_payload(
                width=1280, height=720, vcodec="vp9", duration="3.0", include_audio=False
            )
            with patch.object(self.qc, "inspect_file", return_value=bad_payload):
                passed, report = self.qc.verify_clip(clip)
        self.assertFalse(passed)
        err_text = " | ".join(report["errors"])
        self.assertIn("Invalid video codec", err_text)
        self.assertIn("Invalid resolution", err_text)
        self.assertIn("Missing audio stream", err_text)
        self.assertIn("duration too short", err_text)

    def test_generate_contact_sheet_handles_missing_video(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ok = self.qc.generate_contact_sheet("missing.mp4", os.path.join(tmpdir, "qc.jpg"))
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
