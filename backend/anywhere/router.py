import os
import uuid
import json
import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List

from fastapi import APIRouter, HTTPException, BackgroundTasks, Query
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse

from app.config import settings
from .models import (
    AnalyzeRequest, AnalyzeResponse,
    DownloadRequest, BatchDownloadRequest,
    AnywhereJobResponse, AnywhereFileResponse,
    AnywhereSettingsModel, SettingsUpdatePayload
)
from .db import (
    create_anywhere_job, get_anywhere_job, list_anywhere_jobs, update_anywhere_job,
    register_anywhere_file, get_anywhere_file, list_anywhere_files, delete_anywhere_file,
    delete_anywhere_job, clean_stuck_anywhere_jobs,
    get_anywhere_setting, save_anywhere_setting, get_anywhere_blocklist, set_anywhere_blocklist
)
from .downloader import (
    inspect_url_anywhere, cancel_active_anywhere_job, format_bytes
)
from .engine_updater import get_ytdlp_version, update_ytdlp_engine
from .queue import start_anywhere_queue
from .security import validate_anywhere_url, check_url_redirects_safe

logger = logging.getLogger("AnywhereRouter")

router = APIRouter(tags=["anywhere"])

@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_url_endpoint(req: AnalyzeRequest):
    """
    Analyze any web link, extracting formats, duration, thumbnails, or embedded videos.
    Enforces SSRF and DRM restrictions.
    """
    blocklist = get_anywhere_blocklist()
    # Check SSRF and DRM
    is_safe, msg, code = await check_url_redirects_safe(req.url, blocklist)
    if not is_safe:
        raise HTTPException(status_code=400, detail=msg)

    try:
        data = await asyncio.to_thread(
            inspect_url_anywhere,
            url=req.url,
            cookies=req.cookies,
            deep_detect=req.deep_detect,
            custom_blocklist=blocklist
        )
        return data
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.exception(f"Inspection error for {req.url}")
        raise HTTPException(status_code=500, detail=f"Failed to analyze URL: {str(e)}")

@router.post("/download")
async def start_download_endpoint(req: DownloadRequest):
    """Enqueue single video or audio download job."""
    blocklist = get_anywhere_blocklist()
    is_safe, msg, code = validate_anywhere_url(req.url, blocklist)
    if not is_safe:
        raise HTTPException(status_code=400, detail=msg)

    job_id = f"job_aw_{uuid.uuid4().hex[:10]}"
    job_rec = create_anywhere_job(
        job_id=job_id,
        url=req.url,
        title=req.title or "Downloading Media",
        payload=req.model_dump()
    )
    return {"job_id": job_id, "status": "queued"}

@router.post("/batch")
async def start_batch_download_endpoint(req: BatchDownloadRequest):
    """Enqueue multiple URLs to be downloaded sequentially / max 3 concurrent."""
    blocklist = get_anywhere_blocklist()
    valid_jobs = []
    errors = []

    for idx, u in enumerate(req.urls):
        url_clean = u.strip()
        if not url_clean:
            continue
        is_safe, msg, _ = validate_anywhere_url(url_clean, blocklist)
        if not is_safe:
            errors.append({"url": url_clean, "error": msg})
            continue

        opts = req.options.model_dump() if req.options else {}
        opts["url"] = url_clean
        opts.setdefault("download_type", "video_audio")
        opts.setdefault("quality", "best")
        opts.setdefault("container", "mp4")

        job_id = f"job_aw_{uuid.uuid4().hex[:10]}"
        create_anywhere_job(
            job_id=job_id,
            url=url_clean,
            title=f"Batch Item #{idx+1}",
            payload=opts
        )
        valid_jobs.append(job_id)

    return {
        "queued_jobs": valid_jobs,
        "count": len(valid_jobs),
        "rejected": errors
    }

