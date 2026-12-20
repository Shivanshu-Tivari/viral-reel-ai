import os
import shutil
import logging
import subprocess
import zipfile
from pathlib import Path
from typing import Optional, Dict, Any, List
from app.config import settings
from app.utils.ffmpeg_utils import find_ffmpeg, has_nvenc

logger = logging.getLogger(__name__)

RESOLUTION_PRESETS = {
    "720p": (720, 1280),
    "1080p": (1080, 1920),
    "4K": (2160, 3840),
    "720x1280": (720, 1280),
    "1080x1920": (1080, 1920),
    "2160x3840": (2160, 3840)
}

def burn_subtitles_and_export(
    input_clip_path: str,
    ass_subtitle_path: Optional[str],
    output_path: str,
    resolution: str = "1080x1920",
    fps: int = 30,
    format_codec: str = "h264", # h264, h265
    enable_ai_upscale: bool = False,
    cancel_event: Optional[Any] = None,
) -> bool:
    """
    Burn in ASS subtitles and encode to target resolution and format.
    Transparently notes that 4K requires >= 4K source for genuine fidelity.
    """
    ffmpeg_exe = find_ffmpeg()
    target_w, target_h = RESOLUTION_PRESETS.get(resolution, (1080, 1920))

    filters = []
    
    # 1. Scaling / Upscaling with strict SAR 1:1
    if enable_ai_upscale:
        # High quality Lanczos scale + subtle unsharp mask
        filters.append(f"scale={target_w}:{target_h}:flags=lanczos,setsar=1")
        filters.append("unsharp=luma_msize_x=5:luma_msize_y=5:luma_amount=0.8")
    else:
        filters.append(f"scale={target_w}:{target_h},setsar=1")

    # 2. Burn subtitles with libass + explicit bundled fontsdir (only once, and only if Dialogue events exist)
    if ass_subtitle_path and Path(ass_subtitle_path).exists():
        try:
            ass_txt = Path(ass_subtitle_path).read_text(encoding="utf-8", errors="ignore")
        except Exception:
            ass_txt = ""
        if "Dialogue:" in ass_txt:
            clean_ass = str(Path(ass_subtitle_path).resolve()).replace("\\", "/").replace(":", "\\:")
            fonts_dir = (Path(__file__).resolve().parent.parent.parent / "fonts").resolve()
            if fonts_dir.is_dir():
                clean_fonts = str(fonts_dir).replace("\\", "/").replace(":", "\\:")
                filters.append(f"subtitles='{clean_ass}':fontsdir='{clean_fonts}'")
            else:
                filters.append(f"subtitles='{clean_ass}'")

    filter_complex = ",".join(filters)

    # Codec selection: hardware NVENC if available, else CPU
    use_nvenc = has_nvenc()
    if format_codec == "h265":
        v_codec = "hevc_nvenc" if use_nvenc else "libx265"
    else:
        v_codec = "h264_nvenc" if use_nvenc else "libx264"

    cmd = [
        ffmpeg_exe,
        "-y",
        "-i", input_clip_path,
        "-vf", filter_complex,
        "-aspect", "9:16",
        "-metadata:s:v:0", "rotate=0",
        "-c:v", v_codec,
        "-preset", "fast",
        "-crf", "19",
        "-c:a", "aac",
        "-b:a", "192k",
        "-r", str(fps),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        output_path
    ]

    try:
        logger.info(f"Rendering final clip with codec {v_codec} to {resolution} @ {fps}fps...")
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"FFmpeg render failed: {e.stderr.decode('utf-8', errors='ignore')}")
        # Fallback to pure CPU libx264 if NVENC failed
        if v_codec in ("h264_nvenc", "hevc_nvenc"):
            logger.info("Retrying render with CPU libx264 fallback...")
            cmd[cmd.index("-c:v") + 1] = "libx264"
            try:
                subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
                return True
            except Exception as e2:
                logger.error(f"CPU fallback also failed: {e2}")
        return False

def generate_thumbnail(video_path: str, output_thumb_path: str, timestamp: float = 2.5) -> bool:
    """Generate high-res 9:16 poster thumbnail for clip preview, avoiding dark opening frames."""
    ffmpeg_exe = find_ffmpeg()
    for seek_ts in [timestamp, timestamp + 2.5, timestamp + 5.0, 1.5]:
        cmd = [
            ffmpeg_exe,
            "-y",
            "-ss", str(max(0.5, seek_ts)),
            "-i", video_path,
            "-vframes", "1",
            "-q:v", "2",
            output_thumb_path
        ]
        try:
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            try:
                import cv2
                img = cv2.imread(output_thumb_path)
                if img is not None and img.mean() > 18:
                    return True
            except Exception:
                return True
        except Exception as e:
            logger.warning(f"Thumbnail generation attempt at {seek_ts}s: {e}")
    return Path(output_thumb_path).exists()

def package_clips_zip(job_id: str, clip_paths: List[str], zip_output_path: str) -> bool:
    """Package all generated clips into a single ZIP archive for one-click bulk download."""
    try:
        with zipfile.ZipFile(zip_output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for idx, p in enumerate(clip_paths, 1):
                f_path = Path(p)
                if f_path.exists():
                    if f_path.name.startswith("Part-"):
                        arcname = f_path.name
                    else:
                        arcname = f"ViralReel_Short_{idx:02d}_{f_path.name}"
                    zf.write(f_path, arcname=arcname)
        return True
    except Exception as e:
        logger.error(f"ZIP archive creation failed: {e}")
        return False
