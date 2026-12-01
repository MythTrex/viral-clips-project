"""
Live Stream Capture Engine for Autonomous AI Live Stream Clipping System.
Handles YouTube Live and Twitch Live URL validation, metadata extraction,
and rolling segment capture using yt-dlp and ffmpeg.
"""

import os
import re
import sys
import json
import time
import subprocess
import logging
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger("StreamCapture")

class CaptureProcess:
    def __init__(self, p_dl: subprocess.Popen, p_ff: subprocess.Popen, log_file=None):
        self.p_dl = p_dl
        self.p_ff = p_ff
        self.log_file = log_file

    def poll(self) -> Optional[int]:
        if self.p_ff.poll() is not None:
            return self.p_ff.poll()
        if self.p_dl.poll() is not None and self.p_dl.poll() != 0:
            return self.p_dl.poll()
        return None

    def terminate(self):
        try:
            self.p_dl.terminate()
        except Exception:
            pass
        try:
            self.p_ff.terminate()
        except Exception:
            pass
        if self.log_file:
            try:
                self.log_file.close()
            except Exception:
                pass

class StreamCapture:
    def __init__(self, ffmpeg_path: str = "ffmpeg", recordings_dir: str = "recordings"):
        self.ffmpeg_path = ffmpeg_path
        self.recordings_dir = recordings_dir
        self.python_exe = sys.executable
        os.makedirs(self.recordings_dir, exist_ok=True)

    def detect_platform(self, url: str) -> str:
        """
        Identifies whether the URL is YouTube Live, Twitch, or generic.
        """
        clean_url = url.strip().lower()
        if "youtube.com" in clean_url or "youtu.be" in clean_url:
            return "YouTube"
        elif "twitch.tv" in clean_url:
            return "Twitch"
        return "Unknown"

    def get_stream_metadata(self, url: str) -> Tuple[bool, Dict[str, Any]]:
        """
        Validates URL and extracts live stream metadata using yt-dlp.
        """
        cmd = [
            self.python_exe,
            "-m", "yt_dlp",
            "--dump-json",
            "--no-playlist",
            "--no-warnings",
            url
        ]
        try:
            logger.info(f"Extracting metadata for {url} via yt-dlp...")
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)
            if res.returncode != 0:
                err = res.stderr.decode("utf-8", errors="ignore")
                logger.error(f"yt-dlp metadata extraction failed: {err[:300]}")
                return False, {"error": err[:300]}

            info = json.loads(res.stdout.decode("utf-8", errors="ignore"))
            streamer = info.get("uploader") or info.get("channel") or info.get("creator") or "Streamer"
            title = info.get("title") or "Live Stream"
            is_live = bool(info.get("is_live", False))
            duration = info.get("duration")

            # Clean streamer name for folder safety
            clean_streamer = re.sub(r'[^a-zA-Z0-9_\-]', '_', streamer).strip("_")

            metadata = {
                "platform": self.detect_platform(url),
                "url": url,
                "streamer_name": clean_streamer,
                "title": title,
                "is_live": is_live,
                "duration": duration,
                "resolution": f"{info.get('width', 1920)}x{info.get('height', 1080)}",
                "fps": info.get("fps", 30)
            }
            logger.info(f"Stream validated: [{metadata['platform']}] {streamer} - '{title}' (Live: {is_live})")
            return True, metadata
        except Exception as e:
            logger.error(f"Failed to fetch metadata: {e}")
            return False, {"error": str(e)}

    def start_rolling_capture(
        self,
        url: str,
        streamer_folder: str,
        segment_time: int = 30
    ) -> CaptureProcess:
        """
        Launches an asynchronous FFmpeg/yt-dlp process pipeline that streams into rolling .ts segments.
        .ts format is completely resilient to network drops and hard stops without container corruption.
        """
        target_dir = os.path.join(self.recordings_dir, streamer_folder)
        os.makedirs(target_dir, exist_ok=True)
        segment_pattern = os.path.join(target_dir, "seg_%05d.ts")
        playlist_path = os.path.join(target_dir, "playlist.m3u8")
        log_path = os.path.join("logs", f"capture_{streamer_folder}.log")
        os.makedirs("logs", exist_ok=True)
        log_file = open(log_path, "a", encoding="utf-8")

        yt_args = [
            self.python_exe, "-m", "yt_dlp",
            "--no-part",
            "--no-warnings",
            "--merge-output-format", "mkv",
            "-f", "bestvideo[vcodec^=avc1]+bestaudio/bestvideo+bestaudio/best",
            "-o", "-",
            url
        ]

        ff_args = [
            self.ffmpeg_path,
            "-i", "-",
            "-c:v", "copy",
            "-c:a", "aac",
            "-f", "segment",
            "-segment_time", str(segment_time),
            "-reset_timestamps", "1",
            "-segment_list", playlist_path,
            segment_pattern
        ]

        logger.info(f"Starting rolling live capture into {target_dir}...")
        p_dl = subprocess.Popen(
            yt_args,
            stdout=subprocess.PIPE,
            stderr=log_file
        )
        p_ff = subprocess.Popen(
            ff_args,
            stdin=p_dl.stdout,
            stdout=subprocess.DEVNULL,
            stderr=log_file
        )
        p_dl.stdout.close()

        return CaptureProcess(p_dl, p_ff, log_file)
