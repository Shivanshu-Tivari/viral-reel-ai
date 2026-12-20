from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field

class SubtitleWord(BaseModel):
    word: str
    start: float
    end: float
    highlighted: bool = False

class SubtitleSegment(BaseModel):
    id: int
    start: float
    end: float
    text: str
    words: List[SubtitleWord] = []

class TitleVariations(BaseModel):
    curiosity: str = ""
    shock: str = ""
    question: str = ""

class ClipModel(BaseModel):
    id: str
    job_id: str
    index: int
    start_time: float
    end_time: float
    duration: float
    virality_score: int = Field(ge=0, le=100)
    trend_score: int = Field(default=0, ge=0, le=100)
    matched_trend: Optional[str] = None
    trend_reason: Optional[str] = None
    is_trending: bool = False
    auto_adjusted: bool = False
    adjustment_note: Optional[str] = None
    is_lower_potential: bool = False
    
    hook_line: str
    title_variations: TitleVariations
    caption: str
    hashtags: List[str] = []
    
    # Trend-based packaging suggestions
    suggested_format: str = "Standard 9:16 Face-Tracked"
    suggested_audio_category: str = "Energetic Royalty-Free Lofi / Phonk"
    best_post_time: Dict[str, str] = {
        "instagram": "11:00 AM - 1:00 PM & 7:00 PM - 9:00 PM",
        "tiktok": "4:00 PM - 7:00 PM",
        "youtube_shorts": "6:00 PM - 9:00 PM"
    }
    
    # Subtitles and media
    subtitle_language: str = "original"
    subtitles: List[SubtitleSegment] = []
    video_path: Optional[str] = None
    video_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    
    # Render specifications
    resolution: str = "1080x1920"
    fps: int = 30
    format: str = "mp4"
    is_ai_upscaled: bool = False
    crop_mode: str = "auto_face"
    status: str = "ready" # ready, rendering, error

class ClipUpdateRequest(BaseModel):
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    hook_line: Optional[str] = None
    caption: Optional[str] = None
    hashtags: Optional[List[str]] = None
    subtitles: Optional[List[SubtitleSegment]] = None
    crop_mode: Optional[str] = None
    resolution: Optional[str] = None
    fps: Optional[int] = None
    enable_ai_upscale: bool = False
    subtitle_style: Optional[Dict[str, Any]] = None
    subtitle_script: Optional[str] = None
    subtitle_position: Optional[str] = None
    spoken_language: Optional[str] = None
