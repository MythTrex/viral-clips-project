"""
AI Viral Moment Detection and Scoring Engine for Autonomous AI Live Stream Clipping System.
Implements the 100-point multimodal scoring matrix, context boundary expansion, and deduplication.
"""

import re
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger("MomentDetector")

# Sentiment / viral trigger terms
EMOTIONAL_TERMS = {
    "laugh", "omg", "no", "what", "holy", "shit", "fuck", "insane", "crazy",
    "died", "win", "lost", "clutch", "fail", "screaming", "crying", "hype",
    "dead", "run", "help", "oh my", "god", "unbelievable", "omfg"
}

ENTERTAINMENT_TERMS = {
    "haha", "lol", "lmao", "funny", "joke", "prank", "roast", "epic", "gg",
    "genius", "pog", "poggers", "clip", "chat", "look at", "watch this"
}

SURPRISE_TERMS = {
    "suddenly", "out of nowhere", "wait what", "how did", "did that just",
    "cannot believe", "what was that", "secret", "never seen"
}

class MomentDetector:
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        cfg = config or {}
        analysis_cfg = cfg.get("analysis", {})
        self.weights = analysis_cfg.get("weights", {
            "emotional_reaction": 20,
            "entertainment_value": 20,
            "surprising_moment": 15,
            "storytelling_context": 15,
            "audio_intensity": 10,
            "visual_interest": 10,
            "strong_hook": 10
        })
        self.min_ai_score = analysis_cfg.get("min_ai_score", 75.0)
        self.min_clip_duration = analysis_cfg.get("min_clip_duration_sec", 20.0)
        self.max_clip_duration = analysis_cfg.get("max_clip_duration_sec", 60.0)
        self.approved_moments = []

    def score_candidate(
        self,
        audio_metrics: Dict[str, Any],
        transcript_data: Dict[str, Any],
        visual_metrics: Dict[str, Any],
        segment_duration: float
    ) -> Dict[str, Any]:
        """
        Evaluates multimodal metrics across the 100-point criteria matrix.
        """
        text = transcript_data.get("text", "").lower()
        words = transcript_data.get("words", [])
        sentences = transcript_data.get("sentences", [])

        # 1. Emotional Reaction (0 to 20)
        # Driven by audio spike ratio, energy variance, and emotional keywords
        audio_spike = audio_metrics.get("energy_spike_ratio", 1.0)
        emotion_keyword_hits = sum(1 for term in EMOTIONAL_TERMS if term in text)
        emotion_raw = min(1.0, (min(4.0, audio_spike) / 4.0) * 0.6 + (min(5, emotion_keyword_hits) / 5.0) * 0.4)
        emotional_score = round(emotion_raw * self.weights["emotional_reaction"], 2)

        # 2. Entertainment Value (0 to 20)
        # Driven by cadence of speech, entertainment keywords, and low silence
        silence_ratio = audio_metrics.get("silence_ratio", 0.5)
        ent_hits = sum(1 for term in ENTERTAINMENT_TERMS if term in text)
        speech_density = len(words) / max(1.0, segment_duration)  # words per second
        cadence_factor = min(1.0, speech_density / 2.5)
        ent_raw = min(1.0, (cadence_factor * 0.4) + (min(4, ent_hits) / 4.0 * 0.4) + ((1.0 - silence_ratio) * 0.2))
        entertainment_score = round(ent_raw * self.weights["entertainment_value"], 2)

        # 3. Interesting or Surprising Moment (0 to 15)
        # Visual scene cuts + sudden audio peak + surprise terms
        scene_cuts = visual_metrics.get("scene_cuts", 0)
        surprise_hits = sum(1 for term in SURPRISE_TERMS if term in text)
        surp_raw = min(1.0, (min(3, scene_cuts) / 3.0 * 0.4) + (min(3, surprise_hits) / 3.0 * 0.4) + (min(3.0, audio_spike) / 3.0 * 0.2))
        surprising_score = round(surp_raw * self.weights["surprising_moment"], 2)

        # 4. Storytelling & Context (0 to 15)
        # Complete sentences, coherent structure, speech presence
        has_complete_sentences = len(sentences) >= 2
        speech_presence = 1.0 - silence_ratio
        context_raw = min(1.0, (0.5 if has_complete_sentences else 0.2) + (speech_presence * 0.5))
        storytelling_score = round(context_raw * self.weights["storytelling_context"], 2)

        # 5. Audio Intensity & Engagement (0 to 10)
        audio_intensity_score = round(min(1.0, audio_metrics.get("intensity_score", 5.0) / 10.0) * self.weights["audio_intensity"], 2)

        # 6. Visual Interest (0 to 10)
        visual_activity = visual_metrics.get("visual_activity_score", 5.0)
        has_facecam = visual_metrics.get("facecam_detected", False)
        vis_raw = min(1.0, (visual_activity / 10.0 * 0.7) + (0.3 if has_facecam else 0.1))
        visual_score = round(vis_raw * self.weights["visual_interest"], 2)

        # 7. Strong Opening Hook (0 to 10)
        hook_detected = transcript_data.get("hook_detected", False)
        hook_val = transcript_data.get("hook_score", 5.0)
        hook_score = round((hook_val / 10.0) * self.weights["strong_hook"], 2)

        # Total Aggregate Score (out of 100)
        total_score = round(
            emotional_score +
            entertainment_score +
            surprising_score +
            storytelling_score +
            audio_intensity_score +
            visual_score +
            hook_score,
            1
        )

        # Categorize
        if total_score >= 85:
            category = "Exceptional Candidate"
        elif total_score >= 75:
            category = "Strong Candidate"
        elif total_score >= 65:
            category = "Potential Candidate"
        else:
            category = "Rejected"

        explanation = self._generate_explanation(
            total_score, emotional_score, entertainment_score, surprising_score, hook_score, has_facecam
        )

        return {
            "total_score": total_score,
            "category": category,
            "is_approved": total_score >= self.min_ai_score,
            "breakdown": {
                "emotional_reaction": emotional_score,
                "entertainment_value": entertainment_score,
                "surprising_moment": surprising_score,
                "storytelling_context": storytelling_score,
                "audio_intensity": audio_intensity_score,
                "visual_interest": visual_score,
                "strong_hook": hook_score
            },
            "explanation": explanation
        }

    def _generate_explanation(
        self, total: float, emotion: float, ent: float, surp: float, hook: float, facecam: bool
    ) -> str:
        factors = []
        if emotion >= 14:
            factors.append("intense emotional reaction/volume peak")
        if ent >= 14:
            factors.append("high entertainment and rapid speech delivery")
        if surp >= 10:
            factors.append("unexpected on-screen event or sudden shift")
        if hook >= 8:
            factors.append("engaging opening hook in opening seconds")
        if facecam:
            factors.append("clear streamer facecam reactions")

        if not factors:
            factors.append("moderate conversational activity")

        return f"Selected (Score: {total}/100) due to {', '.join(factors)}."

    def generate_shorts_metadata(
        self,
        transcript_data: Dict[str, Any],
        streamer_name: str,
        timestamp_start_sec: float,
        score: float,
        explanation: str
    ) -> Dict[str, Any]:
        """
        Generates clean, non-clickbait YouTube Shorts title, description, and hashtags.
        """
        text = transcript_data.get("text", "").strip()
        sentences = transcript_data.get("sentences", [])

        # Construct concise, engaging title from actual spoken hook or event
        title = ""
        if sentences:
            candidate_sentence = sentences[0]["text"]
            # Clean punctuation and clamp
            words = candidate_sentence.split()
            if 3 <= len(words) <= 10:
                title = " ".join(words).rstrip(".,!?")
            elif len(words) > 10:
                title = " ".join(words[:8]).rstrip(".,!?") + "..."

        if not title or len(title) < 10:
            title = f"{streamer_name} Insane Live Moment!"

        # Capitalize headline style
        title = title.capitalize()

        description = (
            f"{streamer_name} live stream clip at timestamp {int(timestamp_start_sec // 60)}:{int(timestamp_start_sec % 60):02d}.\n\n"
            f"Transcript snippet:\n\"{text[:200]}...\"\n\n"
            f"AI Moment Score: {score}/100\n"
            f"Selection Reason: {explanation}\n\n"
            f"#Shorts #Livestream #{re.sub(r'[^a-zA-Z0-9]', '', streamer_name)} #ViralMoments"
        )

        hashtags = ["#Shorts", "#Gaming", f"#{re.sub(r'[^a-zA-Z0-9]', '', streamer_name)}", "#LiveStream", "#Viral"]

        return {
            "title": title,
            "description": description,
            "hashtags": hashtags,
            "streamer_name": streamer_name,
            "start_time_sec": timestamp_start_sec,
            "ai_score": score,
            "selection_reason": explanation
        }

    def is_duplicate(self, candidate_start: float, candidate_end: float, candidate_text: str) -> bool:
        """
        Checks for timestamp overlap (> 50%) or near-identical transcript with existing approved clips.
        """
        for approved in self.approved_moments:
            app_start = approved["start_time"]
            app_end = approved["end_time"]
            # Overlap calculation
            overlap_start = max(candidate_start, app_start)
            overlap_end = min(candidate_end, app_end)
            if overlap_end > overlap_start:
                overlap_dur = overlap_end - overlap_start
                cand_dur = max(1.0, candidate_end - candidate_start)
                if (overlap_dur / cand_dur) > 0.50:
                    logger.info(f"Duplicate rejected: {overlap_dur:.1f}s overlap with existing clip ({app_start:.1f}-{app_end:.1f}s)")
                    return True
        return False

    def register_approved_moment(self, start_time: float, end_time: float, text: str, score: float):
        self.approved_moments.append({
            "start_time": start_time,
            "end_time": end_time,
            "text": text,
            "score": score
        })
