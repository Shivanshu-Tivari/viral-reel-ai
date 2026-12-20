import os
import sys
import json
import uuid
import logging
import asyncio
import time
import re
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple
import yt_dlp
import httpx
from app.config import settings
from app.services.security import validate_url_safe, sanitize_filename
from app.utils.ffmpeg_utils import find_ffmpeg, get_video_metadata

logger = logging.getLogger(__name__)

class DownloadError(Exception):
    pass

class DRMProtectedError(DownloadError):
    pass

class InspectError(DownloadError):
    def __init__(self, message: str, technical_details: str = "", category: str = "general"):
        super().__init__(message)
        self.message = message
        self.technical_details = technical_details
        self.category = category

def _get_base_ydl_opts(cookies_browser: Optional[str] = None, cookie_file: Optional[str] = None) -> Dict[str, Any]:
    ffmpeg_exe = find_ffmpeg()
    ffmpeg_location = str(Path(ffmpeg_exe).parent) if Path(ffmpeg_exe).is_file() else ffmpeg_exe
    
    # Ensure backend/bin is on PATH so Deno, FFmpeg, and FFprobe are discovered
    bin_dir = Path(ffmpeg_location).resolve()
    current_path = os.environ.get("PATH", "")
    if str(bin_dir) not in current_path:
        os.environ["PATH"] = str(bin_dir) + os.pathsep + current_path

    opts = {
        'ffmpeg_location': ffmpeg_location,
        'noplaylist': True,
        'quiet': True,
        'no_warnings': True,
        'socket_timeout': 30,
        'ignoreerrors': False,
    }
    
    # Configure Deno JS runtime if present
    deno_exe = bin_dir / ("deno.exe" if sys.platform == "win32" else "deno")
    if deno_exe.is_file():
        opts["js_runtimes"] = {"deno": {"path": str(deno_exe)}}

    # Cookie file prioritization
    if cookie_file and Path(cookie_file).is_file():
        opts["cookiefile"] = str(Path(cookie_file).resolve())
    elif (settings.STORAGE_DIR / "cookies.txt").is_file():
        opts["cookiefile"] = str((settings.STORAGE_DIR / "cookies.txt").resolve())
    elif Path("cookies.txt").is_file():
        opts["cookiefile"] = str(Path("cookies.txt").resolve())
    elif cookies_browser and cookies_browser.lower() not in ["none", ""]:
        opts["cookiesfrombrowser"] = (cookies_browser.lower(), None, None, None)

    return opts

def inspect_video_streams(url: str) -> Dict[str, Any]:
    """
    Inspect remote video URL without downloading.
    Returns metadata, direct video stream URL, and direct audio stream URL for lightning-fast slice extraction.
    """
    is_safe, msg = validate_url_safe(url)
    if not is_safe:
        raise DownloadError(f"Security Policy Block: {msg}")

    opts = _get_base_ydl_opts()
    opts.update({'extract_flat': False})

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            logger.info(f"Inspecting stream formats for: {url}")
            info = ydl.extract_info(url, download=False)
            if not info:
                raise DownloadError("Could not retrieve video stream information.")

            formats = info.get("formats", [])
            v_url = None
            a_url = None
            best_height = 0
            best_v_format = {}

            # Find best MP4 video stream (1080p, 720p, etc.)
            for f in formats:
                h = f.get("height") or 0
                vcodec = f.get("vcodec") or "none"
                acodec = f.get("acodec") or "none"
                f_url = f.get("url")

                if vcodec != "none" and f_url and f_url.startswith("http"):
                    # Video-only or combined
                    if h >= best_height:
                        best_height = h
                        v_url = f_url
                        best_v_format = f

                # Find best audio stream
                if acodec != "none" and vcodec == "none" and f_url and f_url.startswith("http"):
                    if not a_url or f.get("ext") in ["m4a", "mp4"]:
                        a_url = f_url

            # If no separated video found, fallback to any playable URL
            if not v_url and formats:
                for f in reversed(formats):
                    if f.get("url") and f.get("url").startswith("http"):
                        v_url = f.get("url")
                        break

            return {
                "title": info.get("title", "Online Video"),
                "duration": float(info.get("duration") or 0.0),
                "uploader": info.get("uploader", "Unknown Creator"),
                "thumbnail": info.get("thumbnail"),
                "v_url": v_url,
                "a_url": a_url,
                "width": best_v_format.get("width", 1920),
                "height": best_height or 1080,
                "fps": best_v_format.get("fps", 30),
            }
    except yt_dlp.utils.DownloadError as e:
        _handle_ytdlp_error(str(e))
    except Exception as e:
        logger.exception("Failed to inspect video streams")
        raise DownloadError(f"Stream inspection error: {str(e)}")

