"""
Audio Analyzer for Autonomous AI Live Stream Clipping System.
Computes audio RMS energy, peak volume transitions, and emotional variance.
"""

import subprocess
import numpy as np
import logging

logger = logging.getLogger("AudioAnalyzer")

class AudioAnalyzer:
    def __init__(self, ffmpeg_path: str = "ffmpeg"):
        self.ffmpeg_path = ffmpeg_path

    def extract_pcm_audio(self, video_path: str, sample_rate: int = 16000) -> np.ndarray:
        """
        Extracts 16kHz mono PCM float32 directly from video into a numpy array via stdout.
        Avoids intermediate disk I/O.
        """
        cmd = [
            self.ffmpeg_path,
            "-v", "error",
            "-i", video_path,
            "-vn",
            "-acodec", "pcm_f32le",
            "-ar", str(sample_rate),
            "-ac", "1",
            "-f", "f32le",
            "-"
        ]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            raw_audio, stderr = proc.communicate(timeout=60)
            if proc.returncode != 0:
                logger.error(f"FFmpeg audio extraction error: {stderr.decode('utf-8', errors='ignore')}")
                return np.array([], dtype=np.float32)
            audio = np.frombuffer(raw_audio, dtype=np.float32)
            return audio
        except Exception as e:
            logger.error(f"Failed to extract audio from {video_path}: {e}")
            return np.array([], dtype=np.float32)

    def analyze_audio(self, audio: np.ndarray, sample_rate: int = 16000) -> dict:
        """
        Analyzes audio energy dynamics, peak bursts, and silence ratio.
        """
        if len(audio) == 0:
            return {
                "mean_energy": 0.0,
                "peak_energy": 0.0,
                "energy_spike_ratio": 1.0,
                "silence_ratio": 1.0,
                "emotional_variance": 0.0,
                "intensity_score": 0.0,
                "peak_timestamps": []
            }

        # Windowed RMS calculation (0.5s windows with 50% overlap)
        window_size = int(sample_rate * 0.5)
        step = int(window_size / 2)
        
        num_windows = max(1, (len(audio) - window_size) // step + 1)
        rms_values = []
        timestamps = []

        for i in range(num_windows):
            start = i * step
            chunk = audio[start:start + window_size]
            rms = np.sqrt(np.mean(chunk ** 2) + 1e-9)
            rms_values.append(float(rms))
            timestamps.append(start / sample_rate)

        rms_arr = np.array(rms_values)
        mean_rms = float(np.mean(rms_arr))
        max_rms = float(np.max(rms_arr))
        std_rms = float(np.std(rms_arr))

        # Peak spike ratio
        spike_ratio = (max_rms / (mean_rms + 1e-6)) if mean_rms > 0 else 1.0

        # Silence threshold: 10% of mean or below -40dB relative
        silence_threshold = max(0.005, mean_rms * 0.2)
        silence_count = np.sum(rms_arr < silence_threshold)
        silence_ratio = float(silence_count / len(rms_arr))

        # Identify peak timestamps (> 2x mean RMS)
        peaks = [timestamps[i] for i in range(len(rms_arr)) if rms_arr[i] > (mean_rms * 2.0)]

        # Normalized audio intensity score (0 to 10)
        # Combines amplitude, spike presence, and dynamic speech modulation
        intensity_score = min(10.0, (mean_rms * 30.0) + min(4.0, (spike_ratio - 1.0) * 1.5) + (1.0 - silence_ratio) * 3.0)

        return {
            "mean_energy": mean_rms,
            "peak_energy": max_rms,
            "energy_spike_ratio": spike_ratio,
            "silence_ratio": silence_ratio,
            "emotional_variance": std_rms,
            "intensity_score": round(intensity_score, 2),
            "peak_timestamps": peaks
        }
