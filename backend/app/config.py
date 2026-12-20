import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="allow")
    APP_NAME: str = "ViralReel AI"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    
    # Paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent
    BACKEND_DIR: Path = Path(__file__).resolve().parent.parent
    BIN_DIR: Path = BACKEND_DIR / "bin"
    STORAGE_DIR: Path = BASE_DIR / "storage"
    UPLOADS_DIR: Path = STORAGE_DIR / "uploads"
    DOWNLOADS_DIR: Path = STORAGE_DIR / "downloads"
    CLIPS_DIR: Path = STORAGE_DIR / "clips"
    SUBTITLES_DIR: Path = STORAGE_DIR / "subtitles"
    EXPORTS_DIR: Path = STORAGE_DIR / "exports"
    DB_PATH: Path = STORAGE_DIR / "viralreel.db"
    
    # Security & Keys
    SECRET_KEY: str = os.getenv("SECRET_KEY", "viralreel-super-secret-key-change-in-prod-1234567890")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    YOUTUBE_API_KEY: str = os.getenv("YOUTUBE_API_KEY", "")
    
    # Defaults
    DEFAULT_LANGUAGE: str = "en"
    DEFAULT_RESOLUTION: str = "1080x1920"
    DEFAULT_FPS: int = 30
    DEFAULT_NICHE: str = "general"
    DEFAULT_COUNTRY: str = "US"
    DEFAULT_MIN_CLIP_DURATION: int = 30
    DEFAULT_MAX_CLIP_DURATION: int = 60
    DEFAULT_NUM_CLIPS: int = 5
    MAX_UPLOAD_SIZE_BYTES: int = 2 * 1024 * 1024 * 1024  # 2 GB
    FILE_RETENTION_HOURS: int = 24
    
    # Trend Engine
    TREND_REFRESH_INTERVAL_HOURS: int = 6
    
    # Server & CORS
    HOST: str = "0.0.0.0"
    PORT: int = 8001
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://localhost:8001"
    ]



settings = Settings()

# Add backend bin to PATH for yt-dlp and ffmpeg subprocesses
if settings.BIN_DIR.exists():
    os.environ["PATH"] = f"{settings.BIN_DIR}{os.pathsep}{os.environ.get('PATH', '')}"

# Ensure directories exist
for folder in [
    settings.STORAGE_DIR,
    settings.UPLOADS_DIR,
    settings.DOWNLOADS_DIR,
    settings.CLIPS_DIR,
    settings.SUBTITLES_DIR,
    settings.EXPORTS_DIR
]:
    folder.mkdir(parents=True, exist_ok=True)
