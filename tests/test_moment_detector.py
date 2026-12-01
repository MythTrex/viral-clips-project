"""Unit tests for MomentDetector scoring, metadata generation, and deduplication."""

import os
import sys
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.moment_detector import MomentDetector


class TestMomentDetector(unittest.TestCase):
    def setUp(self):
        self.detector = MomentDetector({
            "analysis": {
                "min_ai_score": 65.0,
                "min_clip_duration_sec": 20.0,
                "max_clip_duration_sec": 60.0,
            }
        })

    def test_high_energy_candidate_scores_high_and_approves(self):
        audio_metrics = {
            "energy_spike_ratio": 4.5,
            "silence_ratio": 0.05,
            "intensity_score": 9.5,
        }
        transcript_data = {
            "text": "Oh my god wait what! Look at that insane clutch win haha chat!",
            "words": [{"word": f"w{i}", "start": i * 0.3, "end": i * 0.3 + 0.2} for i in range(80)],
            "sentences": [
                {"text": "Oh my god wait what!"},
                {"text": "Look at that insane clutch win haha chat!"},
            ],
            "hook_detected": True,
            "hook_score": 10.0,
        }
        visual_metrics = {
            "scene_cuts": 4,
            "visual_activity_score": 9.0,
            "facecam_detected": True,
        }

        result = self.detector.score_candidate(audio_metrics, transcript_data, visual_metrics, 30.0)
        self.assertTrue(result["is_approved"])
        self.assertGreaterEqual(result["total_score"], 85.0)
        self.assertEqual(result["category"], "Exceptional Candidate")
        breakdown_sum = round(sum(result["breakdown"].values()), 1)
        self.assertAlmostEqual(result["total_score"], breakdown_sum, places=1)

    def test_quiet_uneventful_candidate_is_rejected(self):
        audio_metrics = {
            "energy_spike_ratio": 1.0,
            "silence_ratio": 0.9,
            "intensity_score": 1.0,
        }
        transcript_data = {
            "text": "Okay.",
            "words": [{"word": "Okay.", "start": 5.0, "end": 5.5}],
            "sentences": [{"text": "Okay."}],
            "hook_detected": False,
            "hook_score": 0.0,
        }
        visual_metrics = {
            "scene_cuts": 0,
            "visual_activity_score": 2.0,
            "facecam_detected": False,
        }

        result = self.detector.score_candidate(audio_metrics, transcript_data, visual_metrics, 30.0)
        self.assertFalse(result["is_approved"])
        self.assertLess(result["total_score"], 65.0)
        self.assertEqual(result["category"], "Rejected")

    def test_duplicate_detection_overlap_threshold(self):
        self.detector.register_approved_moment(100.0, 130.0, "clip one", 82.0)

        # 20s overlap out of 30s candidate = 66.7% (> 50% -> duplicate)
        self.assertTrue(self.detector.is_duplicate(110.0, 140.0, "clip overlap"))

        # Exactly 50% overlap (15s / 30s) is not > 0.50 -> allowed
        self.assertFalse(self.detector.is_duplicate(115.0, 145.0, "half overlap"))

        # Disjoint window -> allowed
        self.assertFalse(self.detector.is_duplicate(135.0, 165.0, "disjoint"))

    def test_generate_shorts_metadata_formats_title_and_hashtags(self):
        transcript_data = {
            "text": "Wait what just happened on screen right there bro that was wild",
            "sentences": [{"text": "Wait what just happened on screen right there bro that was wild!"}],
        }
        meta = self.detector.generate_shorts_metadata(
            transcript_data=transcript_data,
            streamer_name="IShow_Speed!",
            timestamp_start_sec=125.0,
            score=88.5,
            explanation="High intensity",
        )
        self.assertTrue(meta["title"].endswith("..."))
        self.assertIn("2:05", meta["description"])
        self.assertIn("#IShowSpeed", meta["hashtags"])
        self.assertEqual(meta["ai_score"], 88.5)

    def test_generate_shorts_metadata_fallback_title_when_empty(self):
        meta = self.detector.generate_shorts_metadata(
            transcript_data={"text": "", "sentences": []},
            streamer_name="TestStreamer",
            timestamp_start_sec=0.0,
            score=70.0,
            explanation="Moderate activity",
        )
        self.assertIn("Teststreamer", meta["title"])
        self.assertIn("insane live moment!", meta["title"].lower())


if __name__ == "__main__":
    unittest.main()
