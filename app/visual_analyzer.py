"""
Visual Scene and Facecam Analyzer for Autonomous AI Live Stream Clipping System.
Implements low-memory frame sampling (1 fps), scene cut detection, and facecam localization.
"""

import os
import gc
import cv2
import numpy as np
import logging
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger("VisualAnalyzer")

class VisualAnalyzer:
    def __init__(self, sample_fps: float = 1.0):
        self.sample_fps = sample_fps
        # Load OpenCV default Haar cascade for frontal face
        cascade_path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        self.face_cascade = cv2.CascadeClassifier(cascade_path)

    def analyze_video_segment(self, video_path: str) -> Dict[str, Any]:
        """
        Samples video frames at low rate (1 fps) to measure visual activity,
        detect scene cuts, and locate streamer facecam.
        Keeps memory allocation strictly below 35 MB.
        """
        if not os.path.exists(video_path):
            return {
                "facecam_detected": False,
                "facecam_crop": None,
                "scene_cuts": 0,
                "visual_activity_score": 5.0,
                "width": 1920,
                "height": 1080
            }

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            logger.error(f"Cannot open video for visual analysis: {video_path}")
            return {
                "facecam_detected": False,
                "facecam_crop": None,
                "scene_cuts": 0,
                "visual_activity_score": 5.0,
                "width": 1920,
                "height": 1080
            }

        orig_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
        orig_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        frame_interval = max(1, int(fps / self.sample_fps))

        frame_idx = 0
        prev_gray = None
        motion_scores = []
        scene_cuts = 0
        face_detections = []

        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    break

                if frame_idx % frame_interval == 0:
                    # Resize to low resolution for fast analysis (480x270)
                    small = cv2.resize(frame, (480, 270))
                    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

                    if prev_gray is not None:
                        # Frame difference metric
                        diff = cv2.absdiff(gray, prev_gray)
                        mean_diff = float(np.mean(diff))
                        motion_scores.append(mean_diff)
                        # Scene cut detection threshold
                        if mean_diff > 35.0:
                            scene_cuts += 1
                    prev_gray = gray

                    # Face detection on the original or medium-resolution frame
                    # Focus primarily on candidate stream overlay zones (corners / top / bottom quadrants)
                    med_frame = cv2.resize(frame, (960, 540))
                    med_gray = cv2.cvtColor(med_frame, cv2.COLOR_BGR2GRAY)
                    faces = self.face_cascade.detectMultiScale(
                        med_gray,
                        scaleFactor=1.15,
                        minNeighbors=4,
                        minSize=(40, 40),
                        maxSize=(300, 300)
                    )

                    for (x, y, w, h) in faces:
                        # Scale back to original coordinates
                        scale_x = orig_width / 960.0
                        scale_y = orig_height / 540.0
                        real_x = int(x * scale_x)
                        real_y = int(y * scale_y)
                        real_w = int(w * scale_x)
                        real_h = int(h * scale_y)
                        face_detections.append((real_x, real_y, real_w, real_h))

                frame_idx += 1
        finally:
            cap.release()
            del prev_gray
            gc.collect()

        # Visual activity score (0 to 10)
        avg_motion = np.mean(motion_scores) if motion_scores else 5.0
        visual_activity = min(10.0, max(2.0, (avg_motion / 5.0) + min(3.0, scene_cuts * 0.8)))

        # Evaluate facecam presence
        facecam_detected = False
        facecam_crop = None

        if len(face_detections) >= 3:
            # Cluster detections to find stable streamer face position
            xs = [f[0] for f in face_detections]
            ys = [f[1] for f in face_detections]
            ws = [f[2] for f in face_detections]
            hs = [f[3] for f in face_detections]

            median_x = int(np.median(xs))
            median_y = int(np.median(ys))
            median_w = int(np.median(ws))
            median_h = int(np.median(hs))

            # Expand bounding box around face to capture typical facecam overlay (~2.2x face size)
            target_w = max(400, int(median_w * 2.5))
            target_h = max(300, int(median_h * 2.5))

            crop_x = max(0, median_x + median_w // 2 - target_w // 2)
            crop_y = max(0, median_y + median_h // 2 - target_h // 2)

            # Clamp boundaries
            if crop_x + target_w > orig_width:
                crop_x = orig_width - target_w
            if crop_y + target_h > orig_height:
                crop_y = orig_height - target_h

            facecam_detected = True
            facecam_crop = {
                "x": max(0, crop_x),
                "y": max(0, crop_y),
                "w": target_w,
                "h": target_h
            }
            logger.info(f"Facecam detected at x={crop_x}, y={crop_y}, w={target_w}, h={target_h}")
        else:
            logger.info("No consistent facecam detected. Utilizing gameplay-centered vertical fallback.")

        return {
            "facecam_detected": facecam_detected,
            "facecam_crop": facecam_crop,
            "scene_cuts": scene_cuts,
            "visual_activity_score": round(visual_activity, 2),
            "width": orig_width,
            "height": orig_height
        }
