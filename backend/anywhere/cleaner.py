import os
import time
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, Any

from app.config import settings
from .db import get_expired_anywhere_files, delete_anywhere_file, ANYWHERE_STORAGE_DIR

logger = logging.getLogger("AnywhereCleaner")

def cleanup_anywhere_files(retention_hours: int = 24, test_custom_cutoff_iso: str = None) -> Dict[str, Any]:
    """
    Purges files older than retention_hours (or test_custom_cutoff_iso)
    from anywhere_files table and removes physical files from storage/anywhere/.
    Never touches anywhere.db or system files.
    """
    if test_custom_cutoff_iso:
        cutoff_iso = test_custom_cutoff_iso
    else:
        cutoff_iso = datetime.now(timezone.utc).isoformat()

    expired_records = get_expired_anywhere_files(cutoff_iso)
    deleted_records = 0
    deleted_bytes = 0

    for rec in expired_records:
        fid = rec["id"]
        fpath = Path(rec["file_path"])
        fsize = rec.get("file_size", 0)
        logger.info(f"Auto-deleting expired anywhere file: {rec['filename']} (ID: {fid})")
        if delete_anywhere_file(fid):
            deleted_records += 1
            deleted_bytes += fsize

    # Also clean orphaned files in storage/anywhere/ older than retention period
    # Preserving DB files
    orphaned_deleted = 0
    now_ts = time.time()
    cutoff_ts = now_ts - (retention_hours * 3600)

    try:
        if ANYWHERE_STORAGE_DIR.exists():
            for item in ANYWHERE_STORAGE_DIR.iterdir():
                if item.name.startswith("anywhere.db"):
                    continue
                if item.is_file():
                    try:
                        mtime = item.stat().st_mtime
                        if mtime < cutoff_ts:
                            item.unlink(missing_ok=True)
                            orphaned_deleted += 1
                    except Exception as e:
                        logger.warning(f"Could not purge orphaned file {item}: {e}")
    except Exception as e:
        logger.warning(f"Error checking orphaned anywhere files: {e}")

    logger.info(f"Anywhere cleanup finished. Purged {deleted_records} expired files, {orphaned_deleted} orphans, freed {deleted_bytes / 1024 / 1024:.2f} MB.")
    return {
        "success": True,
        "deleted_records": deleted_records,
        "orphaned_deleted": orphaned_deleted,
        "freed_bytes": deleted_bytes
    }

async def run_periodic_anywhere_cleaner(interval_seconds: int = 3600):
    """Background loop that runs the cleaner periodically."""
    logger.info("Starting background Anywhere Auto-delete worker...")
    while True:
        try:
            cleanup_anywhere_files(retention_hours=24)
        except Exception as e:
            logger.exception("Error in anywhere periodic cleaner")
        await asyncio.sleep(interval_seconds)
