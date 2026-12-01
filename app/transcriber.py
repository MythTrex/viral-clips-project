"""
Speech Transcriber for Autonomous AI Live Stream Clipping System.
Uses faster-whisper with word-level timestamps, VAD, and memory-conscious INT8 CPU inference.
"""

import os
import gc
import logging
from typing import List, Dict, Any, Optional
import numpy as np

logger = logging.getLogger("Transcriber")

HOOK_KEYWORDS = {
    "wait", "what", "no way", "oh my god", "omg", "holy", "look", "listen",
    "bro", "dude", "insane", "unbelievable", "secret", "never", "watch this",
    "how", "why", "stop", "check this", "did you see", "actually", "literally"
}

class SpeechTranscriber:
    def __init__(
        self,
        model_size: str = "tiny",
        device: str = "cpu",
        compute_type: str = "int8",
        cpu_threads: int = 4,
        models_dir: Optional[str] = None
    ):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.cpu_threads = cpu_threads
        self.models_dir = models_dir or os.path.join(os.path.dirname(__file__), "..", "models")
        self._model = None

    def _get_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            logger.info(f"Loading Whisper model '{self.model_size}' ({self.compute_type}) on {self.device}...")
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
                cpu_threads=self.cpu_threads,
                download_root=self.models_dir
            )
        return self._model

    def transcribe_audio(self, audio: np.ndarray, sample_rate: int = 16000) -> Dict[str, Any]:
        """
        Transcribes 16kHz float32 audio with word-level timestamps and VAD filtering.
        """
        if len(audio) == 0:
            return {"language": "en", "text": "", "words": [], "sentences": [], "hook_detected": False, "hook_score": 0.0}

        model = self._get_model()
        try:
            segments, info = model.transcribe(
                audio,
                beam_size=1,
                word_timestamps=True,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500)
            )

            all_words = []
            full_text_parts = []
            sentences = []
            current_sentence = []

            for segment in segments:
                text_clean = segment.text.strip()
                if text_clean:
                    full_text_parts.append(text_clean)

                if segment.words:
                    for w in segment.words:
                        clean_word = w.word.strip()
                        if not clean_word:
                            continue
                        word_info = {
                            "word": clean_word,
                            "start": round(w.start, 3),
                            "end": round(w.end, 3),
                            "probability": round(w.probability, 3)
                        }
                        all_words.append(word_info)
                        current_sentence.append(word_info)

                        # End of sentence detection
                        if clean_word.endswith((".", "!", "?")) or len(current_sentence) >= 12:
                            s_text = " ".join([item["word"] for item in current_sentence])
                            sentences.append({
                                "text": s_text,
                                "start": current_sentence[0]["start"],
                                "end": current_sentence[-1]["end"],
                                "words": list(current_sentence)
                            })
                            current_sentence = []

            if current_sentence:
                s_text = " ".join([item["word"] for item in current_sentence])
                sentences.append({
                    "text": s_text,
                    "start": current_sentence[0]["start"],
                    "end": current_sentence[-1]["end"],
                    "words": list(current_sentence)
                })

            full_text = " ".join(full_text_parts)

            # Analyze opening hook
            hook_detected = False
            hook_score = 0.0
            if sentences:
                first_sentence = sentences[0]["text"].lower()
                for keyword in HOOK_KEYWORDS:
                    if keyword in first_sentence:
                        hook_detected = True
                        hook_score = 10.0
                        break
                if not hook_detected and len(sentences[0]["words"]) > 0:
                    # Mild hook score for immediate speaking without silence
                    if sentences[0]["start"] < 1.5:
                        hook_score = 6.0

            return {
                "language": info.language,
                "text": full_text,
                "words": all_words,
                "sentences": sentences,
                "hook_detected": hook_detected,
                "hook_score": hook_score
            }
        except Exception as e:
            logger.error(f"Transcription error: {e}")
            return {"language": "unknown", "text": "", "words": [], "sentences": [], "hook_detected": False, "hook_score": 0.0}
        finally:
            # Force small gc cleanup
            gc.collect()