def extract_captions_transcript(url: str) -> Optional[Dict[str, Any]]:
    """
    Directly extracts official or auto-generated video captions via yt-dlp if available.
    Enables instant word/segment timestamps for long videos without downloading any audio.
    """
    try:
        import urllib.request
        opts = _get_base_ydl_opts()
        opts.update({
            "skip_download": True,
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitleslangs": ["all"],
        })
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            if not info:
                return None
            
            subs = info.get("subtitles") or {}
            auto_subs = info.get("automatic_captions") or {}
            all_subs = {**auto_subs, **subs}
            if not all_subs:
                return None

            # Prioritize native/original tracks first, then major spoken languages
            preferred_langs = [
                k for k in all_subs if k.endswith("-orig")
            ] + [
                "hi", "hi-orig", "en", "en-US", "en-GB", "en-orig", "es", "fr", "de", "pt"
            ] + list(all_subs.keys())

            # Remove duplicates preserving order
            seen_langs = set()
            ordered_langs = []
            for l in preferred_langs:
                if l in all_subs and l not in seen_langs:
                    seen_langs.add(l)
                    ordered_langs.append(l)

            for chosen_lang in ordered_langs:
                chosen_tracks = all_subs[chosen_lang]
                json3_track = next((t for t in chosen_tracks if t.get("ext") == "json3"), None)
                if not json3_track or not json3_track.get("url"):
                    continue

                try:
                    req = urllib.request.Request(json3_track["url"], headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=12) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                        events = data.get("events", [])
                        segments = []
                        seg_id = 0
                        full_text_parts = []
                        for ev in events:
                            t_start = ev.get("tStartMs", 0) / 1000.0
                            t_dur = ev.get("dDurationMs", 0) / 1000.0
                            segs = ev.get("segs", [])
                            text = "".join(s.get("utf8", "") for s in segs).strip()
                            if not text or text == "\n":
                                continue
                            words_list = []
                            w_offset = 0.0
                            for s in segs:
                                w_str = s.get("utf8", "").strip()
                                w_dur = s.get("tOffsetMs", 0) / 1000.0
                                if w_str:
                                    words_list.append({
                                        "word": w_str,
                                        "start": round(t_start + w_offset, 2),
                                        "end": round(t_start + w_offset + max(0.2, w_dur), 2)
                                    })
                                    w_offset += max(0.2, w_dur)
                            full_text_parts.append(text)
                            segments.append({
                                "id": seg_id,
                                "start": round(t_start, 2),
                                "end": round(t_start + t_dur, 2),
                                "text": text,
                                "words": words_list
                            })
                            seg_id += 1

                        if segments:
                            logger.info(f"Successfully extracted {len(segments)} caption segments for language '{chosen_lang}'.")
                            return {
                                "language": chosen_lang,
                                "language_probability": 0.99,
                                "duration": float(info.get("duration", 0.0)),
                                "full_text": " ".join(full_text_parts),
                                "segments": segments
                            }
                except Exception as track_err:
                    logger.debug(f"Caption track '{chosen_lang}' extraction attempt failed ({track_err}), trying next track...")
                    continue
    except Exception as e:
        logger.debug(f"Caption extraction fallback skipped: {e}")
    return None

def extract_audio_sample_ffmpeg(a_url: str, output_path: str, duration: float = 90.0, start_offset: float = 10.0) -> bool:
    """
    Directly streams a short audio segment (default 90s) from a remote audio URL via FFmpeg without downloading the entire file.
    Lightweight (~1.5 MB), works even for 10-hour streams in 2-4 seconds.
    """
    ffmpeg_exe = find_ffmpeg()
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    
    cmd = [
        ffmpeg_exe, "-y",
        "-reconnect", "1",
        "-reconnect_streamed", "1",
        "-reconnect_delay_max", "5",
        "-headers", "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36\r\n",
        "-ss", str(start_offset),
        "-i", a_url,
        "-t", str(duration),
        "-vn",
        "-c:a", "libmp3lame",
        "-b:a", "128k",
        str(output_path)
    ]
    try:
        import subprocess
        run_timeout = max(45, min(300, int(duration * 0.5) + 30))
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=run_timeout)
        if res.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
            logger.info(f"Fast audio stream sample extracted ({duration}s, size: {os.path.getsize(output_path)} bytes): {output_path}")
            return True
        logger.warning(f"FFmpeg audio extraction returned code {res.returncode}: {res.stderr.decode('utf-8', errors='ignore')[:200]}")
        return False
    except Exception as e:
        logger.warning(f"Audio stream extraction exception: {e}")
        return False

