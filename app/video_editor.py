"""
9:16 Vertical Video Editor for Autonomous AI Live Stream Clipping System.
Implements the viral video editing formula:
- 1080x1920 vertical canvas
- Blurred & darkened background
- Facecam TOP (y=0..480) + Gameplay BOTTOM (y=480..1920) or centered gameplay fallback
- Burned-in animated karaoke ASS subtitles
- Hardware accelerated h264_amf with automatic libx264 fallback
- PTS synchronization & audio normalization
"""

import os
import subprocess
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("VideoEditor")

class VideoEditor:
    def __init__(
        self,
        ffmpeg_path: str = "ffmpeg",
        ffprobe_path: str = "ffprobe",
        preferred_encoder: str = "h264_amf",
        fallback_encoder: str = "libx264",
        canvas_width: int = 1080,
        canvas_height: int = 1920
    ):
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path
        self.preferred_encoder = preferred_encoder
        self.fallback_encoder = fallback_encoder
        self.canvas_width = canvas_width
        self.canvas_height = canvas_height

    def _escape_ass_path(self, ass_path: str) -> str:
        """
        Escapes backslashes and colons for the FFmpeg libass filter on Windows.
        Example: C:\\path\\sub.ass -> C\\\\:/path/sub.ass
        """
        abs_p = os.path.abspath(ass_path).replace("\\", "/")
        if len(abs_p) > 1 and abs_p[1] == ":":
            drive = abs_p[0]
            rest = abs_p[2:]
            return f"{drive}\\:{rest}"
        return abs_p

    def render_clip(
        self,
        source_video: str,
        start_sec: float,
        duration_sec: float,
        output_path: str,
        facecam_crop: Optional[Dict[str, int]] = None,
        ass_subtitle_path: Optional[str] = None,
        watermark: Optional[str] = None
    ) -> bool:
        """
        Renders the final 9:16 vertical Short using FFmpeg complex filtergraph.
        Tries preferred encoder first, automatically falling back to CPU libx264 if needed.
        Only adds a channel watermark when explicitly requested.
        """
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

        # Build filtergraph
        filter_str = self._build_filtergraph(facecam_crop, ass_subtitle_path, watermark=watermark)

        # First attempt: preferred encoder
        success = self._execute_ffmpeg(
            source_video, start_sec, duration_sec, output_path, filter_str, self.preferred_encoder
        )
        if success:
            logger.info(f"Successfully rendered with {self.preferred_encoder}: {output_path}")
            return True

        logger.warning(f"Preferred encoder '{self.preferred_encoder}' failed. Falling back to '{self.fallback_encoder}'...")
        # Fallback attempt: CPU encoder
        success = self._execute_ffmpeg(
            source_video, start_sec, duration_sec, output_path, filter_str, self.fallback_encoder
        )
        if success:
            logger.info(f"Successfully rendered with fallback {self.fallback_encoder}: {output_path}")
            return True

        logger.error(f"Failed to render clip with both encoders: {output_path}")
        return False

    def _build_filtergraph(
        self,
        facecam_crop: Optional[Dict[str, int]] = None,
        ass_subtitle_path: Optional[str] = None,
        watermark: Optional[str] = None
    ) -> str:
        """
        Constructs the FFmpeg complex filter chain for 9:16 layout.
        """
        parts = []

        # 1. Background: scale to 1080x1920, heavy boxblur, slight darkness
        parts.append(
            "[0:v]setpts=PTS-STARTPTS,scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,boxblur=25:2,eq=brightness=-0.15[bg]"
        )

        if facecam_crop and facecam_crop.get("w", 0) > 0 and facecam_crop.get("h", 0) > 0:
            # Layout A: Facecam TOP (y=0..480) + Gameplay BOTTOM (y=480..1920)
            fx = facecam_crop["x"]
            fy = facecam_crop["y"]
            fw = facecam_crop["w"]
            fh = facecam_crop["h"]

            # Crop facecam and scale to 620x480 (centered horizontally on top canvas: x = (1080-620)/2 = 230)
            parts.append(
                f"[0:v]setpts=PTS-STARTPTS,crop={fw}:{fh}:{fx}:{fy},"
                f"scale=620:480:force_original_aspect_ratio=decrease,pad=620:480:(ow-iw)/2:(oh-ih)/2[facecam]"
            )

            # Crop gameplay to 3:4 aspect ratio and scale to 1080x1440
            parts.append(
                "[0:v]setpts=PTS-STARTPTS,scale=1080:1440:force_original_aspect_ratio=increase,"
                "crop=1080:1440[gameplay]"
            )

            # Overlay facecam on top of background (x=230, y=0)
            parts.append("[bg][facecam]overlay=x=230:y=0[bg_with_face]")
            # Overlay gameplay on bottom area (x=0, y=480)
            parts.append("[bg_with_face][gameplay]overlay=x=0:y=480[composite]")
        else:
            # Layout B: Gameplay Centered Fallback (no facecam)
            # Center gameplay (1080x1440 or 1080x1920 with preserved aspect ratio)
            parts.append(
                "[0:v]setpts=PTS-STARTPTS,scale=1080:1440:force_original_aspect_ratio=decrease[gameplay_center]"
            )
            parts.append("[bg][gameplay_center]overlay=x=(W-w)/2:y=(H-h)/2[composite]")

        # Subtitles burn-in
        final_video_label = "composite"
        if ass_subtitle_path and os.path.exists(ass_subtitle_path):
            escaped_ass = self._escape_ass_path(ass_subtitle_path)
            parts.append(f"[{final_video_label}]ass='{escaped_ass}'[v_out]")
            final_video_label = "v_out"
        else:
            # If no ASS subtitles but a text watermark was specifically requested:
            if watermark and not (os.path.isfile(watermark) if os.path.exists(watermark) else False):
                clean_wm = watermark.replace("'", "'\\''").replace(":", "\\:")
                parts.append(
                    f"[{final_video_label}]drawtext=text='{clean_wm}':"
                    f"fontsize=34:fontcolor=white@0.75:borderw=2:bordercolor=black@0.6:"
                    f"x=(w-text_w)/2:y=60[v_out]"
                )
                final_video_label = "v_out"
            else:
                parts.append(f"[{final_video_label}]null[v_out]")

        return ";".join(parts)

    def _execute_ffmpeg(
        self,
        source_video: str,
        start_sec: float,
        duration_sec: float,
        output_path: str,
        filter_str: str,
        video_encoder: str
    ) -> bool:
        """
        Executes FFmpeg with specified encoder, AAC audio, and dynamic audio normalization.
        """
        cmd = [
            self.ffmpeg_path,
            "-y",
            "-ss", f"{start_sec:.3f}",
            "-t", f"{duration_sec:.3f}",
            "-i", source_video,
            "-filter_complex", filter_str,
            "-map", "[v_out]",
            "-map", "0:a?",
            "-c:v", video_encoder
        ]

        # Encoder-specific flags
        if video_encoder == "h264_amf":
            cmd.extend(["-b:v", "6M", "-quality", "speed"])
        elif video_encoder == "libx264":
            cmd.extend(["-preset", "veryfast", "-crf", "22", "-threads", "4"])

        # Audio flags: AAC 192k with dynaudnorm for balanced voice & game sound
        cmd.extend([
            "-c:a", "aac",
            "-b:a", "192k",
            "-af", "asetpts=PTS-STARTPTS,aresample=async=1,dynaudnorm=f=150:g=15",
            "-movflags", "+faststart",
            output_path
        ])

        try:
            logger.info(f"Running FFmpeg render with encoder {video_encoder}...")
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
            if proc.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
                return True
            else:
                logger.warning(f"FFmpeg returned code {proc.returncode}. Stderr: {proc.stderr.decode('utf-8', errors='ignore')[-500:]}")
                return False
        except Exception as e:
            logger.error(f"FFmpeg execution error: {e}")
            return False