@router.get("/jobs", response_model=List[AnywhereJobResponse])
async def list_jobs_endpoint():
    jobs = list_anywhere_jobs(limit=50)
    res = []
    for j in jobs:
        res.append(AnywhereJobResponse(
            id=j["id"],
            url=j["url"],
            title=j.get("title") or "Media Download",
            status=j["status"],
            progress=j.get("progress") or 0.0,
            speed=j.get("speed") or "0 KB/s",
            eta=j.get("eta") or "--:--",
            download_type=j.get("download_type") or "video_audio",
            quality=j.get("quality") or "best",
            container=j.get("container") or "mp4",
            error_message=j.get("error_message"),
            technical_details=j.get("technical_details"),
            raw_file_path=j.get("raw_file_path"),
            file_id=j.get("file_id"),
            file_path=j.get("file_path"),
            file_size=j.get("file_size"),
            created_at=j["created_at"],
            updated_at=j["updated_at"]
        ))
    return res

@router.get("/jobs/{job_id}", response_model=AnywhereJobResponse)
async def get_job_endpoint(job_id: str):
    j = get_anywhere_job(job_id)
    if not j:
        raise HTTPException(status_code=404, detail="Job not found.")
    return AnywhereJobResponse(
        id=j["id"],
        url=j["url"],
        title=j.get("title") or "Media Download",
        status=j["status"],
        progress=j.get("progress") or 0.0,
        speed=j.get("speed") or "0 KB/s",
        eta=j.get("eta") or "--:--",
        download_type=j.get("download_type") or "video_audio",
        quality=j.get("quality") or "best",
        container=j.get("container") or "mp4",
        error_message=j.get("error_message"),
        technical_details=j.get("technical_details"),
        raw_file_path=j.get("raw_file_path"),
        file_id=j.get("file_id"),
        file_path=j.get("file_path"),
        file_size=j.get("file_size"),
        created_at=j["created_at"],
        updated_at=j["updated_at"]
    )

@router.get("/jobs/{job_id}/events")
async def stream_job_events_endpoint(job_id: str):
    """Server-Sent Events (SSE) for live anywhere download progress."""
    async def event_generator():
        last_prog = -1.0
        last_status = ""
        while True:
            j = get_anywhere_job(job_id)
            if not j:
                yield f"data: {json.dumps({'error': 'Job not found'})}\n\n"
                break

            curr_prog = j.get("progress", 0.0)
            curr_status = j.get("status", "")
            if curr_prog != last_prog or curr_status != last_status:
                last_prog = curr_prog
                last_status = curr_status
                data = {
                    "id": j["id"],
                    "status": curr_status,
                    "progress": curr_prog,
                    "speed": j.get("speed", "0 KB/s"),
                    "eta": j.get("eta", "--:--"),
                    "file_id": j.get("file_id"),
                    "error_message": j.get("error_message")
                }
                yield f"data: {json.dumps(data)}\n\n"

            if curr_status in ("completed", "failed", "cancelled", "paused"):
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@router.post("/jobs/{job_id}/pause")
async def pause_job_endpoint(job_id: str):
    j = get_anywhere_job(job_id)
    if not j:
        raise HTTPException(status_code=404, detail="Job not found.")
    cancel_active_anywhere_job(job_id)
    update_anywhere_job(job_id, {"status": "paused", "speed": "Paused"})
    return {"success": True, "message": "Job paused."}

@router.post("/jobs/{job_id}/resume")
async def resume_job_endpoint(job_id: str):
    j = get_anywhere_job(job_id)
    if not j:
        raise HTTPException(status_code=404, detail="Job not found.")
    update_anywhere_job(job_id, {"status": "queued", "speed": "Resuming..."})
    return {"success": True, "message": "Job resumed and queued."}

@router.post("/jobs/{job_id}/cancel")
async def cancel_job_endpoint(job_id: str):
    j = get_anywhere_job(job_id)
    if not j:
        raise HTTPException(status_code=404, detail="Job not found.")
    cancel_active_anywhere_job(job_id)
    update_anywhere_job(job_id, {"status": "cancelled", "speed": "Cancelled"})
    return {"success": True, "message": "Job cancelled."}