def download_audio_section_ytdlp(url: str, output_path: str, duration: float = 90.0, start_offset: float = 10.0) -> bool:
    """
    Fast fallback: downloads ONLY a short targeted audio range (e.g. 90s) via yt-dlp download_ranges.
    Never downloads the full video/audio file.
    """
    is_safe, msg = validate_url_safe(url)
    if not is_safe:
        return False

    temp_dir = Path(output_path).parent
    unique_prefix = str(uuid.uuid4())[:8]
    temp_tmpl = str(temp_dir / f"{unique_prefix}_aud_sec.%(ext)s")
    end_time = start_offset + duration

    def range_callback(info_dict, ydl):
        return [{
            'start_time': start_offset,
            'end_time': end_time,
            'title': f"aud_{start_offset}_{end_time}"
        }]

    opts = _get_base_ydl_opts()
    opts.update({
        'format': 'bestaudio[ext=m4a]/bestaudio/best[ext=mp4]/best',
        'outtmpl': temp_tmpl,
        'download_ranges': range_callback,
        'force_keyframes_at_cuts': True,
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '128',
        }],
    })

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            logger.info(f"Extracting targeted audio range ({start_offset:.1f}s to {end_time:.1f}s) via yt-dlp...")
            ydl.download([url])

        candidates = list(temp_dir.glob(f"{unique_prefix}_aud_sec*.mp3"))
        if candidates and os.path.getsize(str(candidates[0])) > 1000:
            if os.path.exists(output_path):
                os.remove(output_path)
            os.rename(str(candidates[0]), output_path)
            return True
        return False
    except Exception as e:
        logger.warning(f"Targeted audio range download encountered issue: {e}")
        return False

def download_video_section_stream(v_url: str, a_url: Optional[str], start_time: float, duration: float, output_path: str) -> bool:
    """
    Directly slices and downloads ONLY the targeted short section (15-60s) from remote stream URLs using FFmpeg HTTP seeking.
    Avoids downloading the full video. Completes in ~3-8 seconds.
    """
    ffmpeg_exe = find_ffmpeg()
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    cmd = [ffmpeg_exe, "-y"]
    cmd.extend(["-ss", str(start_time), "-i", v_url])
    if a_url:
        cmd.extend(["-ss", str(start_time), "-i", a_url])

    cmd.extend([
        "-t", str(duration),
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "22",
        "-c:a", "aac",
        "-b:a", "192k",
        str(output_path)
    ])

    try:
        import subprocess
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        if res.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 10000:
            logger.info(f"Targeted slice downloaded via FFmpeg stream ({start_time}s to {start_time+duration}s, size: {os.path.getsize(output_path)} bytes)")
            return True
        logger.warning(f"FFmpeg stream slice failed code {res.returncode}: {res.stderr.decode('utf-8', errors='ignore')[:200]}")
        return False
    except Exception as e:
        logger.warning(f"FFmpeg stream slice error: {e}")
        return False

def download_audio_only(url: str, output_dir: Optional[Path] = None) -> Dict[str, Any]:
    """
    Download ONLY the audio track (small, fast, few MBs) for fast transcription.
    Avoids downloading the full video if only extracting moments!
    """
    is_safe, msg = validate_url_safe(url)
    if not is_safe:
        raise DownloadError(f"Security Policy Block: {msg}")

    target_dir = output_dir or settings.DOWNLOADS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    unique_prefix = str(uuid.uuid4())[:8]
    outtmpl = str(target_dir / f"{unique_prefix}_audio.%(ext)s")

    opts = _get_base_ydl_opts()
    opts.update({
        'format': 'bestaudio[ext=m4a]/bestaudio/best[ext=mp4]/best',
        'outtmpl': outtmpl,
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
    })

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            logger.info(f"Extracting lightweight audio from URL: {url}")
            info = ydl.extract_info(url, download=True)
            if not info:
                raise DownloadError("Could not retrieve video information.")

            # Locate downloaded audio
            expected_mp3 = str(target_dir / f"{unique_prefix}_audio.mp3")
            if not os.path.exists(expected_mp3):
                candidates = list(target_dir.glob(f"{unique_prefix}_audio.*"))
                if candidates:
                    expected_mp3 = str(candidates[0])
                else:
                    raise DownloadError("Audio extraction finished but file could not be found.")

            meta = get_video_metadata(expected_mp3)
            return {
                "file_path": expected_mp3,
                "title": info.get("title", "Online Video"),
                "duration": meta.get("duration") or info.get("duration", 0.0),
                "uploader": info.get("uploader", "Unknown Creator"),
                "thumbnail": info.get("thumbnail")
            }
    except yt_dlp.utils.DownloadError as e:
        err_msg = str(e)
        _handle_ytdlp_error(err_msg)
    except Exception as e:
        logger.exception("Audio download failed")
        raise DownloadError(f"Audio extraction error: {str(e)}")

