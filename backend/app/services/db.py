import sqlite3
import json
import logging
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
from app.config import settings
from app.services.security import encrypt_secret, decrypt_secret

logger = logging.getLogger(__name__)

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(settings.DB_PATH), timeout=10.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
    except Exception:
        pass
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize database tables."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # Settings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value_enc TEXT,
                updated_at TEXT
            )
        """)
        
        # Jobs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                stage TEXT NOT NULL,
                progress INTEGER DEFAULT 0,
                current_step TEXT,
                error_message TEXT,
                source_title TEXT,
                source_duration REAL,
                source_file TEXT,
                payload_json TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)
        
        # Clips table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clips (
                id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL,
                clip_index INTEGER,
                start_time REAL,
                end_time REAL,
                duration REAL,
                virality_score INTEGER,
                trend_score INTEGER,
                is_trending INTEGER DEFAULT 0,
                hook_line TEXT,
                title_variations_json TEXT,
                caption TEXT,
                hashtags_json TEXT,
                subtitles_json TEXT,
                video_path TEXT,
                video_url TEXT,
                thumbnail_url TEXT,
                resolution TEXT,
                fps INTEGER,
                format TEXT,
                crop_mode TEXT,
                status TEXT DEFAULT 'ready',
                created_at TEXT,
                FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
            )
        """)
        
        # Trends cache table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trends_cache (
                id TEXT PRIMARY KEY,
                platform TEXT,
                category TEXT,
                country TEXT,
                growth TEXT,
                velocity_score INTEGER,
                data_json TEXT,
                last_updated TEXT
            )
        """)
        
        # Migrations: Add new columns if not already existing
        migrations = [
            ("jobs", "target_clip_count", "INTEGER DEFAULT 5"),
            ("jobs", "actual_clip_count", "INTEGER DEFAULT 0"),
            ("jobs", "notice_message", "TEXT"),
            ("jobs", "transcript_json", "TEXT"),
            ("jobs", "debug_report_json", "TEXT"),
            ("clips", "auto_adjusted", "INTEGER DEFAULT 0"),
            ("clips", "adjustment_note", "TEXT"),
            ("clips", "is_lower_potential", "INTEGER DEFAULT 0"),
        ]
        for tbl, col, col_type in migrations:
            try:
                cursor.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {col_type}")
            except sqlite3.OperationalError:
                pass # Column already exists
        
        conn.commit()
    logger.info("Database initialized successfully at %s", settings.DB_PATH)

# Settings accessors
def save_setting(key: str, plain_value: str):
    enc = encrypt_secret(plain_value)
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO app_settings (key, value_enc, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value_enc = excluded.value_enc, updated_at = excluded.updated_at
        """, (key, enc, now))
        conn.commit()

def get_setting(key: str, default: str = "") -> str:
    with get_connection() as conn:
        row = conn.execute("SELECT value_enc FROM app_settings WHERE key = ?", (key,)).fetchone()
        if row and row["value_enc"]:
            dec = decrypt_secret(row["value_enc"])
            return dec if dec else default
        return default

