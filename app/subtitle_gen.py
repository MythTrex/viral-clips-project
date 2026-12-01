"""
Hormozi-Style Word-by-Word Karaoke Subtitle Generator for Autonomous AI Live Stream Clipping System.
Generates synchronized .ass subtitle files with electric yellow active-word highlights and scale pops.
"""

import os
import math
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger("SubtitleGen")

class SubtitleGenerator:
    def __init__(
        self,
        font_name: str = "Impact",
        font_size: int = 70,
        primary_color_ass: str = "&H00FFFFFF&",    # White (BGR)
        highlight_color_ass: str = "&H0000E5FF&",  # Electric Yellow (#FFE500 -> Blue 00, Green E5, Red FF)
        outline_color_ass: str = "&H00000000&",    # Black outline
        border_size: int = 6,
        shadow_size: int = 3,
        pos_y: int = 620,
        words_per_group: int = 4
    ):
        self.font_name = font_name
        self.font_size = font_size
        self.primary_color = primary_color_ass
        self.highlight_color = highlight_color_ass
        self.outline_color = outline_color_ass
        self.border_size = border_size
        self.shadow_size = shadow_size
        self.pos_y = pos_y
        self.words_per_group = words_per_group

    def _format_ass_time(self, seconds: float) -> str:
        """
        Formats seconds into ASS timestamp format: H:MM:SS.cs
        """
        hrs = int(seconds // 3600)
        mins = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        cs = int(round((seconds - int(seconds)) * 100))
        if cs >= 100:
            cs = 99
        return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"

    def generate_ass(
        self,
        word_list: List[Dict[str, Any]],
        output_ass_path: str,
        clip_start_offset: float = 0.0,
        canvas_width: int = 1080,
        canvas_height: int = 1920,
        watermark: Optional[str] = None
    ) -> bool:
        """
        Creates an ASS file with word-by-word dynamic karaoke highlighting.
        Only adds a channel watermark when explicitly requested.
        """
        try:
            # Shift timestamps relative to clip start
            words_rel = []
            for w in word_list:
                start = max(0.0, w["start"] - clip_start_offset)
                end = max(start + 0.05, w["end"] - clip_start_offset)
                text = w["word"].strip().upper()
                if text:
                    words_rel.append({"word": text, "start": start, "end": end})

            dialogue_lines = []

            # Add watermark dialogue event ONLY when explicitly specified
            if watermark and not (os.path.isfile(watermark) if os.path.exists(watermark) else False):
                clean_wm = watermark.strip()
                dialogue_lines.append(
                    f"Dialogue: 1,0:00:00.00,9:59:59.00,Watermark,,0,0,0,,{{\\pos(540,70)}}{clean_wm}"
                )

            if not words_rel:
                # If no words, write valid ASS with optional watermark
                content = self._build_header(canvas_width, canvas_height) + "\n".join(dialogue_lines) + "\n"
                with open(output_ass_path, "w", encoding="utf-8") as f:
                    f.write(content)
                return True

            # Group words into short phrases (3-5 words)
            groups = []
            current_group = []
            for w in words_rel:
                current_group.append(w)
                # Split at punctuation or group size limit
                if len(current_group) >= self.words_per_group or w["word"].endswith((".", "!", "?")):
                    groups.append(list(current_group))
                    current_group = []
            if current_group:
                groups.append(current_group)

            # Generate Dialogue events
            for group in groups:
                if not group:
                    continue
                group_start = group[0]["start"]
                group_end = group[-1]["end"]

                # For each active word in the group, create a dialogue event during its active duration
                for i, active_w in enumerate(group):
                    w_start_str = self._format_ass_time(active_w["start"])
                    w_end_str = self._format_ass_time(active_w["end"])

                    # Build text with active word highlighted in electric yellow with dynamic scale pop
                    parts = []
                    for j, item in enumerate(group):
                        w_text = item["word"]
                        if i == j:
                            # Highlighted active word: Electric yellow + scale pop animation (115% -> 100%)
                            pop_anim = r"{\c" + self.highlight_color + r"\t(0,100,\fscx115\fscy115)\t(100,200,\fscx100\fscy100)}"
                            parts.append(f"{pop_anim}{w_text}{{\\rDefault}}")
                        else:
                            # White standard word
                            parts.append(w_text)

                    line_text = " ".join(parts)
                    # Positioned horizontally centered at x=540, y=self.pos_y
                    pos_tag = r"{\pos(540," + str(self.pos_y) + r")}"
                    dialogue_lines.append(
                        f"Dialogue: 0,{w_start_str},{w_end_str},Default,,0,0,0,,{pos_tag}{line_text}"
                    )

            # Write ASS file
            content = self._build_header(canvas_width, canvas_height) + "\n".join(dialogue_lines) + "\n"
            os.makedirs(os.path.dirname(os.path.abspath(output_ass_path)), exist_ok=True)
            with open(output_ass_path, "w", encoding="utf-8") as f:
                f.write(content)

            logger.info(f"Generated ASS karaoke subtitles: {output_ass_path} ({len(dialogue_lines)} events)")
            return True
        except Exception as e:
            logger.error(f"Error generating ASS subtitles: {e}")
            return False

    def _build_header(self, width: int, height: int) -> str:
        return f"""[Script Info]
Title: Hormozi Karaoke Subtitles
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
PlayResX: {width}
PlayResY: {height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{self.font_name},{self.font_size},{self.primary_color},&H000000FF&,{self.outline_color},&H80000000&,-1,0,0,0,100,100,1,0,1,{self.border_size},{self.shadow_size},2,20,20,50,1
Style: Watermark,Arial,34,&H40FFFFFF&,&H000000FF&,&H40000000&,&H80000000&,0,0,0,0,100,100,1,0,1,2,1,8,20,20,50,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
