from typing import List, Optional
from pydantic import BaseModel
from enum import Enum

class TrendGrowth(str, Enum):
    RISING = "rising"
    PEAKING = "peaking"
    FADING = "fading"

class TrendPlatform(str, Enum):
    YOUTUBE = "youtube"
    TIKTOK = "tiktok"
    GOOGLE = "google"
    INSTAGRAM = "instagram" # Inferred

class TrendItem(BaseModel):
    id: str
    platform: TrendPlatform
    topic: str
    category: str
    country: str = "US"
    growth: TrendGrowth = TrendGrowth.RISING
    velocity_score: int = 85 # 0-100
    description: str = ""
    suggested_hashtags: List[str] = []
    suggested_sound_genre: Optional[str] = None
    sample_shorts_count: Optional[str] = None
    is_inferred: bool = False
    last_updated: str

class TrendResponse(BaseModel):
    items: List[TrendItem]
    last_updated: str
    disclaimer: str = "Reels trends are inferred from verified YouTube, Google Trends and TikTok signals. No private data is accessed."
    source_status: dict[str, str] = {}
