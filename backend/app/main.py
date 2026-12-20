import gc
import os
import shutil
import sys
import time
import uuid
import json
import asyncio
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional, List, Dict, Any, Callable

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import settings
from app.models.job import JobCreate, JobStatus, JobStage
from app.models.clip import ClipModel, ClipUpdateRequest
from app.models.settings import SettingsPayload, SettingsResponse
from app.models.trend import TrendResponse
from app.services.db import (
    init_db, create_job_record, get_job_record, list_all_jobs,
    get_job_clips, get_clip_by_id, update_clip_record,
    save_setting, get_setting, find_cached_job, update_job_progress
)
from app.services.security import mask_secret, validate_url_safe
from app.services.downloader import (
    save_uploaded_file, DownloadError, InspectError,
    inspect_video_formats, download_and_edit_video,
    get_downloader_engine_status, update_downloader_engine, auto_update_ytdlp_engine
)
from app.services.subtitles import SUPPORTED_LANGUAGES, generate_tiktok_style_ass, cleanup_part_subtitle_files
from app.services.exporter import burn_subtitles_and_export, generate_thumbnail, package_clips_zip
from app.services.video_processor import process_vertical_clip
from app.services.cleaner import cleanup_old_files
from app.trends.engine import trend_engine
from app.workers.job_runner import run_pipeline_job, generate_more_clips_job

# Standalone Anywhere Link Download Module Registration
try:
    from anywhere import (
        anywhere_router, init_anywhere_db, start_anywhere_queue, run_periodic_anywhere_cleaner
    )
except ImportError:
    try:
        from backend.anywhere import (
            anywhere_router, init_anywhere_db, start_anywhere_queue, run_periodic_anywhere_cleaner
        )
    except ImportError:
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from anywhere import (
            anywhere_router, init_anywhere_db, start_anywhere_queue, run_periodic_anywhere_cleaner
        )

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("ViralReelApp")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    init_db()
    cleanup_old_files()
    init_anywhere_db()
    start_anywhere_queue()
    asyncio.create_task(run_periodic_anywhere_cleaner())
    # Pre-fetch baseline trends in background
    asyncio.create_task(trend_engine.get_all_trends(country=settings.DEFAULT_COUNTRY))
    # Auto-check and update downloader engine (yt-dlp) in background
    asyncio.create_task(auto_update_ytdlp_engine())
    yield
    # Shutdown
    logger.info("Shutting down ViralReel AI.")

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Turns any video link or upload into ready-to-post vertical Reels, Shorts, and TikToks.",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount standalone Anywhere module router
app.include_router(anywhere_router, prefix="/api/anywhere")

# Serve storage files statically if needed
app.mount("/static", StaticFiles(directory=str(settings.STORAGE_DIR)), name="static")

@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "storage": str(settings.STORAGE_DIR)
    }

# ==================== JOB ENDPOINTS ====================

@app.post("/api/jobs")
async def create_job(payload: JobCreate, background_tasks: BackgroundTasks):
    """Create a new short-form extraction job."""
    if payload.url:
        is_safe, msg = validate_url_safe(payload.url)
        if not is_safe:
            raise HTTPException(status_code=400, detail=f"Invalid or prohibited URL: {msg}")

    # Step 2 Cache check: return cached job if parameters match and not force_fresh
    if not payload.force_fresh and payload.url:
        cached = find_cached_job(
            url=payload.url,
            num_clips=payload.num_clips,
            min_dur=payload.min_clip_duration,
            max_dur=payload.max_clip_duration,
            clip_count_mode=payload.clip_count_mode,
            creation_mode=payload.creation_mode,
            range_start=payload.range_start,
            range_end=payload.range_end,
            enable_subtitles=payload.enable_subtitles,
            show_part_label=payload.show_part_label,
            max_parts=payload.max_parts,
            crop_mode=payload.crop_mode,
            resolution=payload.resolution,
            subtitle_script=payload.subtitle_script,
            subtitle_position=payload.subtitle_position,
            spoken_language=payload.spoken_language,
        )
        if cached:
            logger.info(f"Returning cached completed job {cached['id']} for URL {payload.url}")
            return {"job_id": cached["id"], "status": "completed", "cached": True}

    job_id = f"job_{uuid.uuid4().hex[:10]}"
    create_job_record(job_id=job_id, payload=payload.model_dump())
    
    # Start async pipeline
    background_tasks.add_task(run_pipeline_job, job_id)
    return {"job_id": job_id, "status": "queued"}