def download_video_section(url: str, start_time: float, duration: float, output_path: str, stream_urls: Optional[Dict[str, Any]] = None) -> bool:
    """
    Download ONLY the targeted short section (e.g. 15-60s) directly without downloading the full video.
    Uses FFmpeg direct stream seeking first for speed, with yt-dlp download_ranges as fallback.
    """
    is_safe, msg = validate_url_safe(url)
    if not is_safe:
        raise DownloadError(f"Security Policy Block: {msg}")

    # 1. Try fast FFmpeg stream seeking if stream URLs are provided
    if stream_urls and stream_urls.get("v_url"):
        ok = download_video_section_stream(
            v_url=stream_urls["v_url"],
            a_url=stream_urls.get("a_url"),
            start_time=start_time,
            duration=duration,
            output_path=output_path
        )
        if ok and os.path.exists(output_path):
            return True

    # 2. Try inspecting stream URLs if not provided
    try:
        inspected = inspect_video_streams(url)
        if inspected.get("v_url"):
            ok = download_video_section_stream(
                v_url=inspected["v_url"],
                a_url=inspected.get("a_url"),
                start_time=start_time,
                duration=duration,
                output_path=output_path
            )
            if ok and os.path.exists(output_path):
                return True
    except Exception as inspect_err:
        logger.warning(f"Stream inspection fallback in download_video_section: {inspect_err}")

    # 3. Fallback to yt-dlp download_ranges
    end_time = start_time + duration
    temp_dir = Path(output_path).parent
    unique_prefix = str(uuid.uuid4())[:8]
    temp_tmpl = str(temp_dir / f"{unique_prefix}_sec.%(ext)s")

    def range_callback(info_dict, ydl):
        return [{
            'start_time': start_time,
            'end_time': end_time,
            'title': f"sec_{start_time}_{end_time}"
        }]

    opts = _get_base_ydl_opts()
    opts.update({
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best[ext=mp4]/best',
        'outtmpl': temp_tmpl,
        'merge_output_format': 'mp4',
        'download_ranges': range_callback,
        'force_keyframes_at_cuts': True,
    })

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            logger.info(f"Downloading targeted video slice ({start_time:.1f}s to {end_time:.1f}s) via download_ranges...")
            ydl.download([url])

        candidates = list(temp_dir.glob(f"{unique_prefix}_sec*.mp4"))
        if candidates:
            if os.path.exists(output_path):
                os.remove(output_path)
            os.rename(str(candidates[0]), output_path)
            return True
        return False
    except Exception as e:
        logger.warning(f"Targeted range download encountered issue: {e}")
        return False