# Job CRUD
def create_job_record(job_id: str, payload: Dict[str, Any], source_file: Optional[str] = None, target_clip_count: int = 5) -> Dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    record = {
        "id": job_id,
        "status": "queued",
        "stage": "queued",
        "progress": 0,
        "current_step": "Job queued for processing",
        "error_message": None,
        "source_title": None,
        "source_duration": None,
        "source_file": source_file,
        "payload_json": json.dumps(payload),
        "target_clip_count": target_clip_count,
        "actual_clip_count": 0,
        "notice_message": None,
        "transcript_json": None,
        "created_at": now,
        "updated_at": now
    }
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO jobs (id, status, stage, progress, current_step, error_message, source_title, source_duration, source_file, payload_json, target_clip_count, actual_clip_count, notice_message, transcript_json, created_at, updated_at)
            VALUES (:id, :status, :stage, :progress, :current_step, :error_message, :source_title, :source_duration, :source_file, :payload_json, :target_clip_count, :actual_clip_count, :notice_message, :transcript_json, :created_at, :updated_at)
        """, record)
        conn.commit()
    return record

def update_job_progress(
    job_id: str,
    stage: str,
    progress: int,
    current_step: str,
    status: str = "processing",
    error: Optional[str] = None,
    title: Optional[str] = None,
    duration: Optional[float] = None,
    target_clip_count: Optional[int] = None,
    actual_clip_count: Optional[int] = None,
    notice_message: Optional[str] = None,
    transcript_json: Optional[str] = None,
    debug_report_json: Optional[str] = None
):
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute("""
            UPDATE jobs 
            SET stage = ?, progress = ?, current_step = ?, status = ?, error_message = coalesce(?, error_message),
                source_title = coalesce(?, source_title), source_duration = coalesce(?, source_duration),
                target_clip_count = coalesce(?, target_clip_count),
                actual_clip_count = coalesce(?, actual_clip_count),
                notice_message = coalesce(?, notice_message),
                transcript_json = coalesce(?, transcript_json),
                debug_report_json = coalesce(?, debug_report_json),
                updated_at = ?
            WHERE id = ?
        """, (stage, progress, current_step, status, error, title, duration, target_clip_count, actual_clip_count, notice_message, transcript_json, debug_report_json, now, job_id))
        conn.commit()

def save_job_debug_report(job_id: str, debug_report: Dict[str, Any]):
    """Saves structured debug report to jobs table and writes a human-readable log file to storage/logs/{job_id}.log."""
    try:
        debug_json = json.dumps(debug_report, indent=2)
        with get_connection() as conn:
            conn.execute("UPDATE jobs SET debug_report_json = ?, updated_at = ? WHERE id = ?",
                         (debug_json, datetime.now(timezone.utc).isoformat(), job_id))
            conn.commit()

        # Write to log file in storage/logs
        log_dir = settings.STORAGE_DIR / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"{job_id}.log"
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(f"=== VIRALREEL AI JOB DEBUG REPORT: {job_id} ===\n\n")
            for section, data in debug_report.items():
                f.write(f"[{section.upper()}]\n")
                if isinstance(data, (dict, list)):
                    f.write(json.dumps(data, indent=2) + "\n\n")
                else:
                    f.write(f"{data}\n\n")
        logger.info(f"Saved debug report log to {log_file}")
    except Exception as e:
        logger.warning(f"Could not persist debug report for {job_id}: {e}")

def get_job_record(job_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        if d.get("payload_json"):
            try:
                d["payload"] = json.loads(d["payload_json"])
            except Exception:
                d["payload"] = {}
        if d.get("debug_report_json"):
            try:
                d["debug_report"] = json.loads(d["debug_report_json"])
            except Exception:
                d["debug_report"] = None
        return d

def find_cached_job(
    url: str,
    num_clips: Optional[int],
    min_dur: int,
    max_dur: int,
    clip_count_mode: str,
    creation_mode: str = "split_parts",
    range_start: Optional[float] = None,
    range_end: Optional[float] = None,
    enable_subtitles: bool = True,
    show_part_label: bool = True,
    max_parts: int = 30,
    crop_mode: str = "auto_face",
    resolution: str = "1080x1920",
    subtitle_script: str = "auto",
    subtitle_position: str = "bottom",
    spoken_language: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Finds a previously completed job matching the exact URL and configuration settings.
    Returns the job dict if found with ready clips, or None.
    """
    if not url:
        return None
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM jobs 
            WHERE status = 'completed' AND payload_json LIKE ?
            ORDER BY created_at DESC LIMIT 10
        """, (f"%{url}%",)).fetchall()
        for r in rows:
            d = dict(r)
            if d.get("payload_json"):
                try:
                    p = json.loads(d["payload_json"])
                except Exception:
                    continue
                if p.get("url") == url:
                    p_min = int(p.get("min_clip_duration", 30))
                    p_max = int(p.get("max_clip_duration", 50))
                    p_mode = p.get("clip_count_mode", "auto")
                    p_creation = p.get("creation_mode", "ai_moments")
                    p_rs = p.get("range_start")
                    p_re = p.get("range_end")
                    p_subs = bool(p.get("enable_subtitles", True))
                    p_lbl = bool(p.get("show_part_label", True))
                    p_maxp = int(p.get("max_parts", 30))
                    p_crop = p.get("crop_mode", "auto_face")
                    p_res = p.get("resolution", "1080x1920")
                    p_script = p.get("subtitle_script", "auto")
                    p_pos = p.get("subtitle_position", "bottom")
                    p_spoken = p.get("spoken_language")
                    p_num = p.get("num_clips")
                    if p_num is not None:
                        try: p_num = int(p_num)
                        except Exception: p_num = None

                    if (
                        p_creation == creation_mode
                        and p_min == min_dur
                        and p_max == max_dur
                        and p_mode == clip_count_mode
                        and p_num == num_clips
                        and p_rs == range_start
                        and p_re == range_end
                        and p_subs == enable_subtitles
                        and p_lbl == show_part_label
                        and p_maxp == max_parts
                        and p_crop == crop_mode
                        and p_res == resolution
                        and p_script == subtitle_script
                        and p_pos == subtitle_position
                        and p_spoken == spoken_language
                    ):
                        clips = get_job_clips(d["id"])
                        if clips:
                            d["payload"] = p
                            d["clips"] = clips
                            if d.get("debug_report_json"):
                                try: d["debug_report"] = json.loads(d["debug_report_json"])
                                except Exception: d["debug_report"] = None
                            return d
    return None

def list_all_jobs(limit: int = 50) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        result = []
        for r in rows:
            item = dict(r)
            if item.get("payload_json"):
                item["payload"] = json.loads(item["payload_json"])
            result.append(item)
        return result

# Clips CRUD
def insert_clip_record(clip_dict: Dict[str, Any]):
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO clips (
                id, job_id, clip_index, start_time, end_time, duration,
                virality_score, trend_score, is_trending, hook_line,
                title_variations_json, caption, hashtags_json, subtitles_json,
                video_path, video_url, thumbnail_url, resolution, fps, format,
                crop_mode, auto_adjusted, adjustment_note, is_lower_potential, status, created_at
            ) VALUES (
                :id, :job_id, :index, :start_time, :end_time, :duration,
                :virality_score, :trend_score, :is_trending, :hook_line,
                :title_variations_json, :caption, :hashtags_json, :subtitles_json,
                :video_path, :video_url, :thumbnail_url, :resolution, :fps, :format,
                :crop_mode, :auto_adjusted, :adjustment_note, :is_lower_potential, :status, :created_at
            )
        """, {
            "id": clip_dict["id"],
            "job_id": clip_dict["job_id"],
            "index": clip_dict.get("index", 1),
            "start_time": clip_dict["start_time"],
            "end_time": clip_dict["end_time"],
            "duration": clip_dict["duration"],
            "virality_score": clip_dict.get("virality_score", 80),
            "trend_score": clip_dict.get("trend_score", 0),
            "is_trending": 1 if clip_dict.get("is_trending") else 0,
            "hook_line": clip_dict.get("hook_line", ""),
            "title_variations_json": json.dumps(clip_dict.get("title_variations", {})),
            "caption": clip_dict.get("caption", ""),
            "hashtags_json": json.dumps(clip_dict.get("hashtags", [])),
            "subtitles_json": json.dumps(clip_dict.get("subtitles", [])),
            "video_path": clip_dict.get("video_path"),
            "video_url": clip_dict.get("video_url"),
            "thumbnail_url": clip_dict.get("thumbnail_url"),
            "resolution": clip_dict.get("resolution", "1080x1920"),
            "fps": clip_dict.get("fps", 30),
            "format": clip_dict.get("format", "mp4"),
            "crop_mode": clip_dict.get("crop_mode", "auto_face"),
            "auto_adjusted": 1 if clip_dict.get("auto_adjusted") else 0,
            "adjustment_note": clip_dict.get("adjustment_note"),
            "is_lower_potential": 1 if clip_dict.get("is_lower_potential") else 0,
            "status": clip_dict.get("status", "ready"),
            "created_at": now
        })
        conn.commit()

