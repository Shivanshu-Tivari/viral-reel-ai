import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger(__name__)

def find_ffmpeg() -> str:
    """Find the path to ffmpeg binary (backend/bin, system, or imageio_ffmpeg)."""
    # 1. Local backend/bin
    local_bin = Path(__file__).resolve().parent.parent.parent / "bin" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if local_bin.exists():
        return str(local_bin)

    # 2. System path
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
        
    # 3. imageio_ffmpeg package
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
        
    return "ffmpeg"

def find_ffprobe() -> str:
    """Find ffprobe binary."""
    exe = shutil.which("ffprobe")
    if exe:
        return exe
        
    local_bin = Path(__file__).resolve().parent.parent.parent / "bin" / ("ffprobe.exe" if os.name == "nt" else "ffprobe")
    if local_bin.exists():
        return str(local_bin)
        
    # Fallback to ffmpeg directory
    ffmpeg_exe = find_ffmpeg()
    ffprobe_candidate = Path(ffmpeg_exe).parent / ("ffprobe.exe" if os.name == "nt" else "ffprobe")
    if ffprobe_candidate.exists():
        return str(ffprobe_candidate)
        
    return "ffprobe"

_HAS_NVENC: Optional[bool] = None

def has_nvenc() -> bool:
    """Check if NVIDIA NVENC hardware encoder is genuinely usable (requires CUDA driver)."""
    global _HAS_NVENC
    if _HAS_NVENC is not None:
        return _HAS_NVENC
        
    ffmpeg_exe = find_ffmpeg()
    try:
        # Test encode a single blank frame with h264_nvenc
        test_cmd = [
            ffmpeg_exe,
            "-f", "lavfi", "-i", "nullsrc=s=64x64:d=0.1",
            "-c:v", "h264_nvenc",
            "-f", "null", "-"
        ]
        res = subprocess.run(test_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=4)
        _HAS_NVENC = (res.returncode == 0)
    except Exception:
        _HAS_NVENC = False
        
    logger.info(f"Hardware acceleration NVENC verified usable: {_HAS_NVENC}")
    return _HAS_NVENC

def get_video_metadata(video_path: str) -> Dict[str, Any]:
    """Extract metadata using ffprobe, with seamless OpenCV fallback."""
    # 1. First try OpenCV (always present and ultra fast)
    try:
        import cv2
        cap = cv2.VideoCapture(video_path)
        if cap.isOpened():
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = float(cap.get(cv2.CAP_PROP_FPS)) or 30.0
            total_frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
            dur = total_frames / fps if fps > 0 else 0.0
            cap.release()
            if w > 0 and h > 0 and dur > 0:
                return {
                    "duration": round(dur, 2),
                    "width": w,
                    "height": h,
                    "fps": round(fps, 2),
                    "format": {}
                }
    except Exception as cv_err:
        logger.debug(f"OpenCV metadata probe: {cv_err}")

    # 2. Try ffprobe
    ffprobe_exe = find_ffprobe()
    cmd = [
        ffprobe_exe,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        video_path
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        data = json.loads(res.stdout)
        
        duration = float(data.get("format", {}).get("duration", 0))
        width = 0
        height = 0
        fps = 30.0
        
        for stream in data.get("streams", []):
            if stream.get("codec_type") == "video":
                width = int(stream.get("width", 0))
                height = int(stream.get("height", 0))
                r_frame_rate = stream.get("r_frame_rate", "30/1")
                try:
                    num, den = map(int, r_frame_rate.split("/"))
                    fps = num / den if den != 0 else 30.0
                except Exception:
                    fps = 30.0
                break
                
        return {
            "duration": duration,
            "width": width,
            "height": height,
            "fps": round(fps, 2),
            "format": data.get("format", {})
        }
    except Exception as e:
        logger.warning(f"ffprobe failed for {video_path}: {e}")
        return {"duration": 0.0, "width": 1920, "height": 1080, "fps": 30.0}

def extract_audio_for_transcription(video_path: str, output_wav_path: str) -> bool:
    """Extract 16kHz mono audio as WAV for Whisper."""
    ffmpeg_exe = find_ffmpeg()
    cmd = [
        ffmpeg_exe,
        "-y",
        "-i", video_path,
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "16000",
        "-ac", "1",
        output_wav_path
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"Audio extraction failed: {e.stderr.decode('utf-8', errors='ignore')}")
        return False

def render_blurred_background_916(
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
    Create a 9:16 vertical video with blurred background fallback:
    Background: source zoomed and cropped to 9:16, blurred heavily with boxblur.
    Foreground: original aspect ratio centered over the blurred background with a soft drop shadow.
    """
    ffmpeg_exe = find_ffmpeg()
    
    # Filter complex explanation:
    # 1. Split input into [bg] and [fg]
    # 2. [bg] scaled to cover 9:16, cropped, blurred with boxblur=15:5
    # 3. [fg] scaled to fit width target_width while preserving aspect ratio
    # 4. Overlay [fg] onto [bg] centered vertically
    filter_complex = (
        f"[0:v]split=2[bg_in][fg_in];"
        f"[bg_in]scale={target_width}:{target_height}:force_original_aspect_ratio=increase,"
        f"crop={target_width}:{target_height},"
        f"boxblur=luma_radius=min(h\\,w)/20:luma_power=2[bg];"
        f"[fg_in]scale={target_width}:-2[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[outv]"
    )
    
    cmd = [
        ffmpeg_exe,
        "-y",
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
        output_path
    ]
    
    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"Render blurred background failed: {e.stderr.decode('utf-8', errors='ignore')}")
        return False