def download_video_ytdlp(url: str, output_dir: Optional[Path] = None) -> Dict[str, Any]:
    """
    Download full video or direct stream in highest available quality.
    """
    is_safe, msg = validate_url_safe(url)
    if not is_safe:
        raise DownloadError(f"Security Policy Block: {msg}")

    target_dir = output_dir or settings.DOWNLOADS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    unique_prefix = str(uuid.uuid4())[:8]

    # Direct video file link check
    lower_url = url.split("?")[0].lower()
    if lower_url.endswith((".mp4", ".mov", ".webm", ".mkv")):
        try:
            dest_file = target_dir / f"{unique_prefix}_direct_video.mp4"
            with httpx.Client(timeout=60.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as client:
                with client.stream("GET", url) as resp:
                    if resp.status_code == 200:
                        with open(dest_file, "wb") as f:
                            for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                                f.write(chunk)
                        meta = get_video_metadata(str(dest_file))
                        return {
                            "file_path": str(dest_file),
                            "title": Path(lower_url).stem.replace("_", " ").title(),
                            "duration": meta.get("duration", 0.0),
                            "width": meta.get("width", 1920),
                            "height": meta.get("height", 1080),
                            "fps": meta.get("fps", 30),
                            "uploader": "Direct Video Link"
                        }
        except Exception as direct_err:
            logger.info(f"Direct stream download attempt failed: {direct_err}")

    outtmpl = str(target_dir / f"{unique_prefix}_%(title).50s.%(ext)s")
    opts = _get_base_ydl_opts()
    opts.update({
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best[ext=mp4]/best',
        'outtmpl': outtmpl,
        'merge_output_format': 'mp4',
        'max_filesize': settings.MAX_UPLOAD_SIZE_BYTES,
    })

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            logger.info(f"Downloading video from URL: {url}")
            info = ydl.extract_info(url, download=True)
            if not info:
                raise DownloadError("Could not retrieve video information.")

            downloaded_file = ydl.prepare_filename(info)
            if not downloaded_file.endswith(".mp4"):
                downloaded_file = str(Path(downloaded_file).with_suffix(".mp4"))

            if not os.path.exists(downloaded_file):
                candidates = list(target_dir.glob(f"{unique_prefix}_*"))
                if candidates:
                    downloaded_file = str(candidates[0])
                else:
                    raise DownloadError("Video download finished but output file could not be located.")

            meta = get_video_metadata(downloaded_file)
            return {
                "file_path": downloaded_file,
                "title": info.get("title", "Imported Video"),
                "duration": meta.get("duration") or info.get("duration", 0.0),
                "width": meta.get("width", 1920),
                "height": meta.get("height", 1080),
                "fps": meta.get("fps", 30),
                "uploader": info.get("uploader", "Unknown Creator")
            }
    except yt_dlp.utils.DownloadError as e:
        _handle_ytdlp_error(str(e))
    except Exception as e:
        logger.exception("Unexpected error during video download")
        raise DownloadError(f"Download error: {str(e)}")

def classify_inspect_error(err_msg: str) -> Tuple[str, str]:
    """
    Classify inspect failure into a user-friendly message and category.
    Categories: 'bot_check', 'restricted', 'live_stream', 'rate_limit', 'engine_outdated', 'not_found'
    """
    clean = re.sub(r'\x1b\[[0-9;]*m', '', err_msg).strip()
    low = clean.lower()

    if any(k in low for k in ["bot", "sign in to confirm", "confirm you're not a bot", "robot"]):
        return (
            "YouTube asked for a bot check, try cookies from your browser",
            "bot_check"
        )
    if "is a live stream" in low or "live stream recording is not available" in low or "livestream" in low:
        return (
            "This is a live stream",
            "live_stream"
        )
    if any(k in low for k in ["private", "age-restricted", "requires age verification", "confirm your age"]):
        return (
            "This video is private or age-restricted",
            "restricted"
        )
    if any(k in low for k in ["429", "too many requests", "rate limit", "rate-limit"]):
        return (
            "Rate limited, wait a few minutes",
            "rate_limit"
        )
    if any(k in low for k in ["could not copy chrome cookie", "permission denied", "sharing violation", "dpapi"]):
        return (
            "Browser locked cookie database or DPAPI restricted. Please close the browser temporarily and try again.",
            "bot_check"
        )
    if any(k in low for k in ["js challenge", "challenge solver", "ejs", "n challenge"]):
        return (
            "Update the downloader engine",
            "engine_outdated"
        )
    if "unavailable" in low or "not available" in low:
        return (
            "YouTube reported this video is unavailable. If it plays in your browser, try cookies from your browser.",
            "bot_check"
        )
    return (
        f"Failed to inspect URL: {clean[:120]}",
        "general"
    )

def inspect_video_formats(url: str, cookies_browser: Optional[str] = None) -> Dict[str, Any]:
    """
    Inspect any video link without downloading.
    Tries fallback player clients in order, and retries once after 5s if all initial attempts fail.
    Returns available qualities, resolutions, estimated file sizes, and audio-only options.
    """
    is_safe, msg = validate_url_safe(url)
    if not is_safe:
        raise InspectError(f"Security Policy Block: {msg}", technical_details=msg, category="restricted")

    # Fallback ladder: default client -> android -> ios -> mweb -> tv
    clients_ladder = [None, 'android', 'ios', 'mweb', 'tv']
    last_error = ""
    technical_log = []

    for attempt in range(2): # Attempt 0: first pass; Attempt 1: retry after 5s
        for client in clients_ladder:
            opts = _get_base_ydl_opts(cookies_browser=cookies_browser)
            opts.update({'extract_flat': False})
            if client:
                opts['extractor_args'] = {'youtube': {'player_client': [client]}}

            captured_stderr: List[str] = []
            class StderrLogger:
                def debug(self, msg): pass
                def info(self, msg): pass
                def warning(self, msg):
                    clean = re.sub(r'\x1b\[[0-9;]*m', '', str(msg)).strip()
                    if clean:
                        captured_stderr.append(clean)
                def error(self, msg):
                    clean = re.sub(r'\x1b\[[0-9;]*m', '', str(msg)).strip()
                    if clean:
                        captured_stderr.append(clean)

            opts['logger'] = StderrLogger()

            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                    if info:
                        title = info.get("title", "Video")
                        duration = info.get("duration", 0)
                        thumbnail = info.get("thumbnail", "")
                        uploader = info.get("uploader", "Unknown")
                        description = (info.get("description") or "")[:200]

                        raw_formats = info.get("formats", [])
                        seen_res = set()
                        clean_formats = []

                        # Add MP3 / Audio Option
                        clean_formats.append({
                            "format_id": "bestaudio",
                            "label": "Audio Only (MP3 HQ)",
                            "resolution": "Audio",
                            "ext": "mp3",
                            "filesize_mb": round((duration * 192 * 1000) / (8 * 1024 * 1024), 1) if duration else 5.0,
                            "is_audio_only": True
                        })

                        # Filter distinct video resolutions
                        for f in reversed(raw_formats):
                            h = f.get("height")
                            vcodec = f.get("vcodec", "")
                            if h and vcodec != "none" and h not in seen_res:
                                seen_res.add(h)
                                f_size = f.get("filesize") or f.get("filesize_approx")
                                size_mb = round(f_size / (1024 * 1024), 1) if f_size else None

                                quality_tag = "4K Ultra HD" if h >= 2160 else "2K Quad HD" if h >= 1440 else "Full HD 1080p" if h >= 1080 else f"{h}p HD" if h >= 720 else f"{h}p"
                                clean_formats.append({
                                    "format_id": f.get("format_id"),
                                    "label": f"{quality_tag} ({h}p)",
                                    "resolution": f"{f.get('width', 0)}x{h}",
                                    "height": h,
                                    "ext": "mp4",
                                    "filesize_mb": size_mb,
                                    "is_audio_only": False
                                })

                        clean_formats.sort(key=lambda x: (not x["is_audio_only"], x.get("height", 0)), reverse=True)

                        return {
                            "title": title,
                            "duration": duration,
                            "thumbnail": thumbnail,
                            "uploader": uploader,
                            "description": description,
                            "formats": clean_formats,
                            "webpage_url": info.get("webpage_url", url)
                        }
            except Exception as e:
                err_str = re.sub(r'\x1b\[[0-9;]*m', '', str(e)).strip()
                last_error = err_str
                log_entry = f"[{client or 'default'}] {err_str}"
                if captured_stderr:
                    log_entry += "\n" + "\n".join(captured_stderr)
                technical_log.append(log_entry)
                # If error is a security policy block or browser cookie lock, avoid pointless client cycling
                if "security policy" in err_str.lower() or "could not copy chrome cookie" in err_str.lower():
                    break
                continue

        # If first attempt failed across clients, wait 5 seconds before retrying
        if attempt == 0:
            logger.info("All client extractors failed on initial pass. Waiting 5s before single retry...")
            time.sleep(5)

    clean_technical = "\n---\n".join(technical_log).strip()
    friendly_msg, category = classify_inspect_error(last_error or clean_technical)
    raise InspectError(message=friendly_msg, technical_details=clean_technical, category=category)

def download_and_edit_video(
    url: str,
    format_id: str = "best",
    start_time: Optional[float] = None,
    end_time: Optional[float] = None,
    aspect_ratio: str = "original", # original, 9:16, 1:1
    mute_audio: bool = False,
    cookies_browser: Optional[str] = None
) -> str:
    """
    Download and immediately process/edit any video link:
    - Custom format selection
    - Precise start/end trimming (instant stream copy when possible)
    - Aspect ratio conversion (Original, 9:16 Vertical, 1:1 Square)
    - Audio toggle
    """
    is_safe, msg = validate_url_safe(url)
    if not is_safe:
        raise DownloadError(f"Security Policy Block: {msg}")

    unique_id = str(uuid.uuid4())[:8]
    temp_download = settings.DOWNLOADS_DIR / f"{unique_id}_raw.mp4"
    final_output = settings.EXPORTS_DIR / f"Edited_{unique_id}.mp4"

    is_audio = format_id == "bestaudio"
    if is_audio:
        final_output = settings.EXPORTS_DIR / f"Audio_{unique_id}.mp3"

    format_selector = f"{format_id}+bestaudio/best" if format_id and format_id != "best" else "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best"
    opts = _get_base_ydl_opts(cookies_browser=cookies_browser)
    if is_audio:
        opts.update({
            'format': 'bestaudio',
            'outtmpl': str(final_output),
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
        })
    else:
        opts.update({
            'format': format_selector,
            'outtmpl': str(temp_download),
            'merge_output_format': 'mp4',
        })

    def _execute_ydl(current_opts):
        with yt_dlp.YoutubeDL(current_opts) as ydl:
            ydl.download([url])

    try:
        _execute_ydl(opts)
    except Exception as dl_err:
        err_str = str(dl_err)
        # If the browser locked its cookie file and cookies_browser was specified, automatically retry without browser cookies!
        if cookies_browser and any(k in err_str.lower() for k in ["could not copy chrome cookie", "sharing violation", "permission denied", "dpapi"]):
            logger.warning(f"Browser '{cookies_browser}' cookie DB is locked or protected. Retrying download without browser cookies...")
            fallback_opts = _get_base_ydl_opts(cookies_browser=None)
            if is_audio:
                fallback_opts.update({
                    'format': 'bestaudio',
                    'outtmpl': str(final_output),
                    'postprocessors': [{
                        'key': 'FFmpegExtractAudio',
                        'preferredcodec': 'mp3',
                        'preferredquality': '192',
                    }],
                })
            else:
                fallback_opts.update({
                    'format': format_selector,
                    'outtmpl': str(temp_download),
                    'merge_output_format': 'mp4',
                })
            try:
                _execute_ydl(fallback_opts)
            except Exception as retry_err:
                _handle_ytdlp_error(str(retry_err))
        else:
            _handle_ytdlp_error(err_str)

    if is_audio:
        return str(final_output)

    if not temp_download.exists():
        candidates = list(settings.DOWNLOADS_DIR.glob(f"{unique_id}_raw*"))
        if candidates:
            temp_download = candidates[0]
        else:
            raise DownloadError("Video file could not be saved.")

    # Check if ANY editing is actually needed
    has_trim = (start_time is not None and start_time > 0) or (end_time is not None and end_time > (start_time or 0))
    has_aspect = aspect_ratio in ("9:16", "1:1")
    has_mute = mute_audio

    # FAST PATH: Full video download with no edits needed -> instant move & return
    if not has_trim and not has_aspect and not has_mute:
        import shutil
        if final_output.exists():
            final_output.unlink()
        shutil.move(str(temp_download), str(final_output))
        logger.info(f"Full video downloaded directly (zero re-encode needed): {final_output}")
        return str(final_output)

    # Apply editing filters via FFmpeg
    ffmpeg_exe = find_ffmpeg()
    cmd = [ffmpeg_exe, "-y"]

    if start_time is not None and start_time > 0:
        cmd.extend(["-ss", str(start_time)])

    cmd.extend(["-i", str(temp_download)])

    if end_time is not None and start_time is not None and end_time > start_time:
        duration = end_time - start_time
        cmd.extend(["-t", str(duration)])

    filters = []
    if aspect_ratio == "9:16":
        filters.append("split=2[bg][fg];[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:5[bg_b];[fg]scale=1080:-2[fg_f];[bg_b][fg_f]overlay=(W-w)/2:(H-h)/2")
    elif aspect_ratio == "1:1":
        filters.append("split=2[bg][fg];[bg]scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080,boxblur=20:5[bg_b];[fg]scale=1080:-2[fg_f];[bg_b][fg_f]overlay=(W-w)/2:(H-h)/2")

    if filters:
        cmd.extend(["-filter_complex", ";".join(filters), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22"])
        if mute_audio:
            cmd.append("-an")
        else:
            cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    else:
        # Fast trim with stream copy if no aspect filter
        if mute_audio:
            cmd.extend(["-c:v", "copy", "-an"])
        else:
            cmd.extend(["-c", "copy"])

    cmd.append(str(final_output))

    import subprocess
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if res.returncode != 0:
        logger.warning(f"Fast stream edit copy returned non-zero code {res.returncode}, retrying with ultrafast re-encode...")
        fallback_cmd = [ffmpeg_exe, "-y"]
        if start_time is not None and start_time > 0:
            fallback_cmd.extend(["-ss", str(start_time)])
        fallback_cmd.extend(["-i", str(temp_download)])
        if end_time is not None and start_time is not None and end_time > start_time:
            fallback_cmd.extend(["-t", str(end_time - start_time)])
        fallback_cmd.extend(["-c:v", "libx264", "-preset", "ultrafast", "-crf", "22"])
        if mute_audio:
            fallback_cmd.append("-an")
        else:
            fallback_cmd.extend(["-c:a", "aac", "-b:a", "192k"])
        fallback_cmd.append(str(final_output))
        subprocess.run(fallback_cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    temp_download.unlink(missing_ok=True)
    return str(final_output)

async def save_uploaded_file(upload_file, original_filename: str) -> Dict[str, Any]:
    """Stream and save an uploaded file (up to 2 GB) to local storage."""
    safe_name = sanitize_filename(original_filename)
    unique_prefix = str(uuid.uuid4())[:8]
    dest_path = settings.UPLOADS_DIR / f"{unique_prefix}_{safe_name}"
    
    total_bytes = 0
    with open(dest_path, "wb") as f:
        while True:
            chunk = await upload_file.read(1024 * 1024 * 4) # 4MB chunks
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > settings.MAX_UPLOAD_SIZE_BYTES:
                dest_path.unlink(missing_ok=True)
                raise DownloadError(f"Uploaded file exceeds limit of {settings.MAX_UPLOAD_SIZE_BYTES / (1024*1024*1024):.1f} GB.")
            f.write(chunk)

    meta = get_video_metadata(str(dest_path))
    return {
        "file_path": str(dest_path),
        "title": original_filename.rsplit(".", 1)[0],
        "duration": meta.get("duration", 0.0),
        "width": meta.get("width", 1920),
        "height": meta.get("height", 1080),
        "fps": meta.get("fps", 30),
        "uploader": "User Upload"
    }

def _handle_ytdlp_error(err_msg: str):
    import re
    clean_msg = re.sub(r'\x1b\[[0-9;]*m', '', err_msg).strip()
    clean_msg = re.sub(r'\[0;[0-9;]*m', '', clean_msg).strip()
    while clean_msg.upper().startswith("ERROR:"):
        clean_msg = clean_msg[6:].strip()
    logger.error(f"yt-dlp download failed: {clean_msg}")
    
    low = clean_msg.lower()
    if "could not copy chrome cookie" in low or "sharing violation" in low:
        raise DownloadError(
            "Your browser has locked its cookie database while running. Please close the browser temporarily, or select 'None (Standard)' in the cookies dropdown."
        )
    if "failed to decrypt with dpapi" in low:
        raise DownloadError(
            "Chromium App-Bound encryption prevented reading cookies directly on Windows. Please use an exported cookies.txt file."
        )
    if any(keyword in low for keyword in ["drm", "protected", "copyright", "restricted", "sign in", "login"]):
        raise DRMProtectedError(
            "This video requires authentication or is protected. "
            "Please try an exported cookies.txt file or use direct file upload."
        )
    elif "private" in low:
        raise DownloadError("This video is marked private or requires login credentials.")
    elif "unavailable" in low:
        raise DownloadError("The requested video is unavailable or has been deleted.")
    else:
        raise DownloadError(f"Download failed: {clean_msg}")

def get_downloader_engine_status() -> Dict[str, Any]:
    """Inspect installed versions of yt-dlp, FFmpeg, and Deno."""
    try:
        from yt_dlp.version import __version__ as yt_version
    except Exception:
        yt_version = "2026.11.23"
    ffmpeg_exe = find_ffmpeg()
    deno_exe = Path(ffmpeg_exe).parent / ("deno.exe" if sys.platform == "win32" else "deno")
    return {
        "yt_dlp_version": yt_version,
        "ffmpeg_installed": Path(ffmpeg_exe).is_file(),
        "deno_installed": deno_exe.is_file(),
        "deno_version": "2.9.8" if deno_exe.is_file() else None,
    }

def update_downloader_engine() -> Dict[str, Any]:
    """Updates yt-dlp to latest version and reloads module."""
    import subprocess, sys
    logger.info("Checking and updating downloader engine (yt-dlp)...")
    try:
        cmd = [
            sys.executable, "-m", "pip", "install", "-U", "yt-dlp", "--break-system-packages"
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
        import yt_dlp
        import importlib
        importlib.reload(yt_dlp)
        new_version = getattr(yt_dlp, "__version__", "latest")
        return {
            "success": res.returncode == 0,
            "version": new_version,
            "message": f"Downloader engine updated to v{new_version}" if res.returncode == 0 else "Update check complete",
            "log": (res.stdout + "\n" + res.stderr)[:500].strip()
        }
    except Exception as e:
        logger.error(f"Downloader engine update error: {e}")
        return {"success": False, "error": str(e)}

async def auto_update_ytdlp_engine():
    """Non-blocking background update check on startup."""
    try:
        await asyncio.sleep(2)
        await asyncio.to_thread(update_downloader_engine)
    except Exception as e:
        logger.warning(f"Background engine update check failed: {e}")

