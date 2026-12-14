"""
ClipRush Smart Character Tracking & Auto-Framing Engine
Identifies primary characters (Lucia & Jason in GTA 6) and dynamically determines
the optimal 9:16 vertical framing:
- Style 1 (Full-Screen Smart Crop): When 1 character is active or characters are close.
- Style 3 (Dynamic Stacked Split-Screen): When characters are far apart across the 16:9 frame.
"""

import logging
from pathlib import Path
from typing import Any
import cv2
import numpy as np

from .config import ROOT

logger = logging.getLogger("cliprush.tracker")

YUNET_PATH = ROOT / "models" / "vision" / "face_detection_yunet.onnx"
SFACE_PATH = ROOT / "models" / "vision" / "face_recognition_sface.onnx"
CHARACTERS_DIR = ROOT / "data" / "characters"

_detector = None
_recognizer = None
_lucia_embeds = []
_jason_embeds = []

def init_tracker():
    """Initialize OpenCV YuNet detector and SFace recognizer with character references."""
    global _detector, _recognizer, _lucia_embeds, _jason_embeds
    if _detector is not None:
        return

    if not YUNET_PATH.exists():
        logger.warning("YuNet model not found at %s", YUNET_PATH)
        return

    try:
        _detector = cv2.FaceDetectorYN_create(str(YUNET_PATH), "", (320, 320), 0.6)
    except Exception as exc:
        logger.error("Failed to load YuNet face detector: %s", exc)
        return

    if SFACE_PATH.exists():
        try:
            _recognizer = cv2.FaceRecognizerSF_create(str(SFACE_PATH), "")
        except Exception as exc:
            logger.warning("Could not initialize SFace: %s", exc)

    # Compute reference embeddings if reference images exist
    if CHARACTERS_DIR.exists() and _recognizer is not None:
        _lucia_embeds.clear()
        _jason_embeds.clear()
        for p in sorted(CHARACTERS_DIR.glob("*.jpg")):
            stem = p.stem.lower()
            img = cv2.imread(str(p))
            if img is None:
                continue
            h, w, _ = img.shape
            _detector.setInputSize((w, h))
            _, faces = _detector.detect(img)
            if faces is None or len(faces) == 0:
                continue
            
            if "lucia_jason" in stem and len(faces) >= 2:
                # Face on the left is Lucia, face on the right is Jason
                sorted_by_x = sorted(faces, key=lambda f: f[0])
                aligned_lucia = _recognizer.alignCrop(img, sorted_by_x[0])
                aligned_jason = _recognizer.alignCrop(img, sorted_by_x[1])
                _lucia_embeds.append(_recognizer.feature(aligned_lucia))
                _jason_embeds.append(_recognizer.feature(aligned_jason))
            elif "lucia" in stem:
                aligned = _recognizer.alignCrop(img, faces[0])
                _lucia_embeds.append(_recognizer.feature(aligned))
            elif "jason" in stem:
                aligned = _recognizer.alignCrop(img, faces[0])
                _jason_embeds.append(_recognizer.feature(aligned))

    logger.info("Initialized Character Tracker with %d Lucia and %d Jason embeddings.", len(_lucia_embeds), len(_jason_embeds))

def identify_face(img: np.ndarray, face_box: np.ndarray) -> str:
    """Identify if a detected face belongs to Lucia, Jason, or unknown."""
    if _recognizer is None:
        return "character"

    aligned = _recognizer.alignCrop(img, face_box)
    feat = _recognizer.feature(aligned)

    max_lucia = max([_recognizer.match(feat, ref, cv2.FaceRecognizerSF_FR_COSINE) for ref in _lucia_embeds], default=0.0)
    max_jason = max([_recognizer.match(feat, ref, cv2.FaceRecognizerSF_FR_COSINE) for ref in _jason_embeds], default=0.0)

    if max_lucia > 0.30 and max_lucia > max_jason:
        return "Lucia"
    elif max_jason > 0.30 and max_jason > max_lucia:
        return "Jason"
    return "character"

