import asyncio
import logging
import uuid
from typing import Dict, Any, Optional

from .db import (
    get_anywhere_job,
    update_anywhere_job,
    get_next_queued_anywhere_job,
    get_active_anywhere_jobs_count,
    register_anywhere_file,
    list_anywhere_jobs
)
from .downloader import run_anywhere_download_task, cancel_active_anywhere_job

logger = logging.getLogger("AnywhereQueue")

MAX_CONCURRENT_ANYWHERE_DOWNLOADS = 3
_worker_task: Optional[asyncio.Task] = None
_stop_event = asyncio.Event()

def progress_update_handler(job_id: str, progress: float, speed: str, eta: str):
    try:
        update_anywhere_job(job_id, {
            "progress": round(progress, 1),
            "speed": speed,
            "eta": eta
        })
    except Exception as e:
        logger.debug(f"Progress update failed for {job_id}: {e}")

async def process_single_job(job: dict):
    job_id = job["id"]
    logger.info(f"Processing Anywhere Job {job_id}: {job.get('title') or job['url']}")
    
    update_anywhere_job(job_id, {
        "status": "downloading",
        "progress": 5.0,
        "speed": "Starting...",
        "eta": "Calculating..."
    })

    try:
        payload = {}
        if job.get("request_payload"):
            import json
            try:
                payload = json.loads(job["request_payload"])
            except Exception:
                pass

        def cb(prog, spd, et):
            progress_update_handler(job_id, prog, spd, et)

        # Run download in thread to keep asyncio event loop responsive
        result = await asyncio.to_thread(
            run_anywhere_download_task,
            job_id=job_id,
            url=job["url"],
            title=job.get("title"),
            download_type=job.get("download_type", "video_audio"),
            quality=job.get("quality", "best"),
            container=job.get("container", "mp4"),
            format_id=payload.get("format_id"),
            start_time=payload.get("start_time"),
            end_time=payload.get("end_time"),
            audio_format=payload.get("audio_format", "mp3"),
            subtitle_lang=payload.get("subtitle_lang", "en"),
            cookies=payload.get("cookies"),
            progress_callback=cb
        )

        # Register file into anywhere_files
        file_id = f"file_{uuid.uuid4().hex[:10]}"
        f_rec = register_anywhere_file(
            file_id=file_id,
            job_id=job_id,
            title=result.get("title") or job.get("title") or "Download",
            filename=result["filename"],
            file_path=result["file_path"],
            file_size=result["file_size"],
            media_type=result["media_type"],
            retention_hours=24
        )

        update_anywhere_job(job_id, {
            "status": "completed",
            "progress": 100.0,
            "speed": "Done",
            "eta": "0:00",
            "file_id": file_id,
            "file_path": result["file_path"],
            "file_size": result["file_size"]
        })
        logger.info(f"Anywhere Job {job_id} successfully completed. Registered {file_id}")

    except Exception as e:
        import re
        logger.exception(f"Error processing anywhere job {job_id}")
        raw_err = str(e)
        clean_err = re.sub(r'\x1b\[[0-9;]*m', '', raw_err).strip()
        if clean_err.startswith("ERROR:"):
            clean_err = clean_err[6:].strip()

        tech_details = getattr(e, "technical_details", None)
        raw_file = getattr(e, "raw_file_path", None)

        status = "cancelled" if "cancelled" in clean_err.lower() else "failed"
        updates = {
            "status": status,
            "error_message": clean_err,
            "speed": "Error",
            "eta": "--:--"
        }
        if tech_details:
            updates["technical_details"] = tech_details
        if raw_file:
            updates["raw_file_path"] = raw_file

        update_anywhere_job(job_id, updates)

async def anywhere_queue_dispatcher():
    """Background queue scheduler that manages max concurrent downloads."""
    logger.info("Anywhere Queue Dispatcher started.")
    
    # Recover any jobs interrupted during shutdown
    with_interrupted = list_anywhere_jobs(limit=100)
    for j in with_interrupted:
        if j["status"] in ("downloading", "analyzing", "processing"):
            logger.info(f"Resetting interrupted anywhere job {j['id']} to queued")
            update_anywhere_job(j["id"], {
                "status": "queued",
                "progress": 0.0,
                "speed": "Restarted",
                "eta": "--:--"
            })

    active_tasks = set()

    while not _stop_event.is_set():
        try:
            # Clean up finished tasks
            active_tasks = {t for t in active_tasks if not t.done()}

            while len(active_tasks) < MAX_CONCURRENT_ANYWHERE_DOWNLOADS:
                job = get_next_queued_anywhere_job()
                if not job:
                    break
                # Mark as starting so next poll doesn't duplicate it
                update_anywhere_job(job["id"], {"status": "analyzing"})
                task = asyncio.create_task(process_single_job(job))
                active_tasks.add(task)

            await asyncio.sleep(1.0)
        except Exception as e:
            logger.exception("Error in anywhere dispatcher loop")
            await asyncio.sleep(2.0)

def start_anywhere_queue():
    global _worker_task, _stop_event
    _stop_event.clear()
    if _worker_task is None or _worker_task.done():
        _worker_task = asyncio.create_task(anywhere_queue_dispatcher())

def stop_anywhere_queue():
    global _stop_event
    _stop_event.set()
