"""Unit tests for SubtitleGenerator timestamp formatting, grouping, and ASS output."""

import os
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.subtitle_gen import SubtitleGenerator


class TestSubtitleGenerator(unittest.TestCase):
    def setUp(self):
        self.gen = SubtitleGenerator(pos_y=580, words_per_group=4)

    def test_format_ass_time(self):
        self.assertEqual(self.gen._format_ass_time(0.0), "0:00:00.00")
        self.assertEqual(self.gen._format_ass_time(65.25), "0:01:05.25")
        self.assertEqual(self.gen._format_ass_time(3661.996), "1:01:01.99")

    def test_generate_ass_groups_words_shifts_offset_and_applies_pop(self):
        words = [
            {"word": "Wait", "start": 2.0, "end": 2.4},
            {"word": "what!", "start": 2.4, "end": 2.9},
            {"word": "One", "start": 3.0, "end": 3.3},
            {"word": "two", "start": 3.3, "end": 3.6},
            {"word": "three", "start": 3.6, "end": 3.9},
            {"word": "four", "start": 3.9, "end": 4.2},
            {"word": "five", "start": 4.2, "end": 4.5},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            ass_path = os.path.join(tmpdir, "sub.ass")
            ok = self.gen.generate_ass(words, ass_path, clip_start_offset=2.0, watermark=None)
            self.assertTrue(ok)
            self.assertTrue(os.path.exists(ass_path))
            with open(ass_path, "r", encoding="utf-8") as fh:
                content = fh.read()

        self.assertIn("[Script Info]", content)
        self.assertIn("PlayResX: 1080", content)
        self.assertIn("PlayResY: 1920", content)
        self.assertNotIn(",Watermark,", content)

        dialogue_lines = [ln for ln in content.splitlines() if ln.startswith("Dialogue: 0,")]
        # 7 words -> 7 active-word Dialogue events
        self.assertEqual(len(dialogue_lines), 7)
        # First word shifted by 2.0s starts at 0:00:00.00
        self.assertIn("0:00:00.00,0:00:00.40", dialogue_lines[0])
        self.assertIn(r"\pos(540,580)", dialogue_lines[0])
        self.assertIn(r"\fscx115\fscy115", dialogue_lines[0])
        # Punctuation on "what!" splits group 1 to ["WAIT", "WHAT!"]
        self.assertIn("WAIT", dialogue_lines[0])
        self.assertIn("WHAT!", dialogue_lines[0])
        self.assertNotIn("ONE", dialogue_lines[0])

    def test_generate_ass_empty_words_and_text_watermark(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ass_path = os.path.join(tmpdir, "empty.ass")
            ok = self.gen.generate_ass([], ass_path, watermark="@MyChannel")
            self.assertTrue(ok)
            with open(ass_path, "r", encoding="utf-8") as fh:
                content = fh.read()
        self.assertIn(",Watermark,", content)
        self.assertIn("@MyChannel", content)

    def test_generate_ass_clamps_negative_offset_timestamps(self):
        words = [{"word": "Early", "start": 0.2, "end": 0.4}]
        with tempfile.TemporaryDirectory() as tmpdir:
            ass_path = os.path.join(tmpdir, "clamped.ass")
            ok = self.gen.generate_ass(words, ass_path, clip_start_offset=5.0)
            self.assertTrue(ok)
            with open(ass_path, "r", encoding="utf-8") as fh:
                content = fh.read()
        self.assertIn("Dialogue: 0,0:00:00.00,0:00:00.05", content)


if __name__ == "__main__":
    unittest.main()