@router.post("/jobs/{job_id}/retry")
async def retry_job_endpoint(job_id: str):
    j = get_anywhere_job(job_id)
    if not j:
        raise HTTPException(status_code=404, detail="Job not found.")
    update_anywhere_job(job_id, {
        "status": "queued",
        "progress": 0.0,
        "speed": "Retrying...",
        "eta": "--:--",
        "error_message": None,
        "technical_details": None,
        "raw_file_path": None
    })
    return {"success": True, "message": "Job re-queued for retry."}

@router.delete("/jobs/{job_id}")
async def delete_job_endpoint(job_id: str):
    """Deletes job and associated uncompleted temp files."""
    j = get_anywhere_job(job_id)
    if not j:
        raise HTTPException(status_code=404, detail="Job not found.")
    cancel_active_anywhere_job(job_id)
    delete_anywhere_job(job_id)
    return {"success": True, "message": "Job deleted."}

@router.post("/queue/cleanup")
async def cleanup_queue_endpoint():
    """Removes all failed, cancelled, and stuck jobs from the queue."""
    count = clean_stuck_anywhere_jobs()
    return {"success": True, "cleaned_count": count}

@router.post("/jobs/{job_id}/save-raw")
async def save_raw_endpoint(job_id: str):
    """Saves the raw downloaded stream/part file when postprocessing/conversion failed."""
    j = get_anywhere_job(job_id)
    if not j:
        raise HTTPException(status_code=404, detail="Job not found.")
    raw_path_str = j.get("raw_file_path")
    if not raw_path_str or not Path(raw_path_str).exists():
        # Look for any matching file in storage/anywhere
        candidates = [
            f for f in Path(settings.STORAGE_DIR / "anywhere").glob(f"{job_id}_*")
            if f.is_file() and not f.name.startswith("cookie_") and f.stat().st_size > 0
        ]
        if candidates:
            candidates.sort(key=lambda x: x.stat().st_size, reverse=True)
            raw_path_str = str(candidates[0])
        else:
            raise HTTPException(status_code=400, detail="No raw downloaded file found on disk.")

    raw_path = Path(raw_path_str)
    file_id = f"file_{uuid.uuid4().hex[:10]}"
    ext = raw_path.suffix.replace(".", "").lower()
    mtype = "video/mp4" if ext in ("mp4", "mkv", "webm", "mov") else ("audio/mpeg" if ext == "mp3" else "application/octet-stream")
    
    register_anywhere_file(
        file_id=file_id,
        job_id=job_id,
        title=f"Raw - {j.get('title') or 'Media'}",
        filename=raw_path.name,
        file_path=str(raw_path),
        file_size=raw_path.stat().st_size,
        media_type=mtype
    )

    update_anywhere_job(job_id, {
        "status": "completed",
        "progress": 100.0,
        "speed": "Saved Raw",
        "eta": "0:00",
        "file_id": file_id,
        "file_path": str(raw_path),
        "file_size": raw_path.stat().st_size
    })
    return {"success": True, "file_id": file_id, "file_path": str(raw_path)}

# ==================== FILES ("MY DOWNLOADS") ====================

@router.get("/files", response_model=List[AnywhereFileResponse])
async def list_files_endpoint():
    files = list_anywhere_files(limit=50)
    now_dt = datetime.now(timezone.utc)
    res = []
    for f in files:
        exp_dt = datetime.fromisoformat(f["expires_at"])
        delta_hrs = max(0.0, (exp_dt - now_dt).total_seconds() / 3600.0)
        res.append(AnywhereFileResponse(
            id=f["id"],
            job_id=f["job_id"],
            title=f.get("title") or f["filename"],
            filename=f["filename"],
            file_size=f.get("file_size", 0),
            file_size_formatted=format_bytes(f.get("file_size")),
            media_type=f["media_type"],
            download_url=f"/api/anywhere/files/{f['id']}/download",
            stream_url=f"/api/anywhere/files/{f['id']}/stream",
            created_at=f["created_at"],
            expires_at=f["expires_at"],
            hours_remaining=round(delta_hrs, 1)
        ))
    return res

