import os
import sqlite3
import json
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any

from app.config import settings

logger = logging.getLogger("AnywhereDB")

ANYWHERE_STORAGE_DIR = settings.STORAGE_DIR / "anywhere"
ANYWHERE_DB_PATH = ANYWHERE_STORAGE_DIR / "anywhere.db"

def get_db_connection():
    ANYWHERE_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(ANYWHERE_DB_PATH), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn

def init_anywhere_db():
    """Initialize dedicated anywhere tables with anywhere_ prefix."""
    ANYWHERE_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    with get_db_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS anywhere_jobs (
                id TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                title TEXT,
                status TEXT NOT NULL DEFAULT 'queued',
                progress REAL DEFAULT 0.0,
                speed TEXT DEFAULT '0 KB/s',
                eta TEXT DEFAULT '--:--',
                download_type TEXT DEFAULT 'video_audio',
                quality TEXT DEFAULT 'best',
                container TEXT DEFAULT 'mp4',
                error_message TEXT,
                file_id TEXT,
                file_path TEXT,
                file_size INTEGER DEFAULT 0,
                request_payload TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS anywhere_files (
                id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL,
                title TEXT,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_size INTEGER DEFAULT 0,
                media_type TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (job_id) REFERENCES anywhere_jobs (id) ON DELETE CASCADE
            );
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS anywhere_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
        """)
        # Safe migration for technical_details and raw_file_path
        try:
            conn.execute("ALTER TABLE anywhere_jobs ADD COLUMN technical_details TEXT;")
        except Exception:
            pass
        try:
            conn.execute("ALTER TABLE anywhere_jobs ADD COLUMN raw_file_path TEXT;")
        except Exception:
            pass
        conn.commit()
    logger.info("Initialized Anywhere SQLite tables successfully.")

# Job Operations
def create_anywhere_job(job_id: str, url: str, title: str, payload: dict) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    with get_db_connection() as conn:
        conn.execute("""
            INSERT INTO anywhere_jobs (
                id, url, title, status, progress, speed, eta, download_type, quality, container,
                request_payload, created_at, updated_at
            ) VALUES (?, ?, ?, 'queued', 0.0, '0 KB/s', '--:--', ?, ?, ?, ?, ?, ?)
        """, (
            job_id, url, title,
            payload.get("download_type", "video_audio"),
            payload.get("quality", "best"),
            payload.get("container", "mp4"),
            json.dumps(payload),
            now, now
        ))
        conn.commit()
    return get_anywhere_job(job_id)

def get_anywhere_job(job_id: str) -> Optional[dict]:
    with get_db_connection() as conn:
        row = conn.execute("SELECT * FROM anywhere_jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None

def list_anywhere_jobs(limit: int = 50) -> List[dict]:
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM anywhere_jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

def update_anywhere_job(job_id: str, updates: dict):
    if not updates:
        return
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    fields = [f"{k} = ?" for k in updates.keys()]
    values = list(updates.values()) + [job_id]
    with get_db_connection() as conn:
        conn.execute(f"UPDATE anywhere_jobs SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

def get_next_queued_anywhere_job() -> Optional[dict]:
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT * FROM anywhere_jobs WHERE status = 'queued' ORDER BY created_at ASC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

def get_active_anywhere_jobs_count() -> int:
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) as count FROM anywhere_jobs WHERE status IN ('downloading', 'analyzing', 'processing')"
        ).fetchone()
        return row["count"] if row else 0

def delete_anywhere_job(job_id: str) -> bool:
    """Deletes an anywhere job and removes any uncompleted/temp files."""
    j = get_anywhere_job(job_id)
    if not j:
        return False
    # Clean up associated files on disk if not registered or temporary
    try:
        for f in ANYWHERE_STORAGE_DIR.glob(f"{job_id}_*"):
            try:
                f.unlink(missing_ok=True)
            except Exception:
                pass
    except Exception:
        pass
    with get_db_connection() as conn:
        conn.execute("DELETE FROM anywhere_jobs WHERE id = ?", (job_id,))
        conn.commit()
    return True

def clean_stuck_anywhere_jobs() -> int:
    """Removes or cleans stuck/cancelled/failed jobs from queue history."""
    with get_db_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM anywhere_jobs WHERE status IN ('cancelled', 'failed') OR (status IN ('downloading', 'analyzing', 'queued') AND progress < 100.0)"
        )
        count = cursor.rowcount
        conn.commit()
        return count

# File Operations
def register_anywhere_file(file_id: str, job_id: str, title: str, filename: str, file_path: str, file_size: int, media_type: str, retention_hours: int = 24) -> dict:
    now_dt = datetime.now(timezone.utc)
    expires_dt = now_dt + timedelta(hours=retention_hours)
    now = now_dt.isoformat()
    expires_at = expires_dt.isoformat()
    with get_db_connection() as conn:
        conn.execute("""
            INSERT INTO anywhere_files (
                id, job_id, title, filename, file_path, file_size, media_type, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (file_id, job_id, title, filename, file_path, file_size, media_type, now, expires_at))
        conn.commit()
    return get_anywhere_file(file_id)

def get_anywhere_file(file_id: str) -> Optional[dict]:
    with get_db_connection() as conn:
        row = conn.execute("SELECT * FROM anywhere_files WHERE id = ?", (file_id,)).fetchone()
        return dict(row) if row else None

def list_anywhere_files(limit: int = 50) -> List[dict]:
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM anywhere_files ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

def delete_anywhere_file(file_id: str) -> bool:
    f = get_anywhere_file(file_id)
    if not f:
        return False
    # Remove from disk
    try:
        Path(f["file_path"]).unlink(missing_ok=True)
    except Exception as e:
        logger.warning(f"Could not delete physical file {f['file_path']}: {e}")
    with get_db_connection() as conn:
        conn.execute("DELETE FROM anywhere_files WHERE id = ?", (file_id,))
        conn.commit()
    return True

def get_expired_anywhere_files(current_iso: Optional[str] = None) -> List[dict]:
    if not current_iso:
        current_iso = datetime.now(timezone.utc).isoformat()
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM anywhere_files WHERE expires_at <= ?", (current_iso,)
        ).fetchall()
        return [dict(r) for r in rows]

# Settings Operations
def save_anywhere_setting(key: str, value: str):
    with get_db_connection() as conn:
        conn.execute(
            "INSERT INTO anywhere_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value)
        )
        conn.commit()

def get_anywhere_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    with get_db_connection() as conn:
        row = conn.execute("SELECT value FROM anywhere_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

def get_anywhere_blocklist() -> List[str]:
    val = get_anywhere_setting("blocklist", "[]")
    try:
        data = json.loads(val)
        return data if isinstance(data, list) else []
    except Exception:
        return []

def set_anywhere_blocklist(blocklist: List[str]):
    save_anywhere_setting("blocklist", json.dumps([b.strip().lower() for b in blocklist if b.strip()]))
