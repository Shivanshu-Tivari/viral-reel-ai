import cv2
import logging
import numpy as np
import subprocess
from pathlib import Path
from typing import List, Tuple, Optional, Dict, Any
from app.config import settings
from app.utils.ffmpeg_utils import find_ffmpeg, get_video_metadata, render_blurred_background_916

logger = logging.getLogger(__name__)

def detect_faces_and_track_speaker(
    video_path: str,
    start_time: float,
    duration: float,
    source_width: int,
    source_height: int,
    sample_rate_fps: int = 4
) -> Tuple[bool, List[float]]:
    """
    Detect the main speaker's horizontal center (X) throughout the clip duration.
    Uses MediaPipe Face Detection if available, otherwise OpenCV Haar/HOG fallback.
    Returns:
        (has_faces, smoothed_center_x_list)
        where smoothed_center_x_list contains normalized X values [0.0 - 1.0].
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return False, []

    video_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    start_frame = int(start_time * video_fps)
    total_clip_frames = int(duration * video_fps)
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

    frame_interval = max(1, int(video_fps / sample_rate_fps))
    raw_centers: List[float] = []

    # Attempt MediaPipe
    mp_face_detector = None
    try:
        import mediapipe as mp
        mp_face_detector = mp.solutions.face_detection.FaceDetection(
            model_selection=1, # 0 for short-range, 1 for full-range/wide
            min_detection_confidence=0.5
        )
    except Exception as e:
        logger.info(f"MediaPipe face detection unavailable ({e}). Using OpenCV face detector.")

    # OpenCV fallback cascade
    cv_cascade = None
    if mp_face_detector is None:
        try:
            cv_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        except Exception:
            pass

    num_samples = min(25, max(5, int(duration * sample_rate_fps)))
    sample_times = [start_time + (duration * i / max(1, num_samples - 1)) for i in range(num_samples)]

    last_known_center = 0.5
    sampled_frames_count = 0
    frames_with_faces_count = 0
    total_detected_faces_count = 0
    face_height_ratios = []

    for t in sample_times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
        ret, frame = cap.read()
        if not ret or frame is None:
            continue

        sampled_frames_count += 1
        h, w = frame.shape[:2]

        # Fast downscale for real-time face detection on high-res / 4K frames
        if w > 640:
            scale = 640.0 / w
            det_w = 640
            det_h = int(h * scale)
            detect_frame = cv2.resize(frame, (det_w, det_h), interpolation=cv2.INTER_AREA)
        else:
            det_w = w
            det_h = h
            detect_frame = frame

        detected_x = None
        frame_face_count = 0
        best_h_ratio = 0.0

        if mp_face_detector is not None:
            rgb_frame = cv2.cvtColor(detect_frame, cv2.COLOR_BGR2RGB)
            results = mp_face_detector.process(rgb_frame)
            if results.detections:
                frame_face_count = len(results.detections)
                best_area = 0
                for det in results.detections:
                    bbox = det.location_data.relative_bounding_box
                    area = bbox.width * bbox.height
                    if area > best_area:
                        best_area = area
                        best_h_ratio = bbox.height
                        detected_x = bbox.xmin + (bbox.width / 2.0)
        elif cv_cascade is not None:
            gray = cv2.cvtColor(detect_frame, cv2.COLOR_BGR2GRAY)
            faces = cv_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=4, minSize=(30, 30))
            if len(faces) > 0:
                frame_face_count = len(faces)
                best_w_det = 0
                for (fx, fy, fw_det, fh_det) in faces:
                    if fw_det > best_w_det:
                        best_w_det = fw_det
                        best_h_ratio = fh_det / float(det_h)
                        detected_x = (fx + (fw_det / 2.0)) / float(det_w)

        if detected_x is not None:
            frames_with_faces_count += 1
            total_detected_faces_count += frame_face_count
            face_height_ratios.append(best_h_ratio)
            detected_x = max(0.1, min(0.9, detected_x))
            last_known_center = detected_x
        raw_centers.append(last_known_center)

    cap.release()
    if mp_face_detector is not None:
        mp_face_detector.close()

    if not raw_centers or sampled_frames_count == 0:
        return False, []

    # Face detection criteria:
    # 1. Real face detected in at least 25% of sampled frames (avoids gameplay false positives)
    min_required_frames = max(2, int(sampled_frames_count * 0.25))
    has_faces = frames_with_faces_count >= min_required_frames

    # 2. Multiple faces check (if average faces per frame > 1.5, group scene -> use blurred background)
    if has_faces and frames_with_faces_count > 0:
        avg_faces = total_detected_faces_count / float(frames_with_faces_count)
        if avg_faces > 1.5:
            logger.info(f"Multiple speakers/faces detected (avg: {avg_faces:.2f}). Falling back to blurred layout.")
            has_faces = False

    # 3. Safe face zoom limit: face should never exceed 45% of frame height (extreme zoom avoidance)
    if has_faces and face_height_ratios:
        max_h_ratio = max(face_height_ratios)
        if max_h_ratio > 0.45:
            logger.info(f"Face bounding box height ({max_h_ratio:.2f}) exceeds safe 45% limit. Using blurred background layout.")
            has_faces = False

    # Apply exponential moving average (EMA) for smooth camera panning
    smoothed = []
    alpha = 0.25  # smoothing factor (0.1 = very slow pan, 0.4 = fast follow)
    curr = raw_centers[0]
    for val in raw_centers:
        curr = (alpha * val) + ((1.0 - alpha) * curr)
        smoothed.append(round(curr, 4))

    return has_faces, smoothed

def render_vertical_crop_with_face_tracking(
    source_path: str,
    start_time: float,
    duration: float,
    output_path: str,
    smoothed_center_x: float, # Average target center X
    target_width: int = 1080,
    target_height: int = 1920,
    fps: int = 30,
    codec: str = "libx264"
) -> bool:
    """
    Renders the 9:16 vertical crop maintaining the speaker center X.
    """
    meta = get_video_metadata(source_path)
    src_w = meta.get("width", 1920)
    src_h = meta.get("height", 1080)

    # 9:16 crop box calculation from source
    # For horizontal video (e.g. 1920x1080):
    desired_crop_h = src_h
    desired_crop_w = int(src_h * (9.0 / 16.0))

    if desired_crop_w > src_w:
        desired_crop_w = src_w
        desired_crop_h = int(src_w * (16.0 / 9.0))

    # Boundary safety check: if desired crop exceeds source dimensions, fallback to blurred background
    if desired_crop_w > src_w or desired_crop_h > src_h:
        logger.info(f"Source aspect ratio {src_w}x{src_h} cannot be safely direct-cropped to 9:16. Using blurred background layout.")
        return render_blurred_background_916(source_path, start_time, duration, output_path, target_width, target_height, fps, codec)

    # Center crop around smoothed_center_x
    target_px_x = int(src_w * smoothed_center_x)
    crop_x = target_px_x - (desired_crop_w // 2)
    # Clamp so crop box does not exceed video boundaries
    crop_x = max(0, min(src_w - desired_crop_w, crop_x))
    crop_y = max(0, (src_h - desired_crop_h) // 2)

    ffmpeg_exe = find_ffmpeg()
    filter_str = f"crop={desired_crop_w}:{desired_crop_h}:{crop_x}:{crop_y},scale={target_width}:{target_height},setsar=1"

    cmd = [
        ffmpeg_exe,
        "-y",
        "-ss", str(start_time),
        "-t", str(duration),
        "-i", source_path,
        "-vf", filter_str,
        "-aspect", "9:16",
        "-metadata:s:v:0", "rotate=0",
        "-c:v", codec,
        "-preset", "fast",
        "-crf", "20",
        "-c:a", "aac",
        "-b:a", "192k",
        "-r", str(fps),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        output_path
    ]

    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"Render vertical crop failed: {e.stderr.decode('utf-8', errors='ignore')}")
        return False

def render_split_screen_916(
    source_path: str,
    start_time: float,
    duration: float,
    output_path: str,
    target_width: int = 1080,
    target_height: int = 1920,
    fps: int = 30,
    codec: str = "libx264"
) -> bool:
    """
    Renders 9:16 vertical split screen (1080x1920):
    Top pane (1080x960): Center zoom crop on speaker/action
    Bottom pane (1080x960): Wide context scaled to fit
    """
    ffmpeg_exe = find_ffmpeg()
    pane_h = target_height // 2  # 960

    filter_complex = (
        f"[0:v]split=2[top_in][bottom_in];"
        f"[top_in]scale={target_width}:{pane_h}:force_original_aspect_ratio=increase,crop={target_width}:{pane_h}[top];"
        f"[bottom_in]scale={target_width}:{pane_h}:force_original_aspect_ratio=decrease,pad={target_width}:{pane_h}:(ow-iw)/2:(oh-ih)/2:black[bottom];"
        f"[top][bottom]vstack=inputs=2,setsar=1[outv]"
    )

    cmd = [
        ffmpeg_exe, "-y",
        "-ss", str(start_time),
        "-t", str(duration),
        "-i", source_path,
        "-filter_complex", filter_complex,
        "-map", "[outv]",
        "-map", "0:a?",
        "-aspect", "9:16",
        "-metadata:s:v:0", "rotate=0",
        "-c:v", codec,
        "-preset", "fast",
        "-crf", "20",
        "-c:a", "aac",
        "-b:a", "192k",
        "-r", str(fps),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        output_path
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"Render split screen failed: {e.stderr.decode('utf-8', errors='ignore')}")
        return False

def process_vertical_clip(
    source_path: str,
    start_time: float,
    duration: float,
    output_path: str,
    crop_mode: str = "auto_face", # auto_face, face_crop, blur_background, split
    target_width: int = 1080,
    target_height: int = 1920,
    fps: int = 30,
    codec: str = "libx264"
) -> Tuple[bool, str]:
    """
    Orchestrate vertical 9:16 rendering with 4 distinct layout modes:
    1. 'auto' / 'auto_face': Runs face tracking.
       - Exactly 1 face detected -> speaker zoom+crop.
       - No face or multiple faces -> blurred background.
    2. 'face_crop': Speaker zoom & crop (centers on face if found, otherwise centers video).
    3. 'blur_background' / 'blurred_background': Centered 16:9 original over blurred background.
    4. 'split': Vertical split screen (stacked top/bottom 1080x960 panes).
    """
    meta = get_video_metadata(source_path)
    src_w = meta.get("width", 1920)
    src_h = meta.get("height", 1080)

    # If user selected split mode
    if crop_mode == "split":
        logger.info("Using split-screen vertical layout (stacked 1080x960 panes).")
        ok = render_split_screen_916(source_path, start_time, duration, output_path, target_width, target_height, fps, codec)
        return ok, "split_screen"

    # If user selected blurred background explicitly
    if crop_mode in ("blur_background", "blurred_background"):
        logger.info("Using blurred-background layout.")
        ok = render_blurred_background_916(source_path, start_time, duration, output_path, target_width, target_height, fps, codec)
        return ok, "blurred_background"

    # Check if source is already vertical (e.g. 9:16)
    if src_w < src_h and abs((src_w / src_h) - (9.0 / 16.0)) < 0.1:
        ffmpeg_exe = find_ffmpeg()
        cmd = [
            ffmpeg_exe, "-y",
            "-ss", str(start_time),
            "-t", str(duration),
            "-i", source_path,
            "-vf", f"scale={target_width}:{target_height}",
            "-c:v", codec, "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-r", str(fps), "-pix_fmt", "yuv420p",
            output_path
        ]
        try:
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            return True, "already_vertical"
        except Exception:
            pass

    # Face tracking for auto or face_crop
    has_face, smoothed_centers = detect_faces_and_track_speaker(
        source_path, start_time, duration, src_w, src_h
    )

    if crop_mode == "face_crop":
        avg_center = float(np.mean(smoothed_centers)) if (has_face and smoothed_centers) else 0.5
        logger.info(f"Face crop mode: Centering camera at normalized X={avg_center:.2f}")
        ok = render_vertical_crop_with_face_tracking(
            source_path, start_time, duration, output_path, avg_center,
            target_width, target_height, fps, codec
        )
        if ok:
            return True, "face_tracked"

    if crop_mode in ("auto_face", "auto"):
        # Auto mode: zoom+crop when 1 face detected, blurred background only when no single face
        if has_face and smoothed_centers:
            avg_center = float(np.mean(smoothed_centers))
            logger.info(f"Speaker detected! Centering 9:16 camera at normalized X={avg_center:.2f}")
            ok = render_vertical_crop_with_face_tracking(
                source_path, start_time, duration, output_path, avg_center,
                target_width, target_height, fps, codec
            )
            if ok:
                return True, "face_tracked"

    # Fallback to blurred-background layout
    logger.info("Using blurred-background layout (original video centered over blurred zoomed copy).")
    ok = render_blurred_background_916(
        source_path, start_time, duration, output_path,
        target_width, target_height, fps, codec
    )
    return ok, "blurred_background"
