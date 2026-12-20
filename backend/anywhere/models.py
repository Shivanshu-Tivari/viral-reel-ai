from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

class AnalyzeRequest(BaseModel):
    url: str
    cookies: Optional[str] = None
    deep_detect: bool = False

class FormatOption(BaseModel):
    format_id: str
    ext: str
    resolution: Optional[str] = "Auto"
    height: Optional[int] = None
    filesize: Optional[int] = None
    filesize_formatted: Optional[str] = None
    vcodec: Optional[str] = None
    acodec: Optional[str] = None
    fps: Optional[float] = None
    note: Optional[str] = None
    is_video_only: bool = False
    is_audio_only: bool = False

class PlaylistItem(BaseModel):
    id: str
    url: str
    title: str
    duration: Optional[float] = None
    thumbnail: Optional[str] = None

class DiscoveredMedia(BaseModel):
    url: str
    type: str  # video, audio, hls, dash, iframe
    title: Optional[str] = None
    resolution: Optional[str] = None

class AnalyzeResponse(BaseModel):
    url: str
    title: str
    uploader: Optional[str] = "Unknown Creator"
    duration: Optional[float] = 0.0
    duration_formatted: Optional[str] = "0:00"
    thumbnail: Optional[str] = None
    description: Optional[str] = None
    formats: List[FormatOption] = []
    is_playlist: bool = False
    playlist_count: Optional[int] = 0
    playlist_items: List[PlaylistItem] = []
    discovered_media: List[DiscoveredMedia] = []
    source_type: str = "yt-dlp"  # "yt-dlp", "direct", "html_extracted", "deep_detect"
    available_qualities: List[str] = []
    available_subtitles: List[Dict[str, str]] = []

class DownloadRequest(BaseModel):
    url: str
    title: Optional[str] = None
    download_type: str = "video_audio"  # video_audio, video_only, audio_only, subtitles_only, thumbnail_only
    quality: str = "best"  # best, 4k, 1440p, 1080p, 720p, 480p, 360p
    container: str = "mp4"  # mp4, mkv, webm, mp3, m4a, wav, flac, srt, vtt
    format_id: Optional[str] = None
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    audio_format: Optional[str] = "mp3"
    subtitle_lang: Optional[str] = "en"
    cookies: Optional[str] = None

class BatchDownloadRequest(BaseModel):
    urls: List[str]
    options: Optional[DownloadRequest] = None

class AnywhereJobResponse(BaseModel):
    id: str
    url: str
    title: str
    status: str  # queued, analyzing, downloading, processing, completed, paused, cancelled, failed
    progress: float = 0.0
    speed: str = "0 KB/s"
    eta: str = "--:--"
    download_type: str = "video_audio"
    quality: str = "best"
    container: str = "mp4"
    error_message: Optional[str] = None
    technical_details: Optional[str] = None
    raw_file_path: Optional[str] = None
    file_id: Optional[str] = None
    file_path: Optional[str] = None
    file_size: Optional[int] = None
    created_at: str
    updated_at: str

class AnywhereFileResponse(BaseModel):
    id: str
    job_id: str
    title: str
    filename: str
    file_size: int
    file_size_formatted: str
    media_type: str  # video/mp4, audio/mpeg, text/vtt, image/jpeg
    download_url: str
    stream_url: str
    created_at: str
    expires_at: str
    hours_remaining: float

class AnywhereSettingsModel(BaseModel):
    blocklist: List[str] = []
    ytdlp_version: str = "Unknown"
    youtube_api_configured: bool = False
    youtube_api_key: Optional[str] = None
    max_concurrent_jobs: int = 3
    retention_hours: int = 24

class SettingsUpdatePayload(BaseModel):
    blocklist: Optional[List[str]] = None
    youtube_api_key: Optional[str] = None
