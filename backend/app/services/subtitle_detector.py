import logging
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from app.utils.ffmpeg_utils import find_ffmpeg

logger = logging.getLogger(__name__)

SOURCE_HAS_TEXT_NOTICE = (
    "This video already has text on screen, so subtitles are off to avoid overlap. "
    "You can turn them on."
)
MUSIC_LYRIC_NOTICE = "Subtitles from songs are often inaccurate"

_OCR_ENGINE: Any = None
_OCR_BACKEND: Optional[str] = None


def _get_ocr_engine():
    """Lazy-load a lightweight OCR engine (RapidOCR ONNX, EasyOCR, or pytesseract)."""
    global _OCR_ENGINE, _OCR_BACKEND
    if _OCR_BACKEND is not None:
        return _OCR_ENGINE, _OCR_BACKEND

    try:
        from rapidocr_onnxruntime import RapidOCR
        _OCR_ENGINE = RapidOCR()
        _OCR_BACKEND = "rapidocr"
        logger.info("Loaded RapidOCR (ONNX) for source burned-in text detection.")
        return _OCR_ENGINE, _OCR_BACKEND
    except Exception as e:
        logger.debug(f"RapidOCR unavailable: {e}")

    try:
        import easyocr
        _OCR_ENGINE = easyocr.Reader(["en", "hi"], gpu=False, verbose=False)
        _OCR_BACKEND = "easyocr"
        logger.info("Loaded EasyOCR for source burned-in text detection.")
        return _OCR_ENGINE, _OCR_BACKEND
    except Exception as e:
        logger.debug(f"EasyOCR unavailable: {e}")

    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        _OCR_ENGINE = pytesseract
        _OCR_BACKEND = "tesseract"
        logger.info("Loaded Tesseract OCR for source burned-in text detection.")
        return _OCR_ENGINE, _OCR_BACKEND
    except Exception as e:
        logger.debug(f"Tesseract unavailable: {e}")

    _OCR_BACKEND = "none"
    _OCR_ENGINE = None
    return None, "none"


def _extract_ocr_lines_from_bottom_half(frame_bgr: np.ndarray) -> List[str]:
    """Run OCR strictly on the bottom half of a frame and return readable word lines."""
    engine, backend = _get_ocr_engine()
    if engine is None or frame_bgr is None or frame_bgr.size == 0:
        return []

    h, w = frame_bgr.shape[:2]
    # Inspect bottom half (46%..98%) to capture burned-in captions/lyrics while avoiding top logos
    roi = frame_bgr[int(h * 0.46):int(h * 0.98), :]
    if roi.size == 0:
        return []

    lines: List[str] = []
    try:
        if backend == "rapidocr":
            result, _ = engine(roi)
            for item in result or []:
                if len(item) >= 3:
                    txt = str(item[1]).strip()
                    conf = float(item[2] or 0.0)
                    # Require >= 3 alphabetic chars (English or Devanagari) so HUD numbers don't trigger
                    if conf >= 0.55 and len(re.findall(r"[A-Za-z\u0900-\u097F]", txt)) >= 3:
                        lines.append(txt)
        elif backend == "easyocr":
            result = engine.readtext(roi)
            for item in result or []:
                if len(item) >= 3:
                    txt = str(item[1]).strip()
                    conf = float(item[2] or 0.0)
                    if conf >= 0.50 and len(re.findall(r"[A-Za-z\u0900-\u097F]", txt)) >= 3:
                        lines.append(txt)
        elif backend == "tesseract":
            rgb = cv2.cvtColor(roi, cv2.COLOR_BGR2RGB)
            txt_raw = engine.image_to_string(rgb)
            for ln in txt_raw.splitlines():
                ln = ln.strip()
                if len(re.findall(r"[A-Za-z\u0900-\u097F]", ln)) >= 3:
                    lines.append(ln)
    except Exception as e:
        logger.debug(f"Frame OCR inspection error: {e}")

    return lines