class EstimatePartsRequest(BaseModel):
    url: Optional[str] = None
    duration: Optional[float] = None
    min_clip_duration: int = 30
    max_clip_duration: int = 50
    range_start: Optional[float] = None
    range_end: Optional[float] = None

@app.post("/api/jobs/estimate-parts")
async def estimate_split_parts_endpoint(req: EstimatePartsRequest):
    """Estimate number of consecutive parts and processing time before starting a job."""
    from app.services.downloader import inspect_video_streams
    from app.services.video_splitter import compute_split_plan_preview

    dur = float(req.duration or 0.0)
    title = None
    if dur <= 0 and req.url:
        is_safe, msg = validate_url_safe(req.url)
        if not is_safe:
            raise HTTPException(status_code=400, detail=msg)
        info = await asyncio.to_thread(inspect_video_streams, req.url)
        dur = float(info.get("duration") or 0.0)
        title = info.get("title")

    if dur <= 0:
        raise HTTPException(status_code=400, detail="Could not determine video duration.")

    est = compute_split_plan_preview(
        total_duration=dur,
        min_duration=req.min_clip_duration,
        max_duration=req.max_clip_duration,
        range_start=req.range_start,
        range_end=req.range_end,
    )
    est["duration"] = dur
    est["title"] = title
    return est

