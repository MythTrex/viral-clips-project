"""Unit tests for AudioAnalyzer, SpeechTranscriber, VisualAnalyzer, and StreamCapture (offline/mocked)."""

import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.audio_analyzer import AudioAnalyzer
from app.capture import StreamCapture
from app.transcriber import SpeechTranscriber
from app.visual_analyzer import VisualAnalyzer


class TestAudioAnalyzer(unittest.TestCase):
    def setUp(self):
        self.analyzer = AudioAnalyzer(ffmpeg_path="ffmpeg")

    def test_analyze_empty_audio_returns_silence_defaults(self):
        result = self.analyzer.analyze_audio(np.array([], dtype=np.float32))
        self.assertEqual(result["mean_energy"], 0.0)
        self.assertEqual(result["peak_energy"], 0.0)
        self.assertEqual(result["silence_ratio"], 1.0)
        self.assertEqual(result["intensity_score"], 0.0)
        self.assertEqual(result["peak_timestamps"], [])

    def test_analyze_audio_detects_energy_spike_and_peaks(self):
        sr = 16000
        # 3 seconds: quiet baseline with a loud 0.5s spike at t=1.5s
        t = np.linspace(0, 3.0, sr * 3, endpoint=False, dtype=np.float32)
        audio = 0.02 * np.sin(2 * np.pi * 220 * t)
        audio[int(1.5 * sr):int(2.0 * sr)] = 0.8 * np.sin(2 * np.pi * 440 * t[int(1.5 * sr):int(2.0 * sr)])

        result = self.analyzer.analyze_audio(audio, sample_rate=sr)
        self.assertGreater(result["energy_spike_ratio"], 2.0)
        self.assertGreater(len(result["peak_timestamps"]), 0)
        self.assertGreaterEqual(result["intensity_score"], 0.0)
        self.assertLessEqual(result["intensity_score"], 10.0)

    def test_extract_pcm_audio_handles_ffmpeg_failure(self):
        mock_proc = MagicMock()
        mock_proc.communicate.return_value = (b"", b"mock error")
        mock_proc.returncode = 1
        with patch("app.audio_analyzer.subprocess.Popen", return_value=mock_proc):
            audio = self.analyzer.extract_pcm_audio("missing.mp4")
        self.assertEqual(len(audio), 0)


class TestSpeechTranscriber(unittest.TestCase):
    def test_empty_audio_skips_model_load(self):
        transcriber = SpeechTranscriber()
        with patch.object(transcriber, "_get_model") as mock_get_model:
            result = transcriber.transcribe_audio(np.array([], dtype=np.float32))
        mock_get_model.assert_not_called()
        self.assertEqual(result["text"], "")
        self.assertEqual(result["words"], [])
        self.assertFalse(result["hook_detected"])

    def test_transcribe_groups_sentences_and_detects_hook(self):
        transcriber = SpeechTranscriber()
        fake_words = [
            SimpleNamespace(word=" Wait", start=0.2, end=0.5, probability=0.95),
            SimpleNamespace(word=" what!", start=0.5, end=0.9, probability=0.92),
            SimpleNamespace(word=" That", start=1.2, end=1.5, probability=0.90),
            SimpleNamespace(word=" worked.", start=1.5, end=2.0, probability=0.91),
        ]
        fake_segment = SimpleNamespace(text="Wait what! That worked.", words=fake_words)
        fake_info = SimpleNamespace(language="en")
        mock_model = MagicMock()
        mock_model.transcribe.return_value = ([fake_segment], fake_info)

        with patch.object(transcriber, "_get_model", return_value=mock_model):
            result = transcriber.transcribe_audio(np.ones(16000, dtype=np.float32))

        self.assertEqual(result["language"], "en")
        self.assertEqual(len(result["words"]), 4)
        self.assertEqual(len(result["sentences"]), 2)
        self.assertTrue(result["hook_detected"])
        self.assertEqual(result["hook_score"], 10.0)

    def test_transcribe_mild_hook_for_immediate_speech_without_keyword(self):
        transcriber = SpeechTranscriber()
        fake_words = [
            SimpleNamespace(word=" Hello", start=0.3, end=0.7, probability=0.95),
            SimpleNamespace(word=" everyone.", start=0.7, end=1.2, probability=0.95),
        ]
        fake_segment = SimpleNamespace(text="Hello everyone.", words=fake_words)
        mock_model = MagicMock()
        mock_model.transcribe.return_value = ([fake_segment], SimpleNamespace(language="en"))

        with patch.object(transcriber, "_get_model", return_value=mock_model):
            result = transcriber.transcribe_audio(np.ones(16000, dtype=np.float32))

        self.assertFalse(result["hook_detected"])
        self.assertEqual(result["hook_score"], 6.0)


class TestVisualAnalyzer(unittest.TestCase):
    def test_missing_video_returns_safe_defaults(self):
        analyzer = VisualAnalyzer(sample_fps=1.0)
        result = analyzer.analyze_video_segment("nonexistent_video_file.mp4")
        self.assertFalse(result["facecam_detected"])
        self.assertIsNone(result["facecam_crop"])
        self.assertEqual(result["scene_cuts"], 0)
        self.assertEqual(result["visual_activity_score"], 5.0)


class TestStreamCaptureOffline(unittest.TestCase):
    def test_detect_platform(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            cap = StreamCapture(recordings_dir=tmpdir)
            self.assertEqual(cap.detect_platform("https://www.youtube.com/watch?v=abc"), "YouTube")
            self.assertEqual(cap.detect_platform("https://youtu.be/abc"), "YouTube")
            self.assertEqual(cap.detect_platform("https://www.twitch.tv/streamer"), "Twitch")
            self.assertEqual(cap.detect_platform("https://example.com/stream"), "Unknown")

    def test_get_stream_metadata_mocked_success_and_sanitization(self):
        import json
        import tempfile
        payload = {
            "uploader": "Test/Streamer:Live!",
            "title": "Live Stream Title",
            "is_live": True,
            "duration": None,
            "width": 1920,
            "height": 1080,
            "fps": 60,
        }
        mock_res = SimpleNamespace(
            returncode=0,
            stdout=json.dumps(payload).encode("utf-8"),
            stderr=b"",
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            cap = StreamCapture(recordings_dir=tmpdir)
            with patch("app.capture.subprocess.run", return_value=mock_res):
                ok, meta = cap.get_stream_metadata("https://www.youtube.com/watch?v=123")
        self.assertTrue(ok)
        self.assertEqual(meta["platform"], "YouTube")
        self.assertEqual(meta["streamer_name"], "Test_Streamer_Live")
        self.assertTrue(meta["is_live"])

    def test_get_stream_metadata_mocked_failure(self):
        import tempfile
        mock_res = SimpleNamespace(returncode=1, stdout=b"", stderr=b"ERROR: offline")
        with tempfile.TemporaryDirectory() as tmpdir:
            cap = StreamCapture(recordings_dir=tmpdir)
            with patch("app.capture.subprocess.run", return_value=mock_res):
                ok, meta = cap.get_stream_metadata("https://www.twitch.tv/offline")
        self.assertFalse(ok)
        self.assertIn("offline", meta["error"])


if __name__ == "__main__":
    unittest.main()
