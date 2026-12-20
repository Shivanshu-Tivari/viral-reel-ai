from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime

class JobStage(str, Enum):
    QUEUED = "queued"
    DOWNLOADING = "downloading"
    TRANSCRIBING = "transcribing"
    FINDING_MOMENTS = "finding_moments"
    CROPPING = "cropping"
    SUBTITLING = "subtitling"
    RENDERING = "rendering"
    COMPLETED = "completed"
    FAILED = "failed"

class JobCreate(BaseModel):
    url: Optional[str] = None
    creation_mode: str = "split_parts" # 'split_parts' (default) | 'ai_moments'
    target_language: str = "original"
    subtitle_language: Optional[str] = None
    subtitle_script: str = "auto" # 'auto' | 'hinglish' | 'english' | 'original' | 'off'
    subtitle_position: str = "bottom" # 'bottom' | 'below_video' | 'middle' | 'top'
    spoken_language: Optional[str] = None # Optional user override e.g. 'hi', 'en'
    enable_subtitles: bool = True
    show_part_label: bool = True
    resolution: str = "1080x1920"
    fps: int = 30
    min_clip_duration: int = 30
    max_clip_duration: int = 50
    clip_count_mode: str = "auto" # 'auto', 'preset', 'custom'
    num_clips: Optional[int] = None
    max_parts: int = 30
    range_start: Optional[float] = None
    range_end: Optional[float] = None
    enable_trend_mode: bool = False
    target_trend_id: Optional[str] = None
    aspect_ratio: str = "9:16"
    crop_mode: str = "auto_face" # auto_face, face_crop, blur_background, split
    subtitle_style: Optional[Dict[str, Any]] = None
    enable_ai_upscale: bool = False
    force_fresh: bool = False

class JobStatus(BaseModel):
    id: str
    status: JobStage
    stage: str
    progress: int = Field(ge=0, le=100)
    current_step: str
    steps_total: int = 6
    steps_completed: int = 0
    error_message: Optional[str] = None
    created_at: str
    updated_at: str
    source_title: Optional[str] = None
    source_duration: Optional[float] = None
    creation_mode: str = "split_parts"
    detected_language: Optional[str] = None
    subtitle_script: str = "auto"
    subtitle_position: str = "bottom"
    source_has_text: bool = False
    is_music_video: bool = False
    target_clip_count: int = 5
    actual_clip_count: int = 0
    notice_message: Optional[str] = None
    total_moments_found: int = 0
    clips: List[Dict[str, Any]] = []
    debug_report: Optional[Dict[str, Any]] = None
