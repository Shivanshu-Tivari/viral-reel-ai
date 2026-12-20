import os
import sys
import re
import json
import uuid
import time
import shutil
import urllib.parse
import subprocess
import logging
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Callable

import httpx

from app.config import settings
from .db import ANYWHERE_STORAGE_DIR
from .security import validate_anywhere_url, check_url_redirects_safe

logger = logging.getLogger("AnywhereDownloader")

class AnywhereDownloadError(Exception):
    def __init__(self, message: str, technical_details: Optional[str] = None, raw_file_path: Optional[str] = None):
        super().__init__(message)
        self.message = message
        self.technical_details = technical_details
        self.raw_file_path = raw_file_path

# Active process registry for cancellation / termination
ACTIVE_PROCESSES: Dict[str, subprocess.Popen] = {}
CANCELLED_JOBS: set = set()

def get_ffmpeg_path() -> str:
    """Find valid ffmpeg executable."""
    custom_bin = settings.BIN_DIR / "ffmpeg.exe"
    if custom_bin.exists():
        return str(custom_bin)
    system_bin = shutil.which("ffmpeg")
    if system_bin:
        return system_bin
    return "ffmpeg"

def format_bytes(num_bytes: Optional[int]) -> str:
    if not num_bytes:
        return "Unknown size"
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if num_bytes < 1024.0:
            return f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.1f} PB"

def format_duration(seconds: Optional[float]) -> str:
    if not seconds or seconds <= 0:
        return "0:00"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"

# ==================== HTML MEDIA EXTRACTOR (TIER 3) ====================

class MediaHTMLParser(HTMLParser):
    def __init__(self, base_url: str):
        super().__init__()
        self.base_url = base_url
        self.found_media: List[Dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list):
        attr_dict = {k.lower(): v for k, v in attrs if v is not None}
        
        # 1. <video src="..."> or <source src="...">
        if tag in ("video", "source"):
            src = attr_dict.get("src")
            if src:
                full_url = urllib.parse.urljoin(self.base_url, src)
                mtype = attr_dict.get("type", "video/mp4")
                self.found_media.append({"url": full_url, "type": "video", "note": f"<{tag}> element ({mtype})"})

        # 2. <meta property="og:video" content="..."> or twitter:player:stream
        elif tag == "meta":
            prop = attr_dict.get("property", "").lower()
            name = attr_dict.get("name", "").lower()
            content = attr_dict.get("content", "")
            if content and (prop in ("og:video", "og:video:url", "og:video:secure_url") or name in ("twitter:player:stream", "twitter:player")):
                full_url = urllib.parse.urljoin(self.base_url, content)
                self.found_media.append({"url": full_url, "type": "meta", "note": f"Meta tag ({prop or name})"})

        # 3. <iframe src="...">
        elif tag == "iframe":
            src = attr_dict.get("src", "")
            if src:
                full_url = urllib.parse.urljoin(self.base_url, src)
                if any(p in full_url for p in ("youtube.com/embed", "player.vimeo.com", "dailymotion.com/embed")):
                    self.found_media.append({"url": full_url, "type": "iframe", "note": "Embedded Video Player"})

