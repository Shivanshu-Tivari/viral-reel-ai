from typing import Optional
from pydantic import BaseModel

class SettingsPayload(BaseModel):
    gemini_api_key: Optional[str] = None
    claude_api_key: Optional[str] = None
    youtube_api_key: Optional[str] = None
    default_language: Optional[str] = None
    default_resolution: Optional[str] = None
    default_niche: Optional[str] = None
    default_country: Optional[str] = None

class SettingsResponse(BaseModel):
    gemini_configured: bool
    claude_configured: bool
    youtube_configured: bool
    gemini_masked_key: str
    claude_masked_key: str
    youtube_masked_key: str
    default_language: str
    default_resolution: str
    default_niche: str
    default_country: str
    app_version: str