def detect_source_burned_text(
    source_path: Optional[str] = None,
    stream_video_url: Optional[str] = None,
    start_time: float = 0.0,
    duration: float = 0.0,
    num_samples: int = 6,
) -> Dict[str, Any]:
    """
    Sample 5 to 8 frames from the video/range and run OCR on the bottom half.
    If most frames contain readable text, sets source_has_text = True.
    Never raises: fails safely with source_has_text = False.
    """
    out: Dict[str, Any] = {
        "source_has_text": False,
        "frames_checked": 0,
        "frames_with_text": 0,
        "sample_texts": [],
    }
    engine, _ = _get_ocr_engine()
    if engine is None:
        return out

    num_samples = max(5, min(8, int(num_samples)))
    eff_dur = max(4.0, float(duration or 30.0))
    margin = min(1.5, eff_dur * 0.1)
    span = max(1.0, eff_dur - 2 * margin)
    timestamps = [
        round(float(start_time) + margin + (i + 0.5) * (span / num_samples), 2)
        for i in range(num_samples)
    ]

    frames_checked = 0
    frames_with_text = 0
    sample_texts: List[str] = []

    if source_path and os.path.exists(source_path):
        cap = cv2.VideoCapture(source_path)
        try:
            if cap.isOpened():
                for ts in timestamps:
                    cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        continue
                    frames_checked += 1
                    detected = _extract_ocr_lines_from_bottom_half(frame)
                    if detected:
                        frames_with_text += 1
                        sample_texts.extend(detected[:2])
        finally:
            cap.release()
    elif stream_video_url:
        ffmpeg_exe = find_ffmpeg()
        for ts in timestamps:
            try:
                cmd = [
                    ffmpeg_exe,
                    "-hide_banner",
                    "-loglevel", "error",
                    "-ss", f"{ts:.2f}",
                    "-i", stream_video_url,
                    "-frames:v", "1",
                    "-f", "image2pipe",
                    "-vcodec", "mjpeg",
                    "pipe:1",
                ]
                res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=12)
                if res.returncode == 0 and res.stdout:
                    arr = np.frombuffer(res.stdout, dtype=np.uint8)
                    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                    if frame is not None:
                        frames_checked += 1
                        detected = _extract_ocr_lines_from_bottom_half(frame)
                        if detected:
                            frames_with_text += 1
                            sample_texts.extend(detected[:2])
            except Exception as e:
                logger.debug(f"Remote frame OCR grab skipped at {ts}s: {e}")

    source_has_text = frames_checked >= 3 and frames_with_text >= max(3, (frames_checked + 1) // 2)
    out.update({
        "source_has_text": source_has_text,
        "frames_checked": frames_checked,
        "frames_with_text": frames_with_text,
        "sample_texts": sample_texts[:8],
    })
    logger.info(
        f"Source burned-in text OCR: source_has_text={source_has_text} "
        f"({frames_with_text}/{frames_checked} bottom-half frames had text)"
    )
    return out


def detect_music_lyric_video(
    audio_path: Optional[str] = None,
    stream_audio_url: Optional[str] = None,
    source_title: str = "",
    start_time: float = 0.0,
    duration: float = 0.0,
) -> Dict[str, Any]:
    """
    Compute speech ratio from VAD over an audio sample to detect mostly-music / lyric videos.
    """
    result: Dict[str, Any] = {
        "is_music_video": False,
        "speech_ratio": None,
        "vad_checked": False,
    }
    temp_sample: Optional[str] = None
    target_audio = audio_path if (audio_path and os.path.exists(audio_path)) else None

    try:
        if not target_audio and stream_audio_url:
            ffmpeg_exe = find_ffmpeg()
            fd, temp_sample = tempfile.mkstemp(suffix=".mp3")
            os.close(fd)
            sample_len = min(45.0, max(15.0, float(duration or 45.0)))
            sample_offset = float(start_time) + max(0.0, (float(duration or sample_len) - sample_len) * 0.35)
            cmd = [
                ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{sample_offset:.2f}", "-t", f"{sample_len:.2f}",
                "-i", stream_audio_url, "-vn", "-ac", "1", "-ar", "16000",
                "-c:a", "libmp3lame", "-b:a", "64k", temp_sample,
            ]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
            if res.returncode == 0 and os.path.exists(temp_sample) and os.path.getsize(temp_sample) > 1000:
                target_audio = temp_sample
        elif not target_audio and source_title:
            # No stream URL available; cannot extract audio sample
            pass

        if target_audio and os.path.exists(target_audio):
            from faster_whisper.audio import decode_audio
            from faster_whisper.vad import VadOptions, get_speech_timestamps

            audio_arr = decode_audio(target_audio, sampling_rate=16000)
            # Analyze up to 60s window for speed
            max_samples = 60 * 16000
            if len(audio_arr) > max_samples:
                mid = (len(audio_arr) - max_samples) // 2
                audio_arr = audio_arr[mid:mid + max_samples]

            total_sec = len(audio_arr) / 16000.0
            if total_sec >= 2.0:
                speech_ts = get_speech_timestamps(
                    audio_arr,
                    vad_options=VadOptions(threshold=0.52, min_speech_duration_ms=250, min_silence_duration_ms=200),
                    sampling_rate=16000,
                )
                speech_sec = sum((seg["end"] - seg["start"]) / 16000.0 for seg in speech_ts)
                ratio = round(speech_sec / total_sec, 3)
                title_lower = (source_title or "").lower()
                lyric_title_hint = any(k in title_lower for k in ("lyric video", "lyrics video", "official audio", "music video", "full song"))
                is_music = ratio < 0.38 or lyric_title_hint
                result.update({
                    "is_music_video": is_music,
                    "speech_ratio": ratio,
                    "vad_checked": True,
                })
                logger.info(
                    f"VAD music/speech ratio: speech_ratio={ratio:.3f}, "
                    f"lyric_title_hint={lyric_title_hint}, is_music_video={is_music}"
                )
    except Exception as e:
        logger.debug(f"Music/VAD check skipped safely: {e}")
    finally:
        if temp_sample and os.path.exists(temp_sample):
            try:
                Path(temp_sample).unlink(missing_ok=True)
            except Exception:
                pass

    return result