def extract_media_from_html(html_text: str, base_url: str) -> List[Dict[str, str]]:
    """Parse HTML and extract embedded video links, json-ld video objects, and m3u8 streams."""
    parser = MediaHTMLParser(base_url)
    try:
        parser.feed(html_text)
    except Exception as e:
        logger.debug(f"HTML parse error: {e}")

    results = list(parser.found_media)

    # Search for JSON-LD VideoObjects
    json_ld_matches = re.findall(r'<script[^>]*type=[\'"]application/ld\+json[\'"][^>]*>(.*?)</script>', html_text, re.DOTALL | re.IGNORECASE)
    for ld in json_ld_matches:
        try:
            data = json.loads(ld.strip())
            items = data if isinstance(data, list) else [data]
            for it in items:
                if isinstance(it, dict) and it.get("@type") == "VideoObject":
                    content_url = it.get("contentUrl") or it.get("embedUrl")
                    if content_url:
                        full_url = urllib.parse.urljoin(base_url, content_url)
                        results.append({
                            "url": full_url,
                            "type": "json_ld",
                            "note": f"JSON-LD VideoObject: {it.get('name', 'Video')}"
                        })
        except Exception:
            pass

    # Regex search for .m3u8 and .mpd in inline scripts
    hls_matches = re.findall(r'https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*', html_text, re.IGNORECASE)
    for m in set(hls_matches):
        results.append({"url": m, "type": "hls", "note": "HLS Stream Manifest (.m3u8)"})

    dash_matches = re.findall(r'https?://[^\s"\'<>]+\.mpd[^\s"\'<>]*', html_text, re.IGNORECASE)
    for m in set(dash_matches):
        results.append({"url": m, "type": "dash", "note": "DASH Stream Manifest (.mpd)"})

    # Deduplicate results
    seen = set()
    unique_results = []
    for r in results:
        u = r["url"].strip()
        if u and u not in seen:
            seen.add(u)
            unique_results.append(r)
    return unique_results

# ==================== INSPECTION & ANALYSIS ====================

