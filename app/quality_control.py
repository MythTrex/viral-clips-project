"""
Quality Control and Automated Verification for Autonomous AI Live Stream Clipping System.
Performs technical FFprobe checks, audio/video stream verification, and generates preview contact sheets.
"""

import os
import json
import subprocess
import cv2
import numpy as np
import logging
from typing import Dict, Any, Tuple

logger = logging.getLogger("QualityControl")

class QualityControl:
    def __init__(self, ffprobe_path: str = "ffprobe", ffmpeg_path: str = "ffmpeg"):
        self.ffprobe_path = ffprobe_path
        self.ffmpeg_path = ffmpeg_path

    def inspect_file(self, file_path: str) -> Dict[str, Any]:
        """
        Runs ffprobe in JSON mode to extract comprehensive media properties.
        """
        cmd = [
            self.ffprobe_path,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            file_path
        ]
        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
            if res.returncode != 0:
                return {}
            return json.loads(res.stdout.decode("utf-8", errors="ignore"))
        except Exception as e:
            logger.error(f"FFprobe inspection error: {e}")
            return {}

    def verify_clip(self, file_path: str) -> Tuple[bool, Dict[str, Any]]:
        """
        Verifies that the generated MP4 meets all technical standards:
        - MP4 container
        - H.264 video codec
        - AAC audio codec
        - 1080x1920 resolution (9:16)
        - Non-zero file size
        - Both video and audio streams present
        """
        report = {
            "file": file_path,
            "passed": False,
            "errors": [],
            "video_codec": None,
            "audio_codec": None,
            "width": 0,
            "height": 0,
            "duration": 0.0,
            "file_size_bytes": 0
        }

        if not os.path.exists(file_path):
            report["errors"].append("File does not exist.")
            return False, report

        size = os.path.getsize(file_path)
        report["file_size_bytes"] = size
        if size < 50 * 1024:  # Under 50 KB
            report["errors"].append(f"File size too small ({size} bytes).")

        meta = self.inspect_file(file_path)
        if not meta:
            report["errors"].append("FFprobe inspection failed.")
            return False, report

        streams = meta.get("streams", [])
        v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

        if not v_stream:
            report["errors"].append("Missing video stream.")
        else:
            report["video_codec"] = v_stream.get("codec_name")
            report["width"] = int(v_stream.get("width", 0))
            report["height"] = int(v_stream.get("height", 0))

            if report["video_codec"] != "h264":
                report["errors"].append(f"Invalid video codec: {report['video_codec']} (expected h264)")

            if report["width"] != 1080 or report["height"] != 1920:
                report["errors"].append(f"Invalid resolution: {report['width']}x{report['height']} (expected 1080x1920)")

        if not a_stream:
            report["errors"].append("Missing audio stream.")
        else:
            report["audio_codec"] = a_stream.get("codec_name")
            if report["audio_codec"] != "aac":
                report["errors"].append(f"Invalid audio codec: {report['audio_codec']} (expected aac)")

        fmt = meta.get("format", {})
        try:
            report["duration"] = float(fmt.get("duration", 0.0))
            if report["duration"] < 5.0:
                report["errors"].append(f"Clip duration too short ({report['duration']:.1f}s)")
        except ValueError:
            report["errors"].append("Invalid duration value.")

        report["passed"] = len(report["errors"]) == 0
        return report["passed"], report

    def generate_contact_sheet(self, video_path: str, output_image_path: str, grid_size: Tuple[int, int] = (3, 3)) -> bool:
        """
        Extracts representative frames and creates a 3x3 contact sheet for visual quality verification.
        """
        try:
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                return False

            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            if total_frames <= 0:
                cap.release()
                return False

            rows, cols = grid_size
            num_samples = rows * cols
            step = max(1, total_frames // (num_samples + 1))

            frames = []
            for i in range(1, num_samples + 1):
                target_frame = min(total_frames - 1, i * step)
                cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
                ret, frame = cap.read()
                if ret:
                    # Resize thumbnail to 180x320 (preserving 9:16)
                    thumb = cv2.resize(frame, (180, 320))
                    # Add timestamp label
                    timestamp_sec = target_frame / (cap.get(cv2.CAP_PROP_FPS) or 30.0)
                    cv2.putText(
                        thumb, f"{timestamp_sec:.1f}s", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2
                    )
                    frames.append(thumb)
                else:
                    frames.append(np.zeros((320, 180, 3), dtype=np.uint8))
            cap.release()

            # Assemble grid
            row_images = []
            for r in range(rows):
                row = np.hstack(frames[r * cols:(r + 1) * cols])
                row_images.append(row)
            sheet = np.vstack(row_images)

            os.makedirs(os.path.dirname(os.path.abspath(output_image_path)), exist_ok=True)
            cv2.imwrite(output_image_path, sheet)
            logger.info(f"Generated QC contact sheet: {output_image_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to generate contact sheet: {e}")
            return False