def get_job_clips(job_id: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM clips WHERE job_id = ? ORDER BY clip_index ASC", (job_id,)).fetchall()
        clips = []
        for r in rows:
            c = dict(r)
            c["title_variations"] = json.loads(c["title_variations_json"]) if c.get("title_variations_json") else {}
            c["hashtags"] = json.loads(c["hashtags_json"]) if c.get("hashtags_json") else []
            c["subtitles"] = json.loads(c["subtitles_json"]) if c.get("subtitles_json") else []
            c["is_trending"] = bool(c.get("is_trending"))
            c["auto_adjusted"] = bool(c.get("auto_adjusted"))
            c["adjustment_note"] = c.get("adjustment_note")
            c["is_lower_potential"] = bool(c.get("is_lower_potential"))
            clips.append(c)
        return clips

def update_clip_record(clip_id: str, updates: Dict[str, Any]):
    fields = []
    values = []
    for k, v in updates.items():
        if k in ("title_variations", "hashtags", "subtitles"):
            fields.append(f"{k}_json = ?")
            values.append(json.dumps(v))
        elif k == "is_trending":
            fields.append("is_trending = ?")
            values.append(1 if v else 0)
        else:
            fields.append(f"{k} = ?")
            values.append(v)
    values.append(clip_id)
    with get_connection() as conn:
        conn.execute(f"UPDATE clips SET {', '.join(fields)} WHERE id = ?", tuple(values))
        conn.commit()

def get_clip_by_id(clip_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
        if not row:
            return None
        c = dict(row)
        c["title_variations"] = json.loads(c["title_variations_json"]) if c.get("title_variations_json") else {}
        c["hashtags"] = json.loads(c["hashtags_json"]) if c.get("hashtags_json") else []
        c["subtitles"] = json.loads(c["subtitles_json"]) if c.get("subtitles_json") else []
        c["is_trending"] = bool(c.get("is_trending"))
        return c

# Initialize upon module import
init_db()
