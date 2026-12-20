import time
import logging
from pathlib import Path
from datetime import datetime, timezone, timedelta
from app.config import settings

logger = logging.getLogger(__name__)

def cleanup_old_files():
    """
    Auto-delete media and cache files older than 24 hours to prevent disk saturation.
    """
    cutoff_time = time.time() - (settings.FILE_RETENTION_HOURS * 3600)
    cleaned_count = 0
    reclaimed_bytes = 0

    folders = [
        settings.UPLOADS_DIR,
        settings.DOWNLOADS_DIR,
        settings.CLIPS_DIR,
        settings.SUBTITLES_DIR,
        settings.EXPORTS_DIR
    ]

    for folder in folders:
        if not folder.exists():
            continue
        for file_path in folder.glob("*"):
            if file_path.is_file():
                try:
                    stat = file_path.stat()
                    if stat.st_mtime < cutoff_time:
                        size = stat.st_size
                        file_path.unlink(missing_ok=True)
                        cleaned_count += 1
                        reclaimed_bytes += size
                except Exception as e:
                    logger.warning(f"Error checking/deleting {file_path}: {e}")

    mb = reclaimed_bytes / (1024 * 1024)
    logger.info(f"Storage cleaner completed: {cleaned_count} files removed ({mb:.1f} MB reclaimed).")