@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)):
    """Upload local video file (up to 2 GB) with streaming storage."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing file name.")
    
    try:
        info = await save_uploaded_file(file, file.filename)
        return {
            "success": True,
            "source_file": info["file_path"],
            "title": info["title"],
            "duration": info["duration"],
            "width": info["width"],
            "height": info["height"]
        }
    except DownloadError as de:
        raise HTTPException(status_code=400, detail=str(de))
    except Exception as e:
        logger.exception("Upload failed")
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")

@app.post("/api/jobs/from-upload")
async def create_job_from_upload(
    source_file: str = Form(...),
    creation_mode: str = Form("split_parts"),
    target_language: str = Form("original"),
    subtitle_script: str = Form("auto"),
    subtitle_position: str = Form("bottom"),
    spoken_language: Optional[str] = Form(None),
    enable_subtitles: bool = Form(True),
    show_part_label: bool = Form(True),
    resolution: str = Form("1080x1920"),
    fps: int = Form(30),
    min_clip_duration: int = Form(30),
    max_clip_duration: int = Form(50),
    clip_count_mode: str = Form("auto"),
    num_clips: Optional[int] = Form(None),
    max_parts: int = Form(30),
    range_start: Optional[float] = Form(None),
    range_end: Optional[float] = Form(None),
    crop_mode: str = Form("auto_face"),
    enable_trend_mode: bool = Form(False),
    target_trend_id: Optional[str] = Form(None),
    enable_ai_upscale: bool = Form(False),
    force_fresh: bool = Form(False),
    background_tasks: BackgroundTasks = BackgroundTasks()
):
    if not Path(source_file).exists():
        raise HTTPException(status_code=404, detail="Uploaded source video file was not found on server.")

    job_id = f"job_{uuid.uuid4().hex[:10]}"
    payload = {
        "url": None,
        "source_file": source_file,
        "creation_mode": creation_mode,
        "target_language": target_language,
        "subtitle_language": target_language,
        "subtitle_script": subtitle_script,
        "subtitle_position": subtitle_position,
        "spoken_language": spoken_language,
        "enable_subtitles": enable_subtitles,
        "show_part_label": show_part_label,
        "resolution": resolution,
        "fps": fps,
        "min_clip_duration": min_clip_duration,
        "max_clip_duration": max_clip_duration,
        "clip_count_mode": clip_count_mode,
        "num_clips": num_clips,
        "max_parts": max_parts,
        "range_start": range_start,
        "range_end": range_end,
        "crop_mode": crop_mode,
        "enable_trend_mode": enable_trend_mode,
        "target_trend_id": target_trend_id,
        "enable_ai_upscale": enable_ai_upscale,
        "force_fresh": force_fresh
    }
    create_job_record(job_id=job_id, payload=payload, source_file=source_file)
    background_tasks.add_task(run_pipeline_job, job_id)
    return {"job_id": job_id, "status": "queued"}

@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    """Retrieve job execution progress and results."""
    rec = get_job_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found.")
    
    clips = get_job_clips(job_id)
    payload = rec.get("payload") or {}
    dbg = rec.get("debug_report") or {}
    from app.services.subtitle_script import normalize_language_code
    video_meta = dbg.get("video_metadata") or {}
    raw_detected_lang = video_meta.get("detected_language")
    if not raw_detected_lang and rec.get("transcript_json"):
        try:
            raw_detected_lang = json.loads(rec["transcript_json"]).get("language")
        except Exception:
            raw_detected_lang = None
    detected_lang = normalize_language_code(raw_detected_lang) if raw_detected_lang else None
    eff_script = video_meta.get("subtitle_script") or payload.get("subtitle_script", "auto")
    eff_pos = video_meta.get("subtitle_position") or payload.get("subtitle_position", "bottom")
    return {
        "id": rec["id"],
        "status": rec["status"],
        "stage": rec["stage"],
        "progress": rec["progress"],
        "current_step": rec["current_step"],
        "error_message": rec["error_message"],
        "source_title": rec["source_title"],
        "source_duration": rec["source_duration"],
        "creation_mode": payload.get("creation_mode", "ai_moments"),
        "detected_language": detected_lang,
        "subtitle_script": eff_script,
        "subtitle_position": eff_pos,
        "source_has_text": bool(video_meta.get("source_has_text", False)),
        "is_music_video": bool(video_meta.get("is_music_video", False)),
        "target_clip_count": rec.get("target_clip_count", 5),
        "actual_clip_count": rec.get("actual_clip_count", len(clips)),
        "notice_message": rec.get("notice_message"),
        "created_at": rec["created_at"],
        "updated_at": rec["updated_at"],
        "clips": clips,
        "debug_report": dbg or None
    }

@app.get("/api/jobs/{job_id}/events")
async def stream_job_events(job_id: str):
    """Server-Sent Events (SSE) endpoint for real-time progress bar updates."""
    async def event_generator():
        last_progress = -1
        last_step = ""
        while True:
            rec = get_job_record(job_id)
            if not rec:
                yield f"data: {json.dumps({'error': 'Job not found'})}\n\n"
                break
                
            curr_progress = rec["progress"]
            curr_step = rec["current_step"]
            status = rec["status"]

            # Push tick if changed
            if curr_progress != last_progress or curr_step != last_step:
                last_progress = curr_progress
                last_step = curr_step
                data = {
                    "job_id": job_id,
                    "stage": rec["stage"],
                    "progress": curr_progress,
                    "current_step": curr_step,
                    "status": status,
                    "target_clip_count": rec.get("target_clip_count", 5),
                    "actual_clip_count": rec.get("actual_clip_count", 0),
                    "notice_message": rec.get("notice_message"),
                    "error_message": rec["error_message"]
                }
                yield f"data: {json.dumps(data)}\n\n"

            if status in ("completed", "failed"):
                break

            await asyncio.sleep(0.8)

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.post("/api/jobs/{job_id}/retry")
async def retry_job(job_id: str, background_tasks: BackgroundTasks):
    """Restart a failed or interrupted job with identical input settings."""
    rec = get_job_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found.")

    update_job_progress(
        job_id,
        stage="downloading",
        progress=10,
        current_step="Retrying job from start...",
        status="processing",
        error=None
    )
    background_tasks.add_task(run_pipeline_job, job_id)
    return {"job_id": job_id, "status": "requeued"}

@app.post("/api/jobs/{job_id}/generate-more")
async def generate_more_clips_endpoint(
    job_id: str,
    payload: Optional[dict] = None,
    background_tasks: BackgroundTasks = BackgroundTasks()
):
    """Finds N more clips without repeating existing ones and without re-downloading or re-transcribing."""
    rec = get_job_record(job_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Job not found.")

    count = 3
    if payload and "count" in payload:
        try:
            count = max(1, min(20, int(payload["count"])))
        except (ValueError, TypeError):
            count = 3

    background_tasks.add_task(generate_more_clips_job, job_id, count)
    return {
        "status": "queued",
        "message": f"Queued generation of {count} more viral clips without re-downloading source."
    }

# ==================== CLIPS ENDPOINTS ====================

@app.get("/api/jobs/{job_id}/clips")
async def get_clips_for_job(job_id: str):
    return get_job_clips(job_id)

@app.get("/api/clips/{clip_id}")
async def get_clip(clip_id: str):
    clip = get_clip_by_id(clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found.")
    return clip

_RERENDER_TASKS: Dict[str, Dict[str, Any]] = {}
_RERENDER_ASYNCIO: Dict[str, asyncio.Task] = {}


def _safe_unlink(path: Optional[str]):
    if not path:
        return
    p = Path(path)
    if not p.exists():
        return
    for _ in range(3):
        try:
            p.unlink(missing_ok=True)
            return
        except PermissionError:
            gc.collect()
            time.sleep(0.15)
        except Exception:
            return


def _serialize_subtitles(subs: Optional[List[Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for s in subs or []:
        if hasattr(s, "model_dump"):
            out.append(s.model_dump())
        elif isinstance(s, dict):
            out.append(dict(s))
    return out


async def _execute_clip_rerender(
    clip_id: str,
    payload: ClipUpdateRequest,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Dict[str, Any]:
    def _report(pct: int, step: str):
        if progress_cb:
            progress_cb(pct, step)

    clip = get_clip_by_id(clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found.")

    job_rec = get_job_record(clip["job_id"])
    if not job_rec:
        raise HTTPException(status_code=400, detail="Job record not found.")

    job_payload = job_rec.get("payload") or {}
    dbg_meta = (job_rec.get("debug_report") or {}).get("video_metadata") or {}
    source_path = job_rec.get("source_file")
    temp_url_slice: Optional[str] = None
    start_time = payload.start_time if payload.start_time is not None else clip["start_time"]
    end_time = payload.end_time if payload.end_time is not None else clip["end_time"]
    duration = end_time - start_time
    resolution = payload.resolution or clip["resolution"]
    fps = payload.fps or clip["fps"]
    crop_mode = payload.crop_mode or clip["crop_mode"]

    clean_cache_dir = settings.STORAGE_DIR / "cache" / "clean_cuts"
    clean_cache_dir.mkdir(parents=True, exist_ok=True)
    cached_clean_cut = clean_cache_dir / f"{clip_id}_raw.mp4"

    trim_or_crop_changed = (
        payload.start_time is not None
        or payload.end_time is not None
        or (payload.crop_mode is not None and payload.crop_mode != clip.get("crop_mode"))
    )

    temp_raw = str(settings.CLIPS_DIR / f"{clip_id}_recrop_raw.mp4")
    final_crop_mode = crop_mode
    working_clean_input: Optional[str] = None
    delete_working_after = True

    if cached_clean_cut.exists() and not trim_or_crop_changed:
        _report(25, "Using cached clean video cut...")
        working_clean_input = str(cached_clean_cut)
        delete_working_after = False
    else:
        _report(15, "Fetching clean source segment...")
        if not source_path or not Path(source_path).exists():
            job_url = job_payload.get("url")
            if not job_url:
                raise HTTPException(status_code=400, detail="Original source video is required for re-render.")
            from app.services.downloader import download_video_section
            temp_url_slice = str(settings.CLIPS_DIR / f"{clip_id}_recrop_src.mp4")
            ok_dl = await asyncio.to_thread(download_video_section, job_url, start_time, duration, temp_url_slice)
            if not ok_dl or not Path(temp_url_slice).exists():
                raise HTTPException(status_code=500, detail="Failed to fetch source clip range for re-render.")
            source_path = temp_url_slice
            crop_start = 0.0
        else:
            crop_start = start_time

        _report(35, "Preparing clean 9:16 layout frames...")
        ok, final_crop_mode = await asyncio.to_thread(
            process_vertical_clip,
            source_path=source_path,
            start_time=crop_start,
            duration=duration,
            output_path=temp_raw,
            crop_mode=crop_mode,
            fps=fps
        )
        _safe_unlink(temp_url_slice)
        if not ok or not Path(temp_raw).exists():
            raise HTTPException(status_code=500, detail="Re-cropping clip failed.")
        try:
            shutil.copy2(temp_raw, str(cached_clean_cut))
        except Exception:
            pass
        working_clean_input = temp_raw
        delete_working_after = True

    # Subtitles & optional script/language override
    _report(55, "Preparing subtitle script & single-block layout...")
    subtitles = _serialize_subtitles(payload.subtitles) if payload.subtitles is not None else _serialize_subtitles(clip["subtitles"])
    eff_script = payload.subtitle_script or dbg_meta.get("subtitle_script") or job_payload.get("subtitle_script", "auto")

    if (eff_script or "").strip().lower() == "off":
        subtitles = []
    elif payload.subtitle_script or payload.spoken_language:
        from app.services.video_splitter import slice_transcript_for_part
        from app.services.subtitle_script import apply_subtitle_script_rules, normalize_language_code

        base_subs = subtitles
        if job_rec.get("transcript_json"):
            try:
                t_data = json.loads(job_rec["transcript_json"])
                base_subs, _ = slice_transcript_for_part(t_data, start_time, end_time)
            except Exception:
                pass
        eff_lang = normalize_language_code(
            payload.spoken_language or dbg_meta.get("detected_language") or "en"
        )
        if not base_subs:
            raise HTTPException(
                status_code=400,
                detail="No transcript segments are available for this part to build subtitles.",
            )
        subtitles, eff_script, _ = await apply_subtitle_script_rules(
            segments=base_subs,
            subtitle_script=eff_script,
            detected_language=eff_lang,
            target_language=job_payload.get("target_language", "original"),
        )

    # Preserve Part badge if applicable
    part_label = None
    if job_payload.get("creation_mode") == "split_parts" and job_payload.get("show_part_label", True):
        total_p = job_rec.get("target_clip_count") or len(get_job_clips(clip["job_id"])) or 1
        part_label = f"Part {clip.get('clip_index', 1)}/{total_p}"

    eff_sub_pos = payload.subtitle_position or (
        "below_video" if dbg_meta.get("source_has_text") else (dbg_meta.get("subtitle_position") or "bottom")
    )

    # Clean stale .ass/.srt files for this part before generating fresh ASS
    cleanup_part_subtitle_files(clip_id)
    ass_path: Optional[str] = None
    if subtitles or part_label:
        ass_path = str(settings.SUBTITLES_DIR / f"{clip_id}.ass")
        generate_tiktok_style_ass(
            segments=subtitles,
            output_ass_path=ass_path,
            custom_style=payload.subtitle_style,
            part_label=part_label,
            clip_duration=duration,
            subtitle_position=eff_sub_pos,
        )

    _report(75, "Rendering MP4 with libass subtitles...")
    final_path = clip["video_path"] or str(settings.CLIPS_DIR / f"{clip_id}.mp4")
    tmp_out = f"{final_path}.rerender.tmp.mp4"
    render_ok = await asyncio.to_thread(
        burn_subtitles_and_export,
        input_clip_path=working_clean_input,
        ass_subtitle_path=ass_path,
        output_path=tmp_out,
        resolution=resolution,
        fps=fps,
        format_codec="h264",
        enable_ai_upscale=payload.enable_ai_upscale
    )
    if delete_working_after:
        _safe_unlink(working_clean_input)

    if not render_ok or not Path(tmp_out).exists():
        _safe_unlink(tmp_out)
        raise HTTPException(status_code=500, detail="Rendering updated clip failed.")

    try:
        os.replace(tmp_out, final_path)
    except Exception as replace_err:
        _safe_unlink(tmp_out)
        raise HTTPException(status_code=500, detail=f"Could not save rendered clip (file may be in use): {replace_err}")

    # Refresh middle thumbnail from newly rendered clip
    _report(92, "Updating preview thumbnail...")
    thumb_path = str(settings.CLIPS_DIR / f"{clip_id}_thumb.jpg")
    thumb_ts = max(2.5, min(duration * 0.45, duration - 1.0)) if duration > 3.0 else max(0.2, duration * 0.4)
    await asyncio.to_thread(generate_thumbnail, final_path, thumb_path, timestamp=thumb_ts)

    # Update database record
    updates: Dict[str, Any] = {
        "start_time": start_time,
        "end_time": end_time,
        "duration": duration,
        "resolution": resolution,
        "fps": fps,
        "crop_mode": final_crop_mode,
        "subtitles": subtitles,
    }
    if payload.hook_line:
        updates["hook_line"] = payload.hook_line
    if payload.caption:
        updates["caption"] = payload.caption
    if payload.hashtags:
        updates["hashtags"] = payload.hashtags

    update_clip_record(clip_id, updates)
    _report(100, "Re-render complete!")
    return get_clip_by_id(clip_id)


@app.post("/api/clips/{clip_id}/update")
async def update_clip(clip_id: str, payload: ClipUpdateRequest):
    """Adjust start/end time, subtitles, or formatting and re-render clip synchronously."""
    return await _execute_clip_rerender(clip_id, payload)


@app.post("/api/clips/{clip_id}/rerender")
async def start_clip_rerender(clip_id: str, payload: ClipUpdateRequest):
    """Start non-blocking subtitle/language/position re-render with live progress & cancel support."""
    clip = get_clip_by_id(clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found.")

    old_task = _RERENDER_ASYNCIO.get(clip_id)
    if old_task and not old_task.done():
        old_task.cancel()

    state: Dict[str, Any] = {
        "clip_id": clip_id,
        "status": "rendering",
        "progress": 5,
        "step": "Queued for re-render...",
        "error": None,
        "clip": None,
    }
    _RERENDER_TASKS[clip_id] = state

    def _on_progress(pct: int, step: str):
        if state.get("status") == "rendering":
            state["progress"] = pct
            state["step"] = step

    async def _worker():
        try:
            updated_clip = await _execute_clip_rerender(clip_id, payload, progress_cb=_on_progress)
            if state.get("status") != "cancelled":
                state["status"] = "completed"
                state["progress"] = 100
                state["step"] = "Completed"
                state["clip"] = updated_clip
        except asyncio.CancelledError:
            state["status"] = "cancelled"
            state["step"] = "Cancelled by user"
            _safe_unlink(str(settings.CLIPS_DIR / f"{clip_id}_recrop_raw.mp4"))
            _safe_unlink(f"{clip.get('video_path') or ''}.rerender.tmp.mp4")
        except HTTPException as he:
            state["status"] = "failed"
            state["error"] = str(he.detail)
            state["step"] = "Failed"
        except Exception as e:
            logger.exception(f"Async clip rerender failed for {clip_id}")
            state["status"] = "failed"
            state["error"] = str(e)
            state["step"] = "Failed"

    _RERENDER_ASYNCIO[clip_id] = asyncio.create_task(_worker())
    return state


@app.get("/api/clips/{clip_id}/rerender-status")
async def get_clip_rerender_status(clip_id: str):
    """Poll progress for an active or completed async clip re-render."""
    return _RERENDER_TASKS.get(clip_id, {
        "clip_id": clip_id,
        "status": "idle",
        "progress": 0,
        "step": "",
        "error": None,
        "clip": None,
    })


@app.post("/api/clips/{clip_id}/rerender-cancel")
async def cancel_clip_rerender(clip_id: str):
    """Cancel an in-progress async clip re-render cleanly."""
    state = _RERENDER_TASKS.get(clip_id)
    task = _RERENDER_ASYNCIO.get(clip_id)
    if state:
        state["status"] = "cancelled"
        state["step"] = "Cancelling..."
    if task and not task.done():
        task.cancel()
    return {"clip_id": clip_id, "status": "cancelled"}

@app.get("/api/clips/{clip_id}/stream")
async def stream_clip_video(clip_id: str):
    """Stream video file with standard byte range support."""
    clip = get_clip_by_id(clip_id)
    if not clip or not clip.get("video_path") or not Path(clip["video_path"]).exists():
        raise HTTPException(status_code=404, detail="Clip video file not found.")
    
    return FileResponse(clip["video_path"], media_type="video/mp4")

@app.get("/api/clips/{clip_id}/thumbnail")
async def stream_clip_thumbnail(clip_id: str):
    thumb_path = settings.CLIPS_DIR / f"{clip_id}_thumb.jpg"
    if not thumb_path.exists():
        raise HTTPException(status_code=404, detail="Thumbnail not found.")
    return FileResponse(str(thumb_path), media_type="image/jpeg")

@app.get("/api/clips/{clip_id}/download")
async def download_single_clip(clip_id: str):
    clip = get_clip_by_id(clip_id)
    if not clip or not clip.get("video_path") or not Path(clip["video_path"]).exists():
        raise HTTPException(status_code=404, detail="Clip file not found.")
    
    file_path = Path(clip["video_path"])
    if file_path.name.startswith("Part-"):
        clean_title = file_path.name
    else:
        clean_title = f"ViralReel_Short_{clip_id[:8]}.mp4"
    return FileResponse(str(file_path), media_type="video/mp4", filename=clean_title)

@app.get("/api/jobs/{job_id}/download-zip")
async def download_all_clips_zip(job_id: str):
    zip_path = settings.EXPORTS_DIR / f"{job_id}_all_shorts.zip"
    if not zip_path.exists():
        # Package on demand if missing
        clips = get_job_clips(job_id)
        paths = [c["video_path"] for c in clips if c.get("video_path") and Path(c["video_path"]).exists()]
        if not paths:
            raise HTTPException(status_code=404, detail="No rendered clips available for ZIP packaging.")
        package_clips_zip(job_id, paths, str(zip_path))

    return FileResponse(str(zip_path), media_type="application/zip", filename=f"ViralReel_{job_id}_Clips.zip")

# ==================== TRENDS ENDPOINTS ====================

@app.get("/api/trends", response_model=TrendResponse)
async def get_trends(
    country: str = Query("US"),
    category: str = Query("all"),
    platform: Optional[str] = Query(None),
    refresh: bool = Query(False)
):
    """Retrieve trending topics, hashtags and formats with growth indicators."""
    return await trend_engine.get_all_trends(
        country=country,
        category=category,
        platform=platform,
        force_refresh=refresh
    )

@app.post("/api/trends/refresh")
async def force_refresh_trends(country: str = Query("US")):
    await trend_engine.refresh_trends(country=country)
    return {"success": True, "message": f"Trend intelligence successfully updated for {country}."}

# ==================== SETTINGS & UTILS ====================

@app.get("/api/settings", response_model=SettingsResponse)
async def get_app_settings():
    gemini_key = get_setting("gemini_api_key", settings.GEMINI_API_KEY)
    claude_key = get_setting("claude_api_key", settings.ANTHROPIC_API_KEY)
    yt_key = get_setting("youtube_api_key", settings.YOUTUBE_API_KEY)
    
    return SettingsResponse(
        gemini_configured=bool(gemini_key),
        claude_configured=bool(claude_key),
        youtube_configured=bool(yt_key),
        gemini_masked_key=mask_secret(gemini_key),
        claude_masked_key=mask_secret(claude_key),
        youtube_masked_key=mask_secret(yt_key),
        default_language=get_setting("default_language", settings.DEFAULT_LANGUAGE),
        default_resolution=get_setting("default_resolution", settings.DEFAULT_RESOLUTION),
        default_niche=get_setting("default_niche", settings.DEFAULT_NICHE),
        default_country=get_setting("default_country", settings.DEFAULT_COUNTRY),
        app_version=settings.APP_VERSION
    )

@app.post("/api/settings")
async def save_app_settings(payload: SettingsPayload):
    """Encrypt and store API keys and defaults."""
    if payload.gemini_api_key is not None:
        save_setting("gemini_api_key", payload.gemini_api_key.strip())
    if payload.claude_api_key is not None:
        save_setting("claude_api_key", payload.claude_api_key.strip())
    if payload.youtube_api_key is not None:
        save_setting("youtube_api_key", payload.youtube_api_key.strip())
    if payload.default_language:
        save_setting("default_language", payload.default_language.strip())
    if payload.default_resolution:
        save_setting("default_resolution", payload.default_resolution.strip())
    if payload.default_niche:
        save_setting("default_niche", payload.default_niche.strip())
    if payload.default_country:
        save_setting("default_country", payload.default_country.strip())
        
    return {"success": True, "message": "Settings saved securely."}

@app.get("/api/languages")
async def get_supported_languages():
    return [{"code": k, "name": v} for k, v in SUPPORTED_LANGUAGES.items()]

from pydantic import BaseModel

class InspectRequest(BaseModel):
    url: str
    cookies_browser: Optional[str] = None

class ProcessEditRequest(BaseModel):
    url: str
    format_id: str = "best"
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    aspect_ratio: str = "original"
    mute_audio: bool = False
    cookies_browser: Optional[str] = None

# ==================== UNIVERSAL VIDEO DOWNLOADER & EDITOR ====================

@app.post("/api/downloader/inspect")
async def inspect_url(req: InspectRequest):
    """Inspect any web video link without downloading to list available resolutions and audio."""
    is_safe, msg = validate_url_safe(req.url)
    if not is_safe:
        return JSONResponse(
            status_code=400,
            content={
                "detail": msg,
                "technical_details": msg,
                "category": "restricted"
            }
        )
    try:
        data = await asyncio.to_thread(inspect_video_formats, req.url, req.cookies_browser)
        return data
    except InspectError as ie:
        return JSONResponse(
            status_code=400,
            content={
                "detail": ie.message,
                "technical_details": ie.technical_details,
                "category": ie.category
            }
        )
    except DownloadError as de:
        return JSONResponse(
            status_code=400,
            content={
                "detail": str(de),
                "technical_details": str(de),
                "category": "general"
            }
        )
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={
                "detail": f"Failed to inspect link: {str(e)}",
                "technical_details": str(e),
                "category": "general"
            }
        )

@app.post("/api/downloader/update-engine")
async def update_engine_endpoint():
    """Manually triggers yt-dlp downloader engine update check."""
    res = await asyncio.to_thread(update_downloader_engine)
    return res

@app.get("/api/downloader/engine-status")
async def engine_status_endpoint():
    """Returns status of yt-dlp and binary runtime tools."""
    res = await asyncio.to_thread(get_downloader_engine_status)
    return res

@app.post("/api/downloader/process-edit")
async def process_and_download_edit(req: ProcessEditRequest):
    """Download video, apply precision trim, aspect ratio format (9:16, 1:1, original), and export."""
    is_safe, msg = validate_url_safe(req.url)
    if not is_safe:
        raise HTTPException(status_code=400, detail=msg)
    try:
        out_file = await asyncio.to_thread(
            download_and_edit_video,
            url=req.url,
            format_id=req.format_id,
            start_time=req.start_time,
            end_time=req.end_time,
            aspect_ratio=req.aspect_ratio,
            mute_audio=req.mute_audio,
            cookies_browser=req.cookies_browser
        )
        filename = Path(out_file).name
        file_id = Path(out_file).stem
        return {
            "success": True,
            "download_url": f"/api/downloader/download/{file_id}",
            "filename": filename
        }
    except DownloadError as de:
        clean_de = re.sub(r'\x1b\[[0-9;]*m', '', str(de))
        clean_de = re.sub(r'\[0;[0-9;]*m', '', clean_de).strip()
        while clean_de.upper().startswith("ERROR:"):
            clean_de = clean_de[6:].strip()
        raise HTTPException(status_code=400, detail=clean_de)
    except Exception as e:
        logger.exception("Downloader process error")
        clean_e = re.sub(r'\x1b\[[0-9;]*m', '', str(e))
        clean_e = re.sub(r'\[0;[0-9;]*m', '', clean_e).strip()
        while clean_e.upper().startswith("ERROR:"):
            clean_e = clean_e[6:].strip()
        if "could not copy chrome cookie" in clean_e.lower() or "sharing violation" in clean_e.lower():
            clean_e = "Your browser has locked its cookie database while running. Please close the browser temporarily, or select 'None (Standard)' in the cookies dropdown."
        raise HTTPException(status_code=400, detail=clean_e)

@app.get("/api/downloader/download/{file_id}")
async def download_file_endpoint(file_id: str):
    """Serve processed video or audio file for direct browser download."""
    candidates = list(settings.EXPORTS_DIR.glob(f"{file_id}.*"))
    if not candidates:
        raise HTTPException(status_code=404, detail="Requested file was not found or has expired.")
    target_file = candidates[0]
    filename = target_file.name
    media_type = "audio/mpeg" if target_file.suffix.lower() == ".mp3" else "video/mp4"
    return FileResponse(
        str(target_file),
        media_type=media_type,
        filename=filename
    )

@app.get("/api/history")
async def get_history():
    return list_all_jobs(limit=30)