@router.get("/files/{file_id}/stream")
async def stream_file_endpoint(file_id: str):
    """In-browser preview player streaming."""
    f = get_anywhere_file(file_id)
    if not f or not Path(f["file_path"]).exists():
        raise HTTPException(status_code=404, detail="File not found or expired.")
    return FileResponse(f["file_path"], media_type=f["media_type"])

@router.get("/files/{file_id}/download")
async def download_file_to_device_endpoint(file_id: str):
    """Download-to-device attachment."""
    f = get_anywhere_file(file_id)
    if not f or not Path(f["file_path"]).exists():
        raise HTTPException(status_code=404, detail="File not found or expired.")
    return FileResponse(
        f["file_path"],
        media_type=f["media_type"],
        filename=f["filename"]
    )

@router.delete("/files/{file_id}")
async def delete_file_endpoint(file_id: str):
    ok = delete_anywhere_file(file_id)
    if not ok:
        raise HTTPException(status_code=404, detail="File not found.")
    return {"success": True, "message": "File deleted."}

# ==================== SETTINGS & ENGINE ====================

@router.get("/settings", response_model=AnywhereSettingsModel)
async def get_settings_endpoint():
    blocklist = get_anywhere_blocklist()
    yt_ver = get_ytdlp_version()
    yt_key = get_anywhere_setting("youtube_api_key") or settings.YOUTUBE_API_KEY
    return AnywhereSettingsModel(
        blocklist=blocklist,
        ytdlp_version=yt_ver,
        youtube_api_configured=bool(yt_key),
        youtube_api_key=yt_key[:4] + "****" if yt_key else None,
        max_concurrent_jobs=3,
        retention_hours=24
    )

@router.post("/settings")
async def update_settings_endpoint(payload: SettingsUpdatePayload):
    if payload.blocklist is not None:
        set_anywhere_blocklist(payload.blocklist)
    if payload.youtube_api_key is not None:
        save_anywhere_setting("youtube_api_key", payload.youtube_api_key.strip())
    return {"success": True, "message": "Anywhere settings updated."}

@router.post("/engine/update")
async def update_engine_endpoint():
    """Manual trigger to update yt-dlp to latest version."""
    ok, msg = await asyncio.to_thread(update_ytdlp_engine)
    if not ok:
        raise HTTPException(status_code=500, detail=msg)
    return {"success": True, "message": msg, "new_version": get_ytdlp_version()}

@router.get("/search")
async def search_video_endpoint(q: str = Query(...)):
    """Search YouTube Data API v3 if key configured."""
    yt_key = get_anywhere_setting("youtube_api_key") or settings.YOUTUBE_API_KEY
    if not yt_key:
        raise HTTPException(status_code=400, detail="YouTube Data API key is not configured in Settings.")
    
    try:
        from googleapiclient.discovery import build
        service = build("youtube", "v3", developerKey=yt_key)
        request = service.search().list(
            q=q,
            part="snippet",
            maxResults=10,
            type="video"
        )
        response = await asyncio.to_thread(request.execute)
        items = []
        for it in response.get("items", []):
            vid_id = it["id"]["videoId"]
            snip = it["snippet"]
            items.append({
                "url": f"https://www.youtube.com/watch?v={vid_id}",
                "title": snip.get("title"),
                "uploader": snip.get("channelTitle"),
                "thumbnail": snip.get("thumbnails", {}).get("high", {}).get("url"),
                "published_at": snip.get("publishedAt")
            })
        return {"results": items}
    except Exception as e:
        logger.exception("YouTube search error")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")