def analyze_clip_framing(
    video_path: Path,
    start_sec: float,
    duration_sec: float,
    num_samples: int = 5
) -> dict[str, Any]:
    """
    Sample frames across the clip and determine whether to use:
    - 'smart_crop' (Style 1: Full-screen 9:16 following active character)
    - 'stacked_split' (Style 3: Top/bottom 9:16 split when both characters are far apart)
    """
    init_tracker()

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened() or _detector is None:
        return {
            "framing_mode": "smart_crop",
            "crop_x_norm": 0.5,
            "reason": "Default center crop (tracker inactive)"
        }

    total_video_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    video_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
    video_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080

    start_frame = int(start_sec * fps)
    clip_frames = int(duration_sec * fps)

    step = max(1, clip_frames // (num_samples + 1))
    sample_indices = [start_frame + step * (i + 1) for i in range(num_samples)]

    split_votes = 0
    crop_x_positions = []
    detected_summaries = []

    # Bounding threshold: in a 16:9 video, 9:16 is width = H * 9/16 = 1080 * 0.5625 = 607.5px.
    # If two characters are separated by > 30% of screen width (~576px), they cannot fit together.
    separation_threshold = video_w * 0.30

    char1_x = None
    char2_x = None

    for f_idx in sample_indices:
        if f_idx >= total_video_frames:
            break
        cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
        ret, frame = cap.read()
        if not ret or frame is None:
            continue

        _detector.setInputSize((video_w, video_h))
        _, faces = _detector.detect(frame)
        if faces is None or len(faces) == 0:
            continue

        # Sort faces by size (width * height) descending
        sorted_faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)

        if len(sorted_faces) >= 2:
            # Check horizontal distance between top 2 largest faces
            f1 = sorted_faces[0]
            f2 = sorted_faces[1]
            c1_center = f1[0] + f1[2] / 2
            c2_center = f2[0] + f2[2] / 2
            dist = abs(c1_center - c2_center)

            if dist > separation_threshold:
                split_votes += 1
                char1_x = min(c1_center, c2_center) # Left character
                char2_x = max(c1_center, c2_center) # Right character
                detected_summaries.append(f"2 characters separated by {int(dist)}px (> threshold {int(separation_threshold)}px)")
            else:
                avg_x = (c1_center + c2_center) / 2
                crop_x_positions.append(avg_x / video_w)
                detected_summaries.append(f"2 characters close ({int(dist)}px apart) -> Centered at X={int(avg_x)}")
        else:
            # Single character
            f1 = sorted_faces[0]
            c_center = f1[0] + f1[2] / 2
            crop_x_positions.append(c_center / video_w)
            detected_summaries.append(f"1 character centered at X={int(c_center)}")

    cap.release()

    # Decision rule:
    # If >= 40% of sampled frames show both characters separated far apart -> stacked_split (Style 3)
    if split_votes >= max(1, int(num_samples * 0.40)):
        norm1 = (char1_x / video_w) if char1_x is not None else 0.3
        norm2 = (char2_x / video_w) if char2_x is not None else 0.7
        return {
            "framing_mode": "stacked_split",
            "char1_x_norm": norm1,
            "char2_x_norm": norm2,
            "reason": f"Both characters detected far apart across frames ({split_votes}/{num_samples} frames) -> Auto-switched to Style 3 Stacked Split-Screen."
        }

    # Otherwise Style 1: Full-Screen Smart Crop
    if crop_x_positions:
        median_x = float(np.median(crop_x_positions))
        # Clamp so 9:16 box never extends outside 16:9 frame
        # Crop width ratio in 16:9 is (9/16)/(16/9) = 0.5625 / 1.777 = 0.3164
        half_crop = 0.3164 / 2 # ~0.158
        clamped_x = min(1.0 - half_crop, max(half_crop, median_x))
        return {
            "framing_mode": "smart_crop",
            "crop_x_norm": clamped_x,
            "reason": f"Smart character auto-framing centered on active character (X={int(clamped_x*100)}%)."
        }

    return {
        "framing_mode": "smart_crop",
        "crop_x_norm": 0.5,
        "reason": "No character faces detected in sample frames -> Defaulted to centered 9:16 crop."
    }
