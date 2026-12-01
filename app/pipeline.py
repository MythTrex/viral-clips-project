"""
Master Orchestration Pipeline for Autonomous AI Live Stream Clipping System.
Coordinates continuous capture, multimodal analysis, viral moment scoring,
karaoke subtitle burn-in, 9:16 vertical rendering, and quality control.
"""

import os
import sys
import gc
import time
import json
import shutil
import logging
import argparse
import subprocess
from typing import Dict, Any, Optional, List

# Ensure parent directory is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.capture import StreamCapture
from app.audio_analyzer import AudioAnalyzer
from app.transcriber import SpeechTranscriber
from app.visual_analyzer import VisualAnalyzer
from app.moment_detector import MomentDetector
from app.subtitle_gen import SubtitleGenerator
from app.video_editor import VideoEditor
from app.quality_control import QualityControl

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(
            os.path.join(os.path.dirname(__file__), "..", "logs", "pipeline.log"),
            mode="a",
            encoding="utf-8"
        )
    ]
)
logger = logging.getLogger("Pipeline")

class ClippingPipeline:
    def __init__(self, config_path: Optional[str] = None, watermark: Optional[str] = None):
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        cfg_path = config_path or os.path.join(base_dir, "config", "settings.json")
        with open(cfg_path, "r", encoding="utf-8") as f:
            self.config = json.load(f)

        sys_cfg = self.config["system"]
        self.ffmpeg_path = sys_cfg.get("ffmpeg_path", "ffmpeg")
        self.ffprobe_path = sys_cfg.get("ffprobe_path", "ffprobe")
        self.preferred_encoder = sys_cfg.get("preferred_video_encoder", "h264_amf")
        self.fallback_encoder = sys_cfg.get("fallback_video_encoder", "libx264")
        self.watermark = watermark

        self.recordings_dir = os.path.join(base_dir, self.config["storage"]["recordings_dir"])
        self.processing_dir = os.path.join(base_dir, self.config["storage"]["processing_dir"])

        # Output directory: support absolute Desktop path or relative project path
        out_cfg = self.config["storage"].get("output_dir", "output")
        expanded_out = os.path.expanduser(os.path.expandvars(out_cfg))
        if os.path.isabs(expanded_out):
            self.output_dir = expanded_out
        else:
            self.output_dir = os.path.join(base_dir, expanded_out)

        self.metadata_dir = os.path.join(base_dir, self.config["storage"]["metadata_dir"])
        self.reports_dir = os.path.join(base_dir, self.config["storage"]["reports_dir"])

        # Initialize sub-modules
        self.capture = StreamCapture(ffmpeg_path=self.ffmpeg_path, recordings_dir=self.recordings_dir)
        self.audio_analyzer = AudioAnalyzer(ffmpeg_path=self.ffmpeg_path)
        self.transcriber = SpeechTranscriber(
            model_size=self.config["analysis"].get("whisper_model", "tiny"),
            device=self.config["analysis"].get("whisper_device", "cpu"),
            compute_type=self.config["analysis"].get("whisper_compute_type", "int8"),
            cpu_threads=self.config["analysis"].get("whisper_cpu_threads", 4)
        )
        self.visual_analyzer = VisualAnalyzer(
            sample_fps=self.config["analysis"].get("visual_sample_fps", 1.0)
        )
        self.moment_detector = MomentDetector(config=self.config)
        self.subtitle_gen = SubtitleGenerator(
            font_name=self.config["subtitles"].get("font_name", "Impact"),
            font_size=self.config["subtitles"].get("font_size", 70),
            primary_color_ass=self.config["subtitles"].get("primary_color", "&H00FFFFFF&"),
            highlight_color_ass=self.config["subtitles"].get("highlight_color", "&H0000E5FF&"),
            outline_color_ass=self.config["subtitles"].get("outline_color", "&H00000000&"),
            border_size=self.config["subtitles"].get("outline_width", 6),
            shadow_size=self.config["subtitles"].get("shadow_depth", 3),
            pos_y=self.config["subtitles"].get("vertical_margin", 620),
            words_per_group=self.config["subtitles"].get("words_per_group", 4)
        )
        self.video_editor = VideoEditor(
            ffmpeg_path=self.ffmpeg_path,
            ffprobe_path=self.ffprobe_path,
            preferred_encoder=self.preferred_encoder,
            fallback_encoder=self.fallback_encoder,
            canvas_width=self.config["video"].get("target_width", 1080),
            canvas_height=self.config["video"].get("target_height", 1920)
        )
        self.qc = QualityControl(ffprobe_path=self.ffprobe_path, ffmpeg_path=self.ffmpeg_path)

        self.clip_counter = 0

    def process_offline_video(
        self,
        video_path: str,
        streamer_name: str = "TestStreamer",
        segment_duration: float = 30.0,
        overlap_sec: float = 5.0,
        min_score_override: Optional[float] = None
    ) -> List[str]:
        """
        Runs complete multimodal clipping on a pre-recorded or sample video file.
        Used for offline integration testing and verification.
        """
        logger.info(f"Starting Offline Video Processing on: {video_path}")
        if not os.path.exists(video_path):
            logger.error(f"Source video does not exist: {video_path}")
            return []

        # Get total duration
        meta = self.qc.inspect_file(video_path)
        total_dur = float(meta.get("format", {}).get("duration", 0.0))
        if total_dur <= 0.0:
            logger.error("Could not determine video duration.")
            return []

        logger.info(f"Video duration: {total_dur:.1f}s. Analyzing with {segment_duration:.1f}s segments (overlap: {overlap_sec:.1f}s)...")

        completed_clips = []
        step = max(5.0, segment_duration - overlap_sec)
        current_start = 0.0

        while current_start < total_dur:
            current_end = min(total_dur, current_start + segment_duration)
            seg_len = current_end - current_start
            if seg_len < self.moment_detector.min_clip_duration and current_start > 0:
                break

            logger.info(f"Analyzing Segment [{current_start:.1f}s - {current_end:.1f}s]...")
            clip_path = self._process_segment_window(
                video_path=video_path,
                start_sec=current_start,
                duration_sec=seg_len,
                streamer_name=streamer_name,
                min_score=min_score_override if min_score_override is not None else self.moment_detector.min_ai_score
            )
            if clip_path:
                completed_clips.append(clip_path)

            current_start += step

        logger.info(f"Offline processing finished. Successfully produced {len(completed_clips)} verified Shorts.")
        return completed_clips

    def _process_segment_window(
        self,
        video_path: str,
        start_sec: float,
        duration_sec: float,
        streamer_name: str,
        min_score: float = 75.0
    ) -> Optional[str]:
        """
        Extracts, analyzes, scores, renders, and verifies a candidate moment window.
        """
        # 1. Extract temporary slice for fast analysis
        temp_slice_path = os.path.join(
            self.processing_dir, f"temp_slice_{int(start_sec)}_{int(duration_sec)}.mp4"
        )
        slice_cmd = [
            self.ffmpeg_path, "-y",
            "-ss", f"{start_sec:.2f}",
            "-t", f"{duration_sec:.2f}",
            "-i", video_path,
            "-c", "copy",
            temp_slice_path
        ]
        subprocess.run(slice_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        analysis_target = temp_slice_path if os.path.exists(temp_slice_path) else video_path

        try:
            # 2. Sequential Multimodal Analysis
            # A. Audio Analysis
            pcm_audio = self.audio_analyzer.extract_pcm_audio(analysis_target)
            audio_metrics = self.audio_analyzer.analyze_audio(pcm_audio)
            logger.info(f"Audio metrics: spike_ratio={audio_metrics['energy_spike_ratio']:.2f}, silence={audio_metrics['silence_ratio']:.2f}, intensity={audio_metrics['intensity_score']}")

            # B. Speech Transcription
            transcript_data = self.transcriber.transcribe_audio(pcm_audio)
            logger.info(f"Transcript: \"{transcript_data['text'][:120]}...\" (Hook: {transcript_data['hook_detected']})")

            # C. Visual Analysis
            visual_metrics = self.visual_analyzer.analyze_video_segment(analysis_target)
            logger.info(f"Visual metrics: facecam={visual_metrics['facecam_detected']}, cuts={visual_metrics['scene_cuts']}, activity={visual_metrics['visual_activity_score']}")

            # 3. AI Moment Scoring & Evaluation
            evaluation = self.moment_detector.score_candidate(
                audio_metrics, transcript_data, visual_metrics, duration_sec
            )
            score = evaluation["total_score"]
            logger.info(f"AI Moment Evaluation: Score={score}/100 [{evaluation['category']}] - {evaluation['explanation']}")

            if score < min_score:
                logger.info(f"Segment rejected: score {score} < {min_score}")
                return None

            # Check deduplication
            if self.moment_detector.is_duplicate(start_sec, start_sec + duration_sec, transcript_data["text"]):
                logger.info("Segment rejected: duplicate candidate detected.")
                return None

            # 4. Context Boundary Optimization
            # Align clip start to first sentence start and clip end to reaction conclusion
            words = transcript_data.get("words", [])
            clip_start = start_sec
            clip_duration = duration_sec

            if words:
                first_word_time = words[0]["start"]
                last_word_time = words[-1]["end"]
                # Refined boundaries
                clip_start = max(0.0, start_sec + first_word_time - 0.5)
                target_end = start_sec + last_word_time + 1.5
                clip_duration = min(self.moment_detector.max_clip_duration, max(self.moment_detector.min_clip_duration, target_end - clip_start))

            self.clip_counter += 1
            clip_name = f"Clip_{self.clip_counter:03d}.mp4"
            final_mp4_path = os.path.join(self.output_dir, streamer_name, clip_name)
            meta_json_path = os.path.join(self.metadata_dir, streamer_name, f"Clip_{self.clip_counter:03d}.json")
            report_img_path = os.path.join(self.reports_dir, streamer_name, f"Clip_{self.clip_counter:03d}_qc.jpg")
            ass_path = os.path.join(self.processing_dir, f"subtitles_{self.clip_counter:03d}.ass")

            # 5. Generate Word-by-Word Hormozi Karaoke Subtitles
            self.subtitle_gen.generate_ass(
                word_list=words,
                output_ass_path=ass_path,
                clip_start_offset=0.0 if analysis_target == temp_slice_path else (clip_start - start_sec),
                watermark=self.watermark
            )

            # 6. Render 9:16 Vertical Video Short
            logger.info(f"Rendering 9:16 Short to {final_mp4_path}...")
            render_success = self.video_editor.render_clip(
                source_video=video_path,
                start_sec=clip_start,
                duration_sec=clip_duration,
                output_path=final_mp4_path,
                facecam_crop=visual_metrics.get("facecam_crop"),
                ass_subtitle_path=ass_path,
                watermark=self.watermark
            )
            if not render_success:
                logger.error("Failed to render clip.")
                return None

            # 7. Quality Control Verification
            passed, qc_report = self.qc.verify_clip(final_mp4_path)
            if not passed:
                logger.error(f"Quality Control failed for {final_mp4_path}: {qc_report['errors']}")
                return None

            # Generate contact sheet preview
            self.qc.generate_contact_sheet(final_mp4_path, report_img_path)

            # 8. Generate Metadata & Reports
            metadata = self.moment_detector.generate_shorts_metadata(
                transcript_data=transcript_data,
                streamer_name=streamer_name,
                timestamp_start_sec=clip_start,
                score=score,
                explanation=evaluation["explanation"]
            )
            metadata["technical_qc"] = qc_report
            metadata["output_file"] = final_mp4_path

            os.makedirs(os.path.dirname(meta_json_path), exist_ok=True)
            with open(meta_json_path, "w", encoding="utf-8") as f:
                json.dump(metadata, f, indent=2)

            self.moment_detector.register_approved_moment(
                clip_start, clip_start + clip_duration, transcript_data["text"], score
            )

            logger.info(f"✓ FINISHED SHORT #{self.clip_counter}: {final_mp4_path}")
            logger.info(f"  Title: {metadata['title']}")
            logger.info(f"  Score: {score}/100 | Duration: {qc_report['duration']:.1f}s")
            return final_mp4_path

        finally:
            # Temporary file cleanup & memory collection
            if os.path.exists(temp_slice_path):
                try:
                    os.remove(temp_slice_path)
                except Exception:
                    pass
            gc.collect()

    def run_live(self, url: str):
        """
        Runs the continuous live stream clipping pipeline from a single URL.
        """
        logger.info(f"=================================================")
        logger.info(f"  AUTONOMOUS AI LIVE STREAM CLIPPING SYSTEM")
        logger.info(f"=================================================")
        logger.info(f"Input URL: {url}")

        # 1. Platform Detection & Stream Validation
        valid, meta = self.capture.get_stream_metadata(url)
        if not valid:
            logger.error(f"Cannot access live stream: {meta.get('error', 'Unknown error')}")
            return

        streamer = meta["streamer_name"]
        title = meta["title"]
        platform = meta["platform"]
        logger.info(f"Connected: [{platform}] Streamer: {streamer} | Title: '{title}'")

        # 2. Check Disk Space
        min_disk = self.config["storage"].get("min_free_disk_gb", 10.0)
        # Verify free disk
        total, used, free = shutil.disk_usage(self.recordings_dir)
        free_gb = free / (1024 ** 3)
        logger.info(f"Available disk space: {free_gb:.2f} GB")
        if free_gb < min_disk:
            logger.error(f"Insufficient disk space ({free_gb:.2f} GB < {min_disk} GB requirement). Aborting.")
            return

        # 3. Launch Rolling Live Capture
        capture_proc = self.capture.start_rolling_capture(url, streamer, segment_time=30)
        stream_dir = os.path.join(self.recordings_dir, streamer)

        logger.info(f"Monitoring live recording in: {stream_dir}")
        logger.info(f"AI moment detection worker started. Waiting for incoming stream segments...")

        processed_segments = set()

        try:
            while capture_proc.poll() is None or True:
                # Poll directory for new completed segments
                if os.path.exists(stream_dir):
                    segments = sorted([
                        f for f in os.listdir(stream_dir)
                        if f.endswith(".ts") and not f.endswith(".tmp")
                    ])

                    # Only process segments where at least one newer segment exists (ensuring the previous is complete)
                    if len(segments) > 1:
                        for seg_file in segments[:-1]:
                            if seg_file not in processed_segments:
                                seg_path = os.path.join(stream_dir, seg_file)
                                logger.info(f"Processing new live segment: {seg_file}")
                                self.process_offline_video(
                                    video_path=seg_path,
                                    streamer_name=streamer,
                                    segment_duration=30.0,
                                    overlap_sec=5.0
                                )
                                processed_segments.add(seg_file)
                                # Clean up raw segment to preserve disk space
                                try:
                                    os.remove(seg_path)
                                except Exception:
                                    pass
                                gc.collect()

                # Check if stream capture exited
                if capture_proc.poll() is not None:
                    logger.info("Broadcaster ended the live stream or capture disconnected.")
                    # Process final remaining segment
                    if os.path.exists(stream_dir):
                        final_segments = sorted([f for f in os.listdir(stream_dir) if f.endswith(".ts")])
                        for seg_file in final_segments:
                            if seg_file not in processed_segments:
                                seg_path = os.path.join(stream_dir, seg_file)
                                self.process_offline_video(
                                    video_path=seg_path,
                                    streamer_name=streamer,
                                    segment_duration=30.0,
                                    overlap_sec=5.0
                                )
                                processed_segments.add(seg_file)
                                # Clean up raw segment to preserve disk space
                                try:
                                    os.remove(seg_path)
                                except Exception:
                                    pass
                                gc.collect()
                    break

                time.sleep(5)
        except KeyboardInterrupt:
            logger.info("Interrupted by user. Finalizing active clips...")
        finally:
            if capture_proc.poll() is None:
                capture_proc.terminate()
            logger.info(f"Live processing session complete. Total Shorts generated: {self.clip_counter}")

    def run_forced_render_test(self, video_path: str) -> bool:
        """
        Force-renders a clip from video_path using dummy transcript data to verify
        the full subtitle-generation → video-render → QC pipeline without needing real speech.
        Returns True if QC passes.
        """
        import psutil, os
        logger.info("=" * 60)
        logger.info("FORCED RENDER TEST — bypassing analysis, using dummy transcript")
        logger.info("=" * 60)

        # RAM before
        proc = psutil.Process(os.getpid())
        ram_before = proc.memory_info().rss / 1024 / 1024
        logger.info(f"RAM before render test: {ram_before:.1f} MB RSS")

        streamer = "TestStreamer"
        self.clip_counter += 1
        clip_name = f"Clip_{self.clip_counter:03d}.mp4"
        final_mp4_path = os.path.join(self.output_dir, streamer, clip_name)
        meta_json_path = os.path.join(self.metadata_dir, streamer, f"Clip_{self.clip_counter:03d}.json")
        report_img_path = os.path.join(self.reports_dir, streamer, f"Clip_{self.clip_counter:03d}_qc.jpg")
        ass_path = os.path.join(self.processing_dir, f"subtitles_{self.clip_counter:03d}.ass")

        # Dummy word-level transcript simulating real streamer speech
        dummy_words = [
            {"word": "Wait", "start": 0.0, "end": 0.4},
            {"word": "what!", "start": 0.4, "end": 0.8},
            {"word": "Look", "start": 1.0, "end": 1.3},
            {"word": "at", "start": 1.3, "end": 1.5},
            {"word": "this!", "start": 1.5, "end": 2.0},
            {"word": "Oh", "start": 2.5, "end": 2.7},
            {"word": "my", "start": 2.7, "end": 2.9},
            {"word": "god", "start": 2.9, "end": 3.3},
            {"word": "bro", "start": 3.3, "end": 3.7},
            {"word": "that", "start": 4.0, "end": 4.3},
            {"word": "was", "start": 4.3, "end": 4.6},
            {"word": "totally", "start": 4.6, "end": 5.1},
            {"word": "insane!", "start": 5.1, "end": 5.8},
            {"word": "Did", "start": 6.2, "end": 6.5},
            {"word": "you", "start": 6.5, "end": 6.7},
            {"word": "see", "start": 6.7, "end": 6.9},
            {"word": "that", "start": 6.9, "end": 7.2},
            {"word": "clutch", "start": 7.2, "end": 7.6},
            {"word": "play?", "start": 7.6, "end": 8.1},
            {"word": "We", "start": 8.5, "end": 8.7},
            {"word": "actually", "start": 8.7, "end": 9.2},
            {"word": "won", "start": 9.2, "end": 9.6},
            {"word": "the", "start": 9.6, "end": 9.8},
            {"word": "game!", "start": 9.8, "end": 10.5},
        ]

        logger.info(f"Generating {len(dummy_words)}-word ASS subtitle file...")
        self.subtitle_gen.generate_ass(
            word_list=dummy_words,
            output_ass_path=ass_path,
            clip_start_offset=0.0,
            watermark=self.watermark
        )
        if not os.path.exists(ass_path):
            logger.error("ASS subtitle file not created!")
            return False
        logger.info(f"ASS file created: {os.path.getsize(ass_path)} bytes")

        logger.info(f"Rendering 9:16 vertical Short to: {final_mp4_path}")
        render_success = self.video_editor.render_clip(
            source_video=video_path,
            start_sec=0.0,
            duration_sec=30.0,
            output_path=final_mp4_path,
            facecam_crop=None,
            ass_subtitle_path=ass_path,
            watermark=self.watermark
        )
        if not render_success:
            logger.error("Render FAILED.")
            return False

        logger.info("Render complete. Running QC verification...")
        passed, qc_report = self.qc.verify_clip(final_mp4_path)
        logger.info(f"QC Result: {'PASSED' if passed else 'FAILED'}")
        logger.info(f"  video_codec: {qc_report.get('video_codec')}, audio_codec: {qc_report.get('audio_codec')}")
        logger.info(f"  resolution: {qc_report.get('width')}x{qc_report.get('height')}, duration: {qc_report.get('duration')}s")
        if qc_report.get('errors'):
            logger.error(f"  QC Errors: {qc_report['errors']}")

        if passed:
            self.qc.generate_contact_sheet(final_mp4_path, report_img_path)
            # Write dummy metadata JSON
            os.makedirs(os.path.dirname(meta_json_path), exist_ok=True)
            with open(meta_json_path, "w", encoding="utf-8") as f:
                json.dump({
                    "clip_name": clip_name,
                    "test_mode": "forced_render",
                    "score": 99.0,
                    "transcript": "Wait what! Look at this! Oh my god bro that was totally insane!",
                    "encoder_used": qc_report.get("video_codec"),
                    "output_path": final_mp4_path
                }, f, indent=2)
            file_size_mb = os.path.getsize(final_mp4_path) / 1024 / 1024
            ram_after = proc.memory_info().rss / 1024 / 1024
            logger.info(f"Output: {final_mp4_path} ({file_size_mb:.1f} MB)")
            logger.info(f"RAM after render: {ram_after:.1f} MB RSS (delta: +{ram_after - ram_before:.1f} MB)")
            logger.info("=" * 60)
            logger.info("FORCED RENDER TEST: ✅ PASSED")
            logger.info("=" * 60)
        return passed


def main():
    parser = argparse.ArgumentParser(description="Autonomous AI Live Stream Clipping System")
    parser.add_argument("--url", type=str, help="YouTube Live or Twitch Live URL")
    parser.add_argument("--test-sample", type=str, help="Path to local sample video for offline end-to-end verification")
    parser.add_argument("--min-score", type=float, default=None, help="Minimum AI moment score override")
    parser.add_argument("--watermark", type=str, default=None, help="Channel watermark (text like @MyChannel or image path) to add ONLY when requested")
    parser.add_argument("--force-render", action="store_true", help="Skip analysis; directly test render+QC pipeline with dummy transcript data")
    args = parser.parse_args()

    pipeline = ClippingPipeline(watermark=args.watermark)

    if args.force_render and args.test_sample:
        ok = pipeline.run_forced_render_test(args.test_sample)
        sys.exit(0 if ok else 1)
    elif args.test_sample:
        pipeline.process_offline_video(args.test_sample, min_score_override=args.min_score)
    elif args.url:
        pipeline.run_live(args.url)
    else:
        # Interactive mode
        url_input = input("Enter YouTube Live or Twitch Live URL: ").strip()
        if url_input:
            wm_input = input("Enter channel watermark (optional, press Enter to skip): ").strip()
            if wm_input:
                pipeline.watermark = wm_input
            pipeline.run_live(url_input)
        else:
            print("No URL provided. Exiting.")

if __name__ == "__main__":
    main()
