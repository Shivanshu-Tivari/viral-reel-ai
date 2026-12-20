import sys
import subprocess
import logging
from typing import Tuple

logger = logging.getLogger("AnywhereEngine")

def get_ytdlp_version() -> str:
    """Retrieve installed yt-dlp version."""
    try:
        import yt_dlp
        return getattr(yt_dlp, "version", {}).get("__version__", "Unknown")
    except Exception:
        try:
            res = subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                return res.stdout.strip()
        except Exception:
            pass
    return "Unknown"

def update_ytdlp_engine() -> Tuple[bool, str]:
    """Update yt-dlp to latest version."""
    logger.info("Attempting yt-dlp engine update via pip...")
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"],
            capture_output=True,
            text=True,
            timeout=60
        )
        if proc.returncode == 0:
            new_ver = get_ytdlp_version()
            logger.info(f"yt-dlp updated successfully to version {new_ver}")
            return True, f"Downloader engine successfully updated to version {new_ver}"
        else:
            err = proc.stderr.strip() or proc.stdout.strip()
            logger.warning(f"Engine update failed: {err}")
            return False, f"Update failed: {err}"
    except subprocess.TimeoutExpired:
        return False, "Update process timed out after 60 seconds."
    except Exception as e:
        logger.exception("Engine update error")
        return False, f"Engine update error: {str(e)}"
