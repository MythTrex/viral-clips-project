"""Unit tests for VideoEditor filtergraph construction, Windows ASS escaping, and encoder fallback."""

import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.video_editor import VideoEditor


class TestVideoEditor(unittest.TestCase):
    def setUp(self):
        self.editor = VideoEditor(
            ffmpeg_path="ffmpeg",
            ffprobe_path="ffprobe",
            preferred_encoder="h264_amf",
            fallback_encoder="libx264",
        )

    def test_escape_ass_path_windows_drive_colon(self):
        escaped = self.editor._escape_ass_path(r"C:\clips\subtitles_001.ass")
        self.assertEqual(escaped, r"C\:/clips/subtitles_001.ass")

    def test_build_filtergraph_layout_a_with_facecam_and_ass(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ass_path = os.path.join(tmpdir, "test.ass")
            with open(ass_path, "w", encoding="utf-8") as fh:
                fh.write("[Script Info]\n")

            fg = self.editor._build_filtergraph(
                facecam_crop={"x": 10, "y": 20, "w": 400, "h": 300},
                ass_subtitle_path=ass_path,
                watermark=None,
            )

        self.assertIn("crop=400:300:10:20", fg)
        self.assertIn("scale=620:480", fg)
        self.assertIn("overlay=x=230:y=0[bg_with_face]", fg)
        self.assertIn("overlay=x=0:y=480[composite]", fg)
        self.assertIn("[composite]ass='", fg)
        self.assertIn("[v_out]", fg)

    def test_build_filtergraph_layout_b_centered_fallback_and_text_watermark(self):
        fg = self.editor._build_filtergraph(
            facecam_crop=None,
            ass_subtitle_path=None,
            watermark="@TestChannel",
        )
        self.assertIn("overlay=x=(W-w)/2:y=(H-h)/2[composite]", fg)
        self.assertIn("drawtext=text='@TestChannel'", fg)
        self.assertIn("[v_out]", fg)

    def test_build_filtergraph_layout_b_no_ass_no_watermark(self):
        fg = self.editor._build_filtergraph(facecam_crop=None, ass_subtitle_path=None, watermark=None)
        self.assertIn("[composite]null[v_out]", fg)

    def test_render_clip_falls_back_from_amf_to_libx264(self):
        calls = []

        def fake_run(cmd, stdout=None, stderr=None, timeout=None):
            calls.append(cmd)
            out_path = cmd[-1]
            if "h264_amf" in cmd:
                return SimpleNamespace(returncode=1, stderr=b"amf init failed")
            # Second call with libx264 succeeds and writes > 1000 bytes
            with open(out_path, "wb") as fh:
                fh.write(b"\x00" * 2048)
            return SimpleNamespace(returncode=0, stderr=b"")

        with tempfile.TemporaryDirectory() as tmpdir:
            out_mp4 = os.path.join(tmpdir, "out.mp4")
            with patch("app.video_editor.subprocess.run", side_effect=fake_run):
                ok = self.editor.render_clip("input.mp4", 0.0, 10.0, out_mp4)

        self.assertTrue(ok)
        self.assertEqual(len(calls), 2)
        self.assertIn("h264_amf", calls[0])
        self.assertIn("libx264", calls[1])

    def test_render_clip_returns_false_when_both_encoders_fail(self):
        fail_res = SimpleNamespace(returncode=1, stderr=b"encode error")
        with tempfile.TemporaryDirectory() as tmpdir:
            out_mp4 = os.path.join(tmpdir, "fail.mp4")
            with patch("app.video_editor.subprocess.run", return_value=fail_res):
                ok = self.editor.render_clip("input.mp4", 0.0, 10.0, out_mp4)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