def inspect_url_anywhere(url: str, cookies: Optional[str] = None, deep_detect: bool = False, custom_blocklist: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Multi-tier inspection:
    Tier 1: yt-dlp metadata extraction
    Tier 2: Direct media link detection (.mp4, .m3u8, etc.)
    Tier 3: Generic HTML parsing (finds <video>, meta, JSON-LD, iframe)
    Tier 4: Deep detect (if enabled)
    """
    is_safe, msg, code = validate_anywhere_url(url, custom_blocklist)
    if not is_safe:
        raise ValueError(f"{msg}")

    # Check if direct media URL first
    lower_path = urllib.parse.urlparse(url).path.lower()
    is_direct_media = any(lower_path.endswith(ext) for ext in (".mp4", ".mkv", ".webm", ".mov", ".mp3", ".m4a", ".wav", ".flac", ".m3u8", ".mpd"))

    # Prepare cookies file if provided
    cookie_file = None
    if cookies and cookies.strip():
        cookie_file = str(ANYWHERE_STORAGE_DIR / f"temp_cookie_{uuid.uuid4().hex[:8]}.txt")
        with open(cookie_file, "w", encoding="utf-8") as f:
            f.write(cookies.strip())

    try:
        import yt_dlp

        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "extract_flat": "in_playlist",
            "skip_download": True,
            "socket_timeout": 15,
        }
        if cookie_file:
            ydl_opts["cookiefile"] = cookie_file

        info = None
        source_type = "yt-dlp"

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as e:
            err_str = str(e)
            logger.info(f"yt-dlp extraction did not resolve immediately: {err_str}")
            
            # Check for DRM or site protection errors
            if "DRM" in err_str or "protected" in err_str or "unsupported codec" in err_str:
                raise ValueError("This site uses copy protection (DRM), so it cannot be downloaded.")

        # If yt-dlp succeeded and returned video info
        if info:
            # Check if it is a playlist
            is_playlist = info.get("_type") == "playlist" or "entries" in info
            playlist_items = []
            if is_playlist:
                entries = info.get("entries", [])
                for idx, entry in enumerate(entries[:50]): # limit playlist preview to 50
                    if entry:
                        playlist_items.append({
                            "id": entry.get("id") or str(idx),
                            "url": entry.get("url") or entry.get("webpage_url") or f"{url}#{idx}",
                            "title": entry.get("title", f"Track #{idx+1}"),
                            "duration": entry.get("duration", 0),
                            "thumbnail": entry.get("thumbnail")
                        })
                title = info.get("title") or "Playlist / Channel"
                return {
                    "url": url,
                    "title": title,
                    "uploader": info.get("uploader") or "Various",
                    "duration": sum(p["duration"] for p in playlist_items if p["duration"]),
                    "duration_formatted": format_duration(sum(p["duration"] for p in playlist_items if p["duration"])),
                    "thumbnail": playlist_items[0]["thumbnail"] if playlist_items else None,
                    "description": info.get("description", ""),
                    "formats": [],
                    "is_playlist": True,
                    "playlist_count": len(playlist_items),
                    "playlist_items": playlist_items,
                    "discovered_media": [],
                    "source_type": "yt-dlp",
                    "available_qualities": ["Best", "1080p", "720p", "Audio Only"],
                    "available_subtitles": []
                }

            # Single video formats
            raw_formats = info.get("formats", [])
            parsed_formats = []
            qualities = set()

            for f in raw_formats:
                fid = str(f.get("format_id", ""))
                ext = f.get("ext", "mp4")
                vcodec = f.get("vcodec", "none")
                acodec = f.get("acodec", "none")
                is_video = vcodec != "none"
                is_audio = acodec != "none"
                height = f.get("height")
                filesize = f.get("filesize") or f.get("filesize_approx")

                if height:
                    qualities.add(f"{height}p")

                parsed_formats.append({
                    "format_id": fid,
                    "ext": ext,
                    "resolution": f"{f.get('width', '?')}x{height}" if height else "Audio Only",
                    "height": height,
                    "filesize": filesize,
                    "filesize_formatted": format_bytes(filesize),
                    "vcodec": vcodec if is_video else None,
                    "acodec": acodec if is_audio else None,
                    "fps": f.get("fps"),
                    "note": f.get("format_note") or f.get("quality_desc"),
                    "is_video_only": is_video and not is_audio,
                    "is_audio_only": is_audio and not is_video
                })

            # Subtitles list
            subtitles_list = []
            for lang, sub_items in (info.get("subtitles") or {}).items():
                subtitles_list.append({"lang": lang, "name": lang.upper()})
            for lang, sub_items in (info.get("automatic_captions") or {}).items():
                if not any(s["lang"] == lang for s in subtitles_list):
                    subtitles_list.append({"lang": lang, "name": f"{lang.upper()} (Auto)"})

            sorted_qualities = sorted(
                list(qualities),
                key=lambda q: int(q.replace("p", "")) if q.replace("p", "").isdigit() else 0,
                reverse=True
            )
            if not sorted_qualities:
                sorted_qualities = ["Best"]

            return {
                "url": url,
                "title": info.get("title") or Path(urllib.parse.urlparse(url).path).stem or "Video",
                "uploader": info.get("uploader") or info.get("channel") or "Unknown Creator",
                "duration": float(info.get("duration") or 0.0),
                "duration_formatted": format_duration(info.get("duration")),
                "thumbnail": info.get("thumbnail"),
                "description": info.get("description", ""),
                "formats": parsed_formats,
                "is_playlist": False,
                "playlist_count": 0,
                "playlist_items": [],
                "discovered_media": [],
                "source_type": "yt-dlp",
                "available_qualities": ["Best"] + sorted_qualities,
                "available_subtitles": subtitles_list
            }

        # ==================== TIER 2 & TIER 3: DIRECT OR HTML SCRAPING ====================
        logger.info(f"Fallback to direct media probe / HTML scraping for {url}")
        
        # Safe HTTP GET to analyze headers and HTML
        with httpx.Client(timeout=15.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}) as client:
            resp = client.get(url)
            content_type = resp.headers.get("content-type", "").lower()
            
            # If direct media content type
            if any(t in content_type for t in ("video/", "audio/", "application/vnd.apple.mpegurl", "application/dash+xml")) or is_direct_media:
                filename = Path(urllib.parse.urlparse(url).path).name or "media_stream"
                filesize = int(resp.headers.get("content-length", 0)) if resp.headers.get("content-length") else None
                ext = Path(filename).suffix.replace(".", "") or ("mp4" if "video" in content_type else "mp3")
                return {
                    "url": url,
                    "title": filename,
                    "uploader": urllib.parse.urlparse(url).netloc,
                    "duration": 0.0,
                    "duration_formatted": "Stream",
                    "thumbnail": None,
                    "description": f"Direct media stream ({content_type})",
                    "formats": [{
                        "format_id": "direct",
                        "ext": ext,
                        "resolution": "Original",
                        "height": None,
                        "filesize": filesize,
                        "filesize_formatted": format_bytes(filesize),
                        "vcodec": "copy",
                        "acodec": "copy",
                        "note": "Direct stream source",
                        "is_video_only": False,
                        "is_audio_only": "audio" in content_type
                    }],
                    "is_playlist": False,
                    "playlist_count": 0,
                    "playlist_items": [],
                    "discovered_media": [],
                    "source_type": "direct",
                    "available_qualities": ["Best", "Original"],
                    "available_subtitles": []
                }

            # If HTML page, extract video elements
            if "text/html" in content_type:
                extracted = extract_media_from_html(resp.text, str(resp.url))
                if extracted:
                    page_title = "Discovered Media Page"
                    title_match = re.search(r'<title>(.*?)</title>', resp.text, re.IGNORECASE | re.DOTALL)
                    if title_match:
                        page_title = title_match.group(1).strip()

                    return {
                        "url": url,
                        "title": page_title,
                        "uploader": urllib.parse.urlparse(url).netloc,
                        "duration": 0.0,
                        "duration_formatted": "--:--",
                        "thumbnail": None,
                        "description": f"Extracted {len(extracted)} playable media items from webpage.",
                        "formats": [],
                        "is_playlist": False,
                        "playlist_count": 0,
                        "playlist_items": [],
                        "discovered_media": extracted,
                        "source_type": "html_extracted",
                        "available_qualities": ["Best"],
                        "available_subtitles": []
                    }

        raise ValueError("Could not find any downloadable video or audio on this webpage. Try Deep detect mode or upload the file directly.")

    finally:
        if cookie_file and Path(cookie_file).exists():
            try:
                Path(cookie_file).unlink()
            except Exception:
                pass

# ==================== EXECUTE DOWNLOAD JOB ====================

def run_anywhere_download_task(
    job_id: str,
    url: str,
    title: Optional[str],
    download_type: str,
    quality: str,
    container: str,
    format_id: Optional[str] = None,
    start_time: Optional[float] = None,
    end_time: Optional[float] = None,
    audio_format: Optional[str] = "mp3",
    subtitle_lang: Optional[str] = "en",
    cookies: Optional[str] = None,
    progress_callback: Optional[Callable[[float, str, str], None]] = None
) -> Dict[str, Any]:
    """
    Executes actual download with live speed, ETA, and progress callbacks.
    Supports cancellation and saves resulting file into storage/anywhere/.
    """
    ANYWHERE_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    clean_title = re.sub(r'[\\/*?:"<>|]', "", title or f"download_{job_id[:8]}").strip() or f"media_{job_id[:8]}"
    clean_title = clean_title[:80]

    # Cookies temp file
    cookie_file = None
    if cookies and cookies.strip():
        cookie_file = str(ANYWHERE_STORAGE_DIR / f"cookie_{job_id}.txt")
        with open(cookie_file, "w", encoding="utf-8") as f:
            f.write(cookies.strip())

    ffmpeg_bin = get_ffmpeg_path()
    output_template = str(ANYWHERE_STORAGE_DIR / f"{job_id}_%(title).50s.%(ext)s")

    try:
        # Check if direct stream or m3u8/direct file or local media
        lower_url = urllib.parse.urlparse(url).path.lower()
        is_m3u8 = ".m3u8" in url.lower()
        is_direct_media = (
            any(url.lower().endswith(ext) or lower_url.endswith(ext) for ext in (".mp4", ".webm", ".mov", ".mkv", ".mp3", ".m4a", ".wav", ".flac", ".m3u8", ".mpd"))
            or not url.lower().startswith("http")
            or format_id == "direct"
        )

        if (is_m3u8 or is_direct_media) and not download_type.startswith("subtitles"):
            logger.info(f"Processing direct stream download via FFmpeg for {url}")
            ext = container or ("mp4" if not download_type == "audio_only" else (audio_format or "mp3"))
            final_file = str(ANYWHERE_STORAGE_DIR / f"{clean_title}_{job_id[:6]}.{ext}")

            cmd = [ffmpeg_bin, "-y"]
            if start_time is not None and start_time > 0:
                cmd.extend(["-ss", str(start_time)])
            
            cmd.extend(["-i", url])
            
            if end_time is not None and start_time is not None and end_time > start_time:
                duration = end_time - start_time
                cmd.extend(["-t", str(duration)])
            elif end_time is not None and end_time > 0:
                cmd.extend(["-to", str(end_time)])

            if download_type == "audio_only":
                cmd.extend(["-vn", "-acodec", "libmp3lame" if ext == "mp3" else "copy", final_file])
            elif download_type == "video_only":
                cmd.extend(["-an", "-c:v", "copy", final_file])
            else:
                cmd.extend(["-c", "copy", final_file])

            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
            ACTIVE_PROCESSES[job_id] = proc
            stdout, stderr = proc.communicate()
            del ACTIVE_PROCESSES[job_id]

            if proc.returncode != 0:
                # If copy codec failed on stream, retry with re-encode
                cmd_reencode = [ffmpeg_bin, "-y", "-i", url, "-c:v", "libx264", "-c:a", "aac", final_file]
                proc_re = subprocess.Popen(cmd_reencode, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                proc_re.communicate()
                if not Path(final_file).exists() or Path(final_file).stat().st_size == 0:
                    raise RuntimeError(f"FFmpeg stream download failed: {stderr[-300:] if stderr else 'Unknown error'}")

            fsize = Path(final_file).stat().st_size
            mtype = "audio/mpeg" if ext == "mp3" else "video/mp4"
            return {
                "file_path": final_file,
                "filename": Path(final_file).name,
                "file_size": fsize,
                "media_type": mtype,
                "title": clean_title
            }

        # Otherwise use yt-dlp with concurrent fragments
        import yt_dlp

        # Formulate format selector
        format_spec = "bestvideo+bestaudio/best"
        if download_type == "audio_only":
            format_spec = "bestaudio/best"
        elif download_type == "video_only":
            format_spec = "bestvideo/best"
        elif format_id and format_id != "best" and format_id != "direct":
            format_spec = format_id
        elif quality and quality != "best":
            h = quality.replace("p", "").strip()
            if h.isdigit():
                if container == "mp4":
                    format_spec = f"bestvideo[ext=mp4][height<={h}]+bestaudio[ext=m4a]/bestvideo[height<={h}]+bestaudio/best[height<={h}]"
                else:
                    format_spec = f"bestvideo[height<={h}]+bestaudio/best[height<={h}]"
        else:
            if container == "mp4":
                format_spec = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best"

        class StderrCaptureLogger:
            def __init__(self):
                self.lines = []
            def debug(self, msg):
                self.lines.append(str(msg))
            def info(self, msg):
                self.lines.append(str(msg))
            def warning(self, msg):
                self.lines.append(str(msg))
            def error(self, msg):
                self.lines.append(str(msg))

        capture_logger = StderrCaptureLogger()

        # yt-dlp options
        ydl_opts = {
            "outtmpl": output_template,
            "format": format_spec,
            "concurrent_fragment_downloads": 8,  # -N 8 for ultra speed
            "quiet": False,
            "no_warnings": True,
            "logger": capture_logger,
            "ffmpeg_location": str(settings.BIN_DIR),
            "updatetime": False
        }

        if download_type == "video_audio":
            ydl_opts["merge_output_format"] = container if container in ("mp4", "mkv", "webm") else "mp4"

        if cookie_file:
            ydl_opts["cookiefile"] = cookie_file

        # Time range trims (--download-sections)
        if start_time is not None or end_time is not None:
            s_str = format_duration(start_time or 0)
            e_str = format_duration(end_time) if end_time else "inf"
            ydl_opts["download_ranges"] = yt_dlp.utils.download_range_func(None, [(start_time or 0, end_time or float('inf'))])
            ydl_opts["force_keyframes_at_cuts"] = True

        # Type adjustments
        if download_type == "audio_only":
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": audio_format or "mp3",
                "preferredquality": "192",
            }]
        elif download_type == "subtitles_only":
            ydl_opts["skip_download"] = True
            ydl_opts["writesubtitles"] = True
            ydl_opts["writeautomaticsub"] = True
            ydl_opts["subtitleslangs"] = [subtitle_lang or "en"]
            ydl_opts["postprocessors"] = [{
                "key": "FFmpegSubtitlesConvertor",
                "format": container if container in ("srt", "vtt") else "vtt"
            }]
        elif download_type == "thumbnail_only":
            ydl_opts["skip_download"] = True
            ydl_opts["writethumbnail"] = True

        # Hook progress
        def ytdlp_progress_hook(d):
            if job_id in CANCELLED_JOBS:
                raise RuntimeError("Download cancelled by user.")
            status = d.get("status")
            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes", 0)
                pct = (downloaded / total * 100) if total > 0 else 0.0
                speed = format_bytes(d.get("speed")) + "/s" if d.get("speed") else "Calculating..."
                eta_s = d.get("eta")
                eta = format_duration(eta_s) if eta_s else "--:--"
                if progress_callback:
                    progress_callback(min(99.0, pct), speed, eta)
            elif status == "finished":
                if progress_callback:
                    progress_callback(99.0, "Processing...", "0:01")

        ydl_opts["progress_hooks"] = [ytdlp_progress_hook]

        # Execute
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                res_info = ydl.extract_info(url, download=True)
        except Exception as dl_err:
            raw_err = str(dl_err)
            clean_err = re.sub(r'\x1b\[[0-9;]*m', '', raw_err).strip()
            if clean_err.startswith("ERROR:"):
                clean_err = clean_err[6:].strip()

            # Check if any raw file was saved before failure
            all_raw = list(ANYWHERE_STORAGE_DIR.glob(f"{job_id}_*"))
            raw_file_candidate = None
            max_size = 0
            for rf in all_raw:
                if not rf.name.startswith("cookie_") and rf.is_file() and rf.stat().st_size > max_size:
                    max_size = rf.stat().st_size
                    raw_file_candidate = str(rf)

            tech_details = "\n".join(capture_logger.lines[-40:]) if capture_logger.lines else raw_err
            tech_details = re.sub(r'\x1b\[[0-9;]*m', '', tech_details)
            raise AnywhereDownloadError(
                message=clean_err,
                technical_details=tech_details,
                raw_file_path=raw_file_candidate
            ) from dl_err

        # Locate downloaded output file
        candidates = list(ANYWHERE_STORAGE_DIR.glob(f"{job_id}_*.*"))
        # Exclude cookie files or part files
        valid_files = [
            f for f in candidates 
            if not f.name.endswith(".part") and not f.name.endswith(".ytdl") and not f.name.startswith("cookie_")
        ]

        if not valid_files:
            raise RuntimeError("No output file generated by downloader engine.")

        downloaded_file = valid_files[0]
        ext = downloaded_file.suffix.replace(".", "").lower()
        fsize = downloaded_file.stat().st_size

        # Determine media type
        if ext in ("mp4", "mkv", "webm", "mov"):
            mtype = f"video/{ext}"
        elif ext in ("mp3", "m4a", "wav", "flac"):
            mtype = f"audio/{ext}"
        elif ext in ("srt", "vtt"):
            mtype = "text/vtt"
        elif ext in ("jpg", "jpeg", "png", "webp"):
            mtype = "image/jpeg"
        else:
            mtype = "application/octet-stream"

        if progress_callback:
            progress_callback(100.0, "Done", "0:00")

        return {
            "file_path": str(downloaded_file),
            "filename": downloaded_file.name,
            "file_size": fsize,
            "media_type": mtype,
            "title": res_info.get("title") or clean_title
        }

    finally:
        if cookie_file and Path(cookie_file).exists():
            try:
                Path(cookie_file).unlink()
            except Exception:
                pass
        CANCELLED_JOBS.discard(job_id)

def cancel_active_anywhere_job(job_id: str) -> bool:
    """Terminates active downloading subprocess or sets cancellation flag."""
    CANCELLED_JOBS.add(job_id)
    if job_id in ACTIVE_PROCESSES:
        proc = ACTIVE_PROCESSES[job_id]
        try:
            proc.kill()
            logger.info(f"Killed active subprocess for job {job_id}")
            return True
        except Exception as e:
            logger.warning(f"Error killing process {job_id}: {e}")
    return True
