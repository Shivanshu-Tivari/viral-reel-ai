import asyncio
import gc
import json
import logging
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Dict, Any, List, Optional
from app.config import settings
from app.services.db import update_job_progress, insert_clip_record, get_job_record, get_job_clips
from app.services.downloader import (
    inspect_video_streams,
    extract_audio_sample_ffmpeg,
    download_audio_section_ytdlp,
    download_video_section,
    DownloadError
)
from app.services.transcriber import transcribe_video
from app.services.moment_detector import detect_viral_moments
from app.services.video_processor import process_vertical_clip
from app.services.subtitles import generate_tiktok_style_ass, translate_subtitles_ai, cleanup_part_subtitle_files
from app.services.exporter import burn_subtitles_and_export, generate_thumbnail, package_clips_zip

logger = logging.getLogger(__name__)


def _safe_unlink(path: Optional[str]):
    """Safely unlink temp files on Windows, tolerating transient WinError 32 file locks."""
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

async def render_single_moment(
    job_id: str,
    idx: int,
    moment: Dict[str, Any],
    url: Optional[str],
    source_file: Optional[str],
    stream_urls: Optional[Dict[str, Any]],
    crop_mode: str,
    fps: int,
    resolution: str,
    target_language: str,
    custom_subtitle_style: Any,
    enable_ai_upscale: bool = False,
    output_sub_dir: Optional[Path] = None,
    output_filename: Optional[str] = None,
    part_label: Optional[str] = None,
    enable_subtitles: bool = True,
    subtitle_position: str = "bottom",
) -> Optional[str]:
    """
    Renders a single vertical clip from source slice to styled subtitles and thumbnail.
    Inserts the clip into DB and returns the final clip path.
    """
    clip_id = f"{job_id}_c{idx}_{uuid.uuid4().hex[:6]}"
    m_start = float(moment["start_time"])
    m_end = float(moment["end_time"])
    m_dur = float(moment["duration"])

    # 1. Obtain ONLY the targeted video slice
    raw_slice_path = str(settings.CLIPS_DIR / f"{clip_id}_slice.mp4")
    if url:
        downloaded_slice = await asyncio.to_thread(
            download_video_section, url, m_start, m_dur, raw_slice_path, stream_urls
        )
        if not downloaded_slice or not Path(raw_slice_path).exists():
            logger.error(f"Could not download targeted slice for moment #{idx}")
            return None
        source_input = raw_slice_path
        slice_start = 0.0
    else:
        if not source_file or not Path(source_file).exists():
            logger.error(f"Source file missing for moment #{idx}")
            return None
        source_input = source_file
        slice_start = m_start

    # 2. 9:16 Vertical Crop with Face Tracking / Split / Blur
    raw_crop_path = str(settings.CLIPS_DIR / f"{clip_id}_raw.mp4")
    ok, final_crop_mode = await asyncio.to_thread(
        process_vertical_clip,
        source_path=source_input,
        start_time=slice_start,
        duration=m_dur,
        output_path=raw_crop_path,
        crop_mode=crop_mode,
        fps=fps
    )
    _safe_unlink(raw_slice_path)
    if not ok or not Path(raw_crop_path).exists():
        logger.error(f"Failed to create raw vertical crop for moment #{idx}")
        return None

    # 3. Subtitles translation & styling (optional when enable_subtitles=False)
    sub_segments = moment.get("subtitles", []) if enable_subtitles else []
    if enable_subtitles and sub_segments and target_language and target_language != "original":
        sub_segments = await translate_subtitles_ai(sub_segments, target_language)

    ass_path: Optional[str] = None
    cleanup_part_subtitle_files(clip_id)
    if sub_segments or part_label:
        ass_path = str(settings.SUBTITLES_DIR / f"{clip_id}.ass")
        generate_tiktok_style_ass(
            segments=sub_segments,
            output_ass_path=ass_path,
            custom_style=custom_subtitle_style,
            part_label=part_label,
            clip_duration=m_dur,
            subtitle_position=subtitle_position,
        )

    # 4. Final Export & Subtitle Burning
    if output_sub_dir and output_filename:
        output_sub_dir.mkdir(parents=True, exist_ok=True)
        final_clip_path = str(output_sub_dir / output_filename)
    else:
        final_clip_path = str(settings.CLIPS_DIR / f"{clip_id}.mp4")

    render_ok = await asyncio.to_thread(
        burn_subtitles_and_export,
        input_clip_path=raw_crop_path,
        ass_subtitle_path=ass_path,
        output_path=final_clip_path,
        resolution=resolution,
        fps=fps,
        format_codec="h264",
        enable_ai_upscale=enable_ai_upscale
    )
    # Cache clean un-subtitled cut for instant non-stacked subtitle/script/position re-renders
    clean_cache_dir = settings.STORAGE_DIR / "cache" / "clean_cuts"
    clean_cache_dir.mkdir(parents=True, exist_ok=True)
    clean_cut_dest = clean_cache_dir / f"{clip_id}_raw.mp4"
    try:
        shutil.move(raw_crop_path, str(clean_cut_dest))
    except Exception:
        _safe_unlink(raw_crop_path)

    if not render_ok or not Path(final_clip_path).exists():
        logger.error(f"Subtitle burn failed for moment #{idx}")
        return None

    # 5. Generate preview thumbnail (sampled ~45% into the clip or >=2.5s, avoiding dark opening frames)
    thumb_path = str(settings.CLIPS_DIR / f"{clip_id}_thumb.jpg")
    thumb_ts = max(2.5, min(m_dur * 0.45, m_dur - 1.0)) if m_dur > 3.0 else max(0.2, m_dur * 0.4)
    await asyncio.to_thread(generate_thumbnail, final_clip_path, thumb_path, timestamp=thumb_ts)

    video_url = f"/api/clips/{clip_id}/stream"
    thumb_url = f"/api/clips/{clip_id}/thumbnail" if Path(thumb_path).exists() else None

    # 6. Persist clip record to database
    clip_record = {
        "id": clip_id,
        "job_id": job_id,
        "index": idx,
        "start_time": m_start,
        "end_time": m_end,
        "duration": m_dur,
        "virality_score": moment.get("virality_score", 0),
        "trend_score": moment.get("trend_score", 0),
        "is_trending": moment.get("is_trending", False),
        "hook_line": moment.get("hook_line", ""),
        "title_variations": moment.get("title_variations", {}),
        "caption": moment.get("caption", ""),
        "hashtags": moment.get("hashtags", []),
        "subtitles": sub_segments,
        "video_path": final_clip_path,
        "video_url": video_url,
        "thumbnail_url": thumb_url,
        "resolution": resolution,
        "fps": fps,
        "format": "mp4",
        "crop_mode": final_crop_mode,
        "auto_adjusted": moment.get("auto_adjusted", False),
        "adjustment_note": moment.get("adjustment_note"),
        "is_lower_potential": moment.get("is_lower_potential", False),
        "status": "ready"
    }
    insert_clip_record(clip_record)
    return final_clip_path


def _shift_transcript_timestamps(transcript_data: Dict[str, Any], offset: float) -> Dict[str, Any]:
    """Shifts all segment and word timestamps forward by `offset` seconds."""
    if not offset or abs(offset) < 0.01:
        return transcript_data
    for seg in transcript_data.get("segments", []):
        seg["start"] = round(float(seg.get("start", 0.0)) + offset, 2)
        seg["end"] = round(float(seg.get("end", 0.0)) + offset, 2)
        for w in seg.get("words", []):
            w["start"] = round(float(w.get("start", 0.0)) + offset, 2)
            w["end"] = round(float(w.get("end", 0.0)) + offset, 2)
    return transcript_data


async def _run_split_parts_pipeline(job_id: str, job_rec: Dict[str, Any], payload: Dict[str, Any]):
    """
    Executes the fast deterministic 'Split whole video into parts' pipeline:
    1. Inspect duration & captions (or extract only the selected range audio if subtitles enabled)
    2. Split consecutively with +/- 5s alignment to sentence/pause/silence/scene cuts
    3. Generate cheap optional per-part titles/captions (never fails on missing AI key)
    4. Render parts in parallel (up to 3 at a time) named Part-01.mp4, Part-02.mp4, ...
    """
    from app.services.downloader import extract_captions_transcript, download_audio_only
    from app.services.video_splitter import (
        split_video_into_parts,
        detect_silence_and_scene_cuts,
        slice_transcript_for_part,
        generate_part_text_metadata,
    )
    from app.services.subtitle_script import (
        apply_subtitle_script_rules,
        format_part_metadata_for_script,
        normalize_language_code,
    )
    from app.services.subtitle_detector import (
        detect_source_burned_text,
        detect_music_lyric_video,
        SOURCE_HAS_TEXT_NOTICE,
        MUSIC_LYRIC_NOTICE,
    )
    from app.utils.ffmpeg_utils import find_ffmpeg, get_video_metadata

    url = payload.get("url")
    source_file = job_rec.get("source_file")
    target_language = payload.get("subtitle_language") or payload.get("target_language", "original")
    subtitle_script = payload.get("subtitle_script", "auto")
    subtitle_position = payload.get("subtitle_position", "bottom")
    spoken_language = payload.get("spoken_language")
    enable_subtitles = bool(payload.get("enable_subtitles", True))
    if subtitle_script == "off":
        enable_subtitles = False
    show_part_label = bool(payload.get("show_part_label", True))
    resolution = payload.get("resolution", "1080x1920")
    fps = int(payload.get("fps", 30))
    min_dur = int(payload.get("min_clip_duration", 30))
    max_dur = int(payload.get("max_clip_duration", 50))
    max_parts = int(payload.get("max_parts", 30))
    range_start = payload.get("range_start")
    range_end = payload.get("range_end")
    crop_mode = payload.get("crop_mode", "auto_face")
    enable_ai_upscale = bool(payload.get("enable_ai_upscale", False))
    custom_subtitle_style = payload.get("subtitle_style")

    update_job_progress(
        job_id, stage="downloading", progress=10,
        current_step="Inspecting video metadata and chosen range...",
        status="processing"
    )

    source_title = "Video Upload"
    source_duration = 0.0
    stream_urls = None
    transcript_data = None
    fallback_cuts: List[float] = []
    audio_file = None

    if url:
        inspect_info = await asyncio.to_thread(inspect_video_streams, url)
        source_title = inspect_info.get("title", "Online Video")
        source_duration = float(inspect_info.get("duration") or 0.0)
        stream_urls = {
            "v_url": inspect_info.get("v_url"),
            "a_url": inspect_info.get("a_url")
        }
    elif source_file and Path(source_file).exists():
        meta = get_video_metadata(source_file)
        source_title = Path(source_file).stem.replace("_", " ")
        source_duration = float(meta.get("duration") or 0.0)
    else:
        raise DownloadError("No valid video source or uploaded file was found.")

    eff_start = max(0.0, float(range_start or 0.0))
    eff_end = min(source_duration, float(range_end)) if range_end and float(range_end) > 0 else source_duration
    if eff_end <= eff_start:
        eff_start = 0.0
        eff_end = source_duration
    span = eff_end - eff_start

    update_job_progress(
        job_id, stage="downloading", progress=20,
        current_step=f"Preparing range {eff_start:.0f}s - {eff_end:.0f}s ({span:.0f}s)...",
        title=source_title, duration=source_duration
    )

    # Check direct stream captions if URL (zero audio download needed for cut alignment & subtitles!)
    if url:
        captions_data = await asyncio.to_thread(extract_captions_transcript, url)
        if captions_data and len(captions_data.get("segments", [])) > 0:
            transcript_data = captions_data
            logger.info(f"Using direct captions ({len(transcript_data['segments'])} segments) for range/subtitles.")

    # Only transcribe if subtitles are enabled AND we don't already have captions
    if enable_subtitles and not transcript_data:
        update_job_progress(
            job_id, stage="transcribing", progress=30,
            current_step=f"Extracting audio for selected range ({span:.0f}s) to generate subtitles..."
        )
        range_audio_dest = str(settings.DOWNLOADS_DIR / f"{job_id}_range_audio.mp3")
        extracted_range = False
        if url:
            if stream_urls and stream_urls.get("a_url"):
                extracted_range = await asyncio.to_thread(
                    extract_audio_sample_ffmpeg, stream_urls["a_url"], range_audio_dest, span, eff_start
                )
            if not extracted_range:
                extracted_range = await asyncio.to_thread(
                    download_audio_section_ytdlp, url, range_audio_dest, span, eff_start
                )
            if not extracted_range and source_duration <= 7200 and eff_start == 0.0 and eff_end >= source_duration - 1.0:
                a_res = await asyncio.to_thread(download_audio_only, url)
                if a_res and os.path.exists(a_res["file_path"]):
                    range_audio_dest = a_res["file_path"]
                    extracted_range = True
        elif source_file:
            ffmpeg_exe = find_ffmpeg()
            cmd = [
                ffmpeg_exe, "-y", "-ss", str(eff_start), "-t", str(span),
                "-i", source_file, "-vn", "-c:a", "libmp3lame", "-b:a", "128k", range_audio_dest
            ]
            res = await asyncio.to_thread(subprocess.run, cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
            extracted_range = (res.returncode == 0 and os.path.exists(range_audio_dest))

        if extracted_range and os.path.exists(range_audio_dest):
            audio_file = range_audio_dest
            update_job_progress(
                job_id, stage="transcribing", progress=38,
                current_step="Transcribing selected parts with faster-whisper..."
            )
            raw_trans = await asyncio.to_thread(transcribe_video, audio_file, "base", spoken_language)
            if raw_trans and raw_trans.get("segments"):
                shift = eff_start if (url and "_range_audio.mp3" in audio_file) or source_file else 0.0
                transcript_data = _shift_transcript_timestamps(raw_trans, shift)
                fallback_cuts = await asyncio.to_thread(
                    detect_silence_and_scene_cuts, audio_file, 0.0, span
                )
                fallback_cuts = [round(c + shift, 2) for c in fallback_cuts]

    # If subtitles are OFF and no captions exist, detect silence/scene boundaries on local file or lightweight audio stream
    if not transcript_data and not fallback_cuts:
        if source_file and Path(source_file).exists():
            fallback_cuts = await asyncio.to_thread(
                detect_silence_and_scene_cuts, source_file, eff_start, eff_end
            )
        elif url and stream_urls and stream_urls.get("a_url") and span <= 1800:
            sil_audio = str(settings.DOWNLOADS_DIR / f"{job_id}_sil_audio.mp3")
            ok_sil = await asyncio.to_thread(
                extract_audio_sample_ffmpeg, stream_urls["a_url"], sil_audio, span, eff_start
            )
            if ok_sil and os.path.exists(sil_audio):
                raw_cuts = await asyncio.to_thread(detect_silence_and_scene_cuts, sil_audio, 0.0, span)
                fallback_cuts = [round(c + eff_start, 2) for c in raw_cuts]
                Path(sil_audio).unlink(missing_ok=True)

    if transcript_data:
        update_job_progress(
            job_id, stage="finding_moments", progress=45,
            current_step="Transcript ready. Calculating sequential part boundaries...",
            transcript_json=json.dumps(transcript_data)
        )
    else:
        update_job_progress(
            job_id, stage="finding_moments", progress=45,
            current_step="Calculating sequential part boundaries..."
        )

    parts, split_notice = split_video_into_parts(
        total_duration=source_duration,
        min_duration=min_dur,
        max_duration=max_dur,
        range_start=range_start,
        range_end=range_end,
        transcript_data=transcript_data,
        fallback_cuts=fallback_cuts,
        max_parts=max_parts,
    )

    total_parts = len(parts)
    update_job_progress(
        job_id, stage="cropping", progress=50,
        current_step=f"Prepared {total_parts} sequential parts. Rendering up to 3 parts in parallel...",
        target_clip_count=total_parts,
        actual_clip_count=0,
        notice_message=split_notice
    )

    raw_lang = (spoken_language if (spoken_language and spoken_language not in ("auto", "original", "")) else None) or (
        transcript_data.get("language", "en") if transcript_data else "en"
    )
    detected_lang = normalize_language_code(raw_lang)

    # Step 2: Detect burned-in text on source frames & mostly-music / lyric audio before rendering
    source_text_info = await asyncio.to_thread(
        detect_source_burned_text,
        source_path=source_file,
        stream_video_url=(stream_urls or {}).get("v_url"),
        start_time=eff_start,
        duration=span,
        num_samples=6,
    )
    music_info = await asyncio.to_thread(
        detect_music_lyric_video,
        audio_path=audio_file,
        stream_audio_url=(stream_urls or {}).get("a_url"),
        source_title=source_title,
        start_time=eff_start,
        duration=span,
    )
    source_has_text = bool(source_text_info.get("source_has_text"))
    is_music_video = bool(music_info.get("is_music_video"))

    detector_notices: List[str] = []
    if source_has_text:
        detector_notices.append(SOURCE_HAS_TEXT_NOTICE)
    if is_music_video:
        detector_notices.append(MUSIC_LYRIC_NOTICE)

    # Default subtitles Off in 'auto' mode if source has burned-in text or is a music/lyric video
    resolved_script_used = subtitle_script
    if (source_has_text or is_music_video) and (subtitle_script or "auto").strip().lower() == "auto":
        enable_subtitles = False
        resolved_script_used = "off"

    effective_sub_pos = subtitle_position
    if source_has_text and enable_subtitles and (subtitle_position in ("bottom", "", None)):
        effective_sub_pos = "below_video"

    # Enrich each part with its real subtitles slice + subtitle script rules + script-matched metadata
    enriched_parts: List[Dict[str, Any]] = []
    script_fallback_notice: Optional[str] = None

    for p in parts:
        p_idx = p["index"]
        p_subs, p_text = slice_transcript_for_part(transcript_data, p["start_time"], p["end_time"])

        converted_subs = p_subs if enable_subtitles else []
        if enable_subtitles and p_subs:
            try:
                converted_subs, resolved_script_used, part_notice = await apply_subtitle_script_rules(
                    segments=p_subs,
                    subtitle_script=subtitle_script,
                    detected_language=detected_lang,
                    target_language=target_language,
                )
                if part_notice and not script_fallback_notice:
                    script_fallback_notice = part_notice
            except Exception as sub_err:
                logger.warning(f"Subtitle script conversion failed for Part {p_idx}, falling back to plain original text: {sub_err}")
                converted_subs = p_subs

        try:
            meta_script = resolved_script_used if resolved_script_used != "off" else ("hinglish" if detected_lang.startswith("hi") else "english")
            text_meta = await generate_part_text_metadata(
                source_title=source_title,
                part_idx=p_idx,
                total_parts=total_parts,
                part_text=p_text,
            )
            text_meta = await format_part_metadata_for_script(
                base_meta=text_meta,
                source_title=source_title,
                part_idx=p_idx,
                total_parts=total_parts,
                part_text=p_text,
                resolved_script=meta_script,
            )
        except Exception as meta_err:
            logger.warning(f"Metadata formatting fallback for Part {p_idx}: {meta_err}")
            text_meta = {
                "hook_line": f"{source_title} — Part {p_idx}/{total_parts}",
                "title_variations": {},
                "caption": f"{source_title} (Part {p_idx}/{total_parts}). " + (f"Watch Part {p_idx + 1} next" if p_idx < total_parts else ""),
                "hashtags": ["#Shorts", "#Reels"],
            }

        enriched_parts.append({
            **p,
            "subtitles": converted_subs,
            "virality_score": 0,
            "trend_score": 0,
            "is_trending": False,
            **text_meta,
        })

    if script_fallback_notice:
        detector_notices.append(script_fallback_notice)
    if detector_notices:
        combined_extra = " ".join(detector_notices)
        split_notice = f"{split_notice} | {combined_extra}" if split_notice else combined_extra

    # Render in parallel (up to 3 parts concurrently) & publish each part as soon as it finishes
    sem = asyncio.Semaphore(3)
    job_clips_dir = settings.CLIPS_DIR / job_id
    job_clips_dir.mkdir(parents=True, exist_ok=True)

    rendered_map: Dict[int, str] = {}
    completed_counter = 0

    async def _render_worker(part_obj: Dict[str, Any]):
        async with sem:
            p_idx = part_obj["index"]
            filename = f"Part-{p_idx:02d}.mp4"
            badge = f"Part {p_idx}/{total_parts}" if show_part_label else None
            path = await render_single_moment(
                job_id=job_id,
                idx=p_idx,
                moment=part_obj,
                url=url,
                source_file=source_file,
                stream_urls=stream_urls,
                crop_mode=crop_mode,
                fps=fps,
                resolution=resolution,
                target_language="original",
                custom_subtitle_style=custom_subtitle_style,
                enable_ai_upscale=enable_ai_upscale,
                output_sub_dir=job_clips_dir,
                output_filename=filename,
                part_label=badge,
                enable_subtitles=enable_subtitles,
                subtitle_position=effective_sub_pos,
            )
            return p_idx, path

    tasks = [asyncio.create_task(_render_worker(p)) for p in enriched_parts]
    for fut in asyncio.as_completed(tasks):
        p_idx, c_path = await fut
        if c_path:
            rendered_map[p_idx] = c_path
        completed_counter += 1
        pct = 50 + int((completed_counter / max(1, total_parts)) * 42)
        update_job_progress(
            job_id, stage="cropping", progress=pct,
            current_step=f"Finished Part {p_idx}/{total_parts} ({len(rendered_map)}/{total_parts} ready)",
            actual_clip_count=len(rendered_map)
        )

    ordered_paths = [rendered_map[k] for k in sorted(rendered_map.keys())]
    if not ordered_paths:
        raise RuntimeError("Failed to render any video parts.")

    # ZIP archive
    update_job_progress(job_id, stage="rendering", progress=95, current_step="Packaging Part-01..N ZIP archive...")
    zip_dest = str(settings.EXPORTS_DIR / f"{job_id}_all_shorts.zip")
    await asyncio.to_thread(package_clips_zip, job_id, ordered_paths, zip_dest)

    # Debug report
    rendered_clips_debug = []
    for c_path in ordered_paths:
        if Path(c_path).exists():
            meta = get_video_metadata(c_path)
            rendered_clips_debug.append({
                "path": c_path,
                "filename": Path(c_path).name,
                "width": meta.get("width", 1080),
                "height": meta.get("height", 1920),
                "duration": meta.get("duration", 0.0),
                "fps": meta.get("fps", fps),
                "file_size_bytes": os.path.getsize(c_path),
                "aspect_ratio": "9:16",
                "sar": "1:1",
                "dar": "9:16"
            })

    debug_report = {
        "settings_received": {
            "creation_mode": "split_parts",
            "min_duration": min_dur,
            "max_duration": max_dur,
            "range_start": eff_start,
            "range_end": eff_end,
            "enable_subtitles": enable_subtitles,
            "show_part_label": show_part_label,
            "max_parts": max_parts,
            "resolution": resolution,
            "crop_mode": crop_mode,
        },
        "video_metadata": {
            "title": source_title,
            "real_duration": source_duration,
            "detected_language": detected_lang,
            "subtitle_script": resolved_script_used,
            "subtitle_position": effective_sub_pos,
            "source_has_text": source_has_text,
            "is_music_video": is_music_video,
            "source_text_info": source_text_info,
            "music_info": music_info,
            "captions_found": bool(transcript_data and len(transcript_data.get("segments", [])) > 0),
        },
        "split_parts": [
            {
                "part": p["index"],
                "start": p["start_time"],
                "end": p["end_time"],
                "duration": p["duration"],
                "cut_reason": p.get("cut_reason"),
            }
            for p in parts
        ],
        "render": rendered_clips_debug,
    }
    from app.services.db import save_job_debug_report
    save_job_debug_report(job_id, debug_report)

    update_job_progress(
        job_id, stage="completed", progress=100,
        current_step=f"All {len(ordered_paths)} sequential parts generated!",
        status="completed",
        actual_clip_count=len(ordered_paths),
        notice_message=split_notice,
        debug_report_json=json.dumps(debug_report)
    )
    logger.info(f"Split job {job_id} completed with {len(ordered_paths)} sequential parts.")


async def run_pipeline_job(job_id: str):
    """
    Executes either:
    - 'split_parts' (default): deterministic consecutive parts across whole video/range
    - 'ai_moments': legacy AI viral moments extraction
    """
    logger.info(f"Starting job pipeline for job: {job_id}")
    job_rec = get_job_record(job_id)
    if not job_rec:
        logger.error(f"Job {job_id} not found in database.")
        return

    payload = job_rec.get("payload", {})
    creation_mode = payload.get("creation_mode", "split_parts")
    if creation_mode == "split_parts":
        try:
            await _run_split_parts_pipeline(job_id, job_rec, payload)
        except Exception as e:
            logger.exception(f"Split job {job_id} encountered fatal error")
            update_job_progress(
                job_id, stage="failed", progress=0,
                current_step="Processing stopped due to error.",
                status="failed",
                error=str(e)
            )
        return

    url = payload.get("url")
    target_language = payload.get("subtitle_language") or payload.get("target_language", "original")
    subtitle_script = payload.get("subtitle_script", "auto")
    spoken_language = payload.get("spoken_language")
    resolution = payload.get("resolution", "1080x1920")
    fps = payload.get("fps", 30)
    min_dur = int(payload.get("min_clip_duration", 30))
    max_dur = int(payload.get("max_clip_duration", 60))
    clip_count_mode = payload.get("clip_count_mode", "auto")
    raw_num = payload.get("num_clips")
    num_clips = None if (clip_count_mode == "auto" or raw_num in (None, 0, "", "auto")) else int(raw_num)
    crop_mode = payload.get("crop_mode", "auto_face")
    enable_ai_upscale = payload.get("enable_ai_upscale", False)
    target_trend_id = payload.get("target_trend_id")
    custom_subtitle_style = payload.get("subtitle_style")

    try:
        # ================= STAGE 1: INGESTION (STREAM-FIRST ZERO-FULL-DOWNLOAD) =================
        update_job_progress(job_id, stage="downloading", progress=10, current_step="Inspecting video stream (avoiding full video download)...", status="processing")
        
        source_file = job_rec.get("source_file")
        audio_file = None
        source_title = "Video Upload"
        source_duration = 0.0
        stream_urls = None
        transcript_data = None
        if job_rec.get("transcript_json"):
            try:
                transcript_data = json.loads(job_rec["transcript_json"])
                logger.info(f"Using pre-existing transcript ({len(transcript_data.get('segments', []))} segments).")
            except Exception:
                transcript_data = None

        if url:
            # 1. Fast stream inspection without downloading the video
            update_job_progress(job_id, stage="downloading", progress=15, current_step="Inspecting stream formats and duration...")
            inspect_info = await asyncio.to_thread(inspect_video_streams, url)
            source_title = inspect_info.get("title", "Online Video")
            source_duration = inspect_info.get("duration", 0.0)
            stream_urls = {
                "v_url": inspect_info.get("v_url"),
                "a_url": inspect_info.get("a_url")
            }

            # 2. Check for instant timed subtitles/captions via yt-dlp across the full video duration
            update_job_progress(job_id, stage="downloading", progress=18, current_step="Checking for timed dialogue captions...")
            from app.services.downloader import extract_captions_transcript
            captions_data = await asyncio.to_thread(extract_captions_transcript, url)
            if captions_data and len(captions_data.get("segments", [])) > 0:
                transcript_data = captions_data
                logger.info(f"Direct stream captions acquired: {len(transcript_data['segments'])} segments across full duration ({source_duration:.1f}s).")

            # 3. If captions not available, extract audio across the video
            if not transcript_data:
                audio_file = None
                # If video <= 2 hours (7200s), download lightweight audio track for full accuracy
                if source_duration <= 7200:
                    update_job_progress(
                        job_id, stage="downloading", progress=20,
                        current_step="Downloading lightweight audio track for speech transcription...",
                        title=source_title, duration=source_duration
                    )
                    try:
                        from app.services.downloader import download_audio_only
                        audio_res = await asyncio.to_thread(download_audio_only, url)
                        if audio_res and os.path.exists(audio_res["file_path"]):
                            audio_file = audio_res["file_path"]
                    except Exception as a_err:
                        logger.warning(f"Full audio download fallback failed: {a_err}")

                # If long video (> 2 hours) or if full audio failed, extract targeted sample
                if not audio_file:
                    sample_dur = min(source_duration, 120.0) if source_duration > 0 else 90.0
                    audio_dest = str(settings.DOWNLOADS_DIR / f"{job_id}_sample_audio.mp3")

                    update_job_progress(
                        job_id, stage="downloading", progress=20,
                        current_step=f"Extracting lightweight {int(sample_dur)}s audio stream for moment detection...",
                        title=source_title, duration=source_duration
                    )

                    # Strategy 1: FFmpeg direct audio stream seeking
                    extracted = False
                    if stream_urls.get("a_url"):
                        extracted = await asyncio.to_thread(
                            extract_audio_sample_ffmpeg,
                            stream_urls["a_url"],
                            audio_dest,
                            sample_dur,
                            10.0
                        )

                    # Strategy 2: FFmpeg direct video stream audio extracting
                    if not extracted and stream_urls.get("v_url"):
                        extracted = await asyncio.to_thread(
                            extract_audio_sample_ffmpeg,
                            stream_urls["v_url"],
                            audio_dest,
                            sample_dur,
                            10.0
                        )

                    # Strategy 3: yt-dlp targeted range extraction
                    if not extracted:
                        extracted = await asyncio.to_thread(
                            download_audio_section_ytdlp,
                            url,
                            audio_dest,
                            sample_dur,
                            10.0
                        )

                    if extracted and os.path.exists(audio_dest):
                        audio_file = audio_dest
                    else:
                        logger.warning("Could not extract live audio stream from remote URL.")
                        audio_file = None
        elif source_file and Path(source_file).exists():
            from app.utils.ffmpeg_utils import get_video_metadata
            meta = get_video_metadata(source_file)
            source_title = Path(source_file).stem.replace("_", " ")
            source_duration = meta.get("duration", 0.0)
            audio_file = source_file
        else:
            raise DownloadError("No valid video source or uploaded file was found.")

        update_job_progress(
            job_id, stage="downloading", progress=25,
            current_step="Stream ready. Full video download completely bypassed.",
            title=source_title, duration=source_duration
        )

        # ================= STAGE 2: TRANSCRIBING =================
        if not transcript_data:
            update_job_progress(job_id, stage="transcribing", progress=35, current_step="Transcribing audio word-by-word with faster-whisper...")
            if audio_file and Path(audio_file).exists():
                transcript_data = await asyncio.to_thread(transcribe_video, audio_file, "base", spoken_language)
            else:
                raise RuntimeError(
                    "Audio stream extraction failed and no captions were found. "
                    "Please verify the URL is accessible and contains spoken audio."
                )

        if not transcript_data or not transcript_data.get("segments"):
            raise RuntimeError("No spoken dialogue or speech segments could be extracted from this video.")

        # Ensure duration reflects full video duration if known
        if source_duration > transcript_data.get("duration", 0.0):
            transcript_data["duration"] = source_duration

        detected_lang = transcript_data.get("language", "en")
        logger.info(f"Transcription ready. Language: {detected_lang}, Segments: {len(transcript_data.get('segments', []))}")

        # Save transcript to job record
        update_job_progress(
            job_id, stage="transcribing", progress=45,
            current_step="Transcription completed. Preparing moment detection...",
            transcript_json=json.dumps(transcript_data)
        )

        # ================= STAGE 3: FINDING MOMENTS =================
        update_job_progress(job_id, stage="finding_moments", progress=50, current_step="Analyzing viral hooks, trend velocity and peak retention points...")
        moments, detection_meta = await detect_viral_moments(
            transcript_data=transcript_data,
            min_duration=min_dur,
            max_duration=max_dur,
            num_clips=num_clips,
            target_trend_id=target_trend_id
        )

        if not moments:
            raise RuntimeError("No viral moments could be extracted from this video transcript.")

        total_moments = len(moments)
        target_count = detection_meta.get("target_clip_count", total_moments)
        notice_message = detection_meta.get("notice_message")
        logger.info(f"Extracted {total_moments} viral moments (Target: {target_count}).")

        update_job_progress(
            job_id,
            stage="finding_moments",
            progress=55,
            current_step=f"Found {total_moments} moments (Target: {target_count}). Starting vertical rendering...",
            target_clip_count=target_count,
            actual_clip_count=0,
            notice_message=notice_message
        )

        # ================= STAGE 4 & 5: CROPPING & SUBTITLING (PARTIAL RENDERING SUPPORT) =================
        from app.services.subtitle_script import apply_subtitle_script_rules, normalize_language_code
        eff_lang = normalize_language_code((spoken_language if (spoken_language and spoken_language not in ("auto", "original", "")) else None) or detected_lang)
        ai_enable_subs = subtitle_script != "off" and bool(payload.get("enable_subtitles", True))
        ai_sub_pos = payload.get("subtitle_position", "bottom")

        created_clip_paths = []
        for idx, moment in enumerate(moments, 1):
            step_pct = 55 + int((idx / total_moments) * 35) # 55% to 90%
            m_dur = moment["duration"]
            update_job_progress(
                job_id, stage="cropping", progress=step_pct,
                current_step=f"Rendering clip #{idx}/{total_moments} ({m_dur:.1f}s) & tracking speaker..."
            )

            m_subs = moment.get("subtitles", [])
            if ai_enable_subs and m_subs:
                try:
                    m_subs, _, _ = await apply_subtitle_script_rules(
                        segments=m_subs,
                        subtitle_script=subtitle_script,
                        detected_language=eff_lang,
                        target_language=target_language,
                    )
                except Exception as e_sub:
                    logger.warning(f"AI mode subtitle script conversion skipped for clip #{idx}: {e_sub}")
            moment_copy = {**moment, "subtitles": m_subs if ai_enable_subs else []}

            clip_path = await render_single_moment(
                job_id=job_id,
                idx=idx,
                moment=moment_copy,
                url=url,
                source_file=source_file,
                stream_urls=stream_urls,
                crop_mode=crop_mode,
                fps=fps,
                resolution=resolution,
                target_language="original",
                custom_subtitle_style=custom_subtitle_style,
                enable_ai_upscale=enable_ai_upscale,
                enable_subtitles=ai_enable_subs,
                subtitle_position=ai_sub_pos,
            )

            if clip_path:
                created_clip_paths.append(clip_path)
                # Expose partial results immediately to API and UI
                update_job_progress(
                    job_id, stage="cropping", progress=step_pct,
                    current_step=f"Finished rendering clip #{idx}/{total_moments} ({m_dur:.1f}s)",
                    actual_clip_count=len(created_clip_paths)
                )

        # ================= STAGE 6: RENDERING & PACKAGING =================
        update_job_progress(job_id, stage="rendering", progress=95, current_step="Assembling bulk download ZIP archive and finalizing...")

        if created_clip_paths:
            zip_dest = str(settings.EXPORTS_DIR / f"{job_id}_all_shorts.zip")
            await asyncio.to_thread(package_clips_zip, job_id, created_clip_paths, zip_dest)

        # Collect rendered clip details for debug_report section (h)
        rendered_clips_debug = []
        for c_path in created_clip_paths:
            if Path(c_path).exists():
                from app.utils.ffmpeg_utils import get_video_metadata
                meta = get_video_metadata(c_path)
                rendered_clips_debug.append({
                    "path": c_path,
                    "filename": Path(c_path).name,
                    "width": meta.get("width", 1080),
                    "height": meta.get("height", 1920),
                    "duration": meta.get("duration", 0.0),
                    "fps": meta.get("fps", fps),
                    "file_size_bytes": os.path.getsize(c_path),
                    "aspect_ratio": "9:16",
                    "sar": "1:1",
                    "dar": "9:16"
                })

        # Assemble full debug report
        debug_report = {
            "settings_received": {
                "target_count": num_clips if num_clips else "auto",
                "min_duration": min_dur,
                "max_duration": max_dur,
                "clip_count_mode": clip_count_mode,
                "resolution": resolution,
                "crop_mode": crop_mode,
                "force_fresh": payload.get("force_fresh", False)
            },
            "video_metadata": {
                "title": source_title,
                "real_duration": source_duration,
                "captions_found": bool(transcript_data and len(transcript_data.get("segments", [])) > 0),
                "caption_type": "timed_captions" if (transcript_data and transcript_data.get("language_probability") == 0.99) else "faster_whisper",
                "heatmap_detected": False
            },
            "audio_downloaded": {
                "file_path": audio_file or "None (direct dialogue captions used)",
                "file_size_bytes": os.path.getsize(audio_file) if (audio_file and os.path.exists(audio_file)) else 0,
                "duration": source_duration
            },
            "candidate_windows": {
                "count": len(detection_meta.get("candidate_windows", [])),
                "windows": [
                    {
                        "start": round(w["start"], 1),
                        "end": round(w["end"], 1),
                        "energy_wps": round(w.get("energy", 0.0), 2),
                        "words": w.get("word_count", 0),
                        "reason": "high_speech_density"
                    }
                    for w in detection_meta.get("candidate_windows", [])[:20]
                ]
            },
            "transcript": {
                "word_count": sum(len(s.get("words", [])) for s in transcript_data.get("segments", [])),
                "language": transcript_data.get("language", "unknown"),
                "preview_200": (transcript_data.get("full_text", "") or " ".join(s.get("text", "") for s in transcript_data.get("segments", [])))[:200]
            },
            "ai_call": detection_meta.get("ai_call_debug", {}),
            "validation": detection_meta.get("validation_debug", {}),
            "render": rendered_clips_debug
        }

        from app.services.db import save_job_debug_report
        save_job_debug_report(job_id, debug_report)

        update_job_progress(
            job_id, stage="completed", progress=100,
            current_step=f"All {len(created_clip_paths)} viral short clips generated successfully!",
            status="completed",
            actual_clip_count=len(created_clip_paths),
            notice_message=notice_message,
            debug_report_json=json.dumps(debug_report)
        )
        logger.info(f"Job {job_id} completed successfully with {len(created_clip_paths)} clips!")

    except Exception as e:
        logger.exception(f"Job {job_id} encountered fatal error")
        update_job_progress(
            job_id, stage="failed", progress=0,
            current_step="Processing stopped due to error.",
            status="failed",
            error=str(e)
        )

async def generate_more_clips_job(job_id: str, additional_count: int = 3):
    """
    Finds N more clips without repeating existing ones and without re-downloading or re-transcribing.
    Uses the cached transcript from the existing job record.
    """
    logger.info(f"Generating {additional_count} more clips for job {job_id} using cached transcript...")
    job_rec = get_job_record(job_id)
    if not job_rec:
        logger.error(f"Job {job_id} not found.")
        return

    payload = job_rec.get("payload", {})
    url = payload.get("url")
    source_file = job_rec.get("source_file")
    min_dur = int(payload.get("min_clip_duration", 30))
    max_dur = int(payload.get("max_clip_duration", 60))
    target_trend_id = payload.get("target_trend_id")
    target_language = payload.get("subtitle_language") or payload.get("target_language", "original")
    crop_mode = payload.get("crop_mode", "auto_face")
    fps = payload.get("fps", 30)
    resolution = payload.get("resolution", "1080x1920")
    enable_ai_upscale = payload.get("enable_ai_upscale", False)
    custom_subtitle_style = payload.get("subtitle_style")

    existing_clips = get_job_clips(job_id)
    existing_intervals = [(float(c["start_time"]), float(c["end_time"])) for c in existing_clips]

    transcript_json = job_rec.get("transcript_json")
    if not transcript_json:
        raise RuntimeError("No cached transcript found for this job. Cannot generate additional clips.")
    transcript_data = json.loads(transcript_json)

    update_job_progress(
        job_id, stage="finding_moments", progress=60,
        current_step=f"Analyzing cached transcript for {additional_count} new viral moments...",
        status="processing"
    )

    moments, detection_meta = await detect_viral_moments(
        transcript_data=transcript_data,
        min_duration=min_dur,
        max_duration=max_dur,
        num_clips=additional_count,
        target_trend_id=target_trend_id,
        existing_clip_intervals=existing_intervals
    )

    if not moments:
        update_job_progress(
            job_id, stage="completed", progress=100,
            current_step="No additional moments found in video transcript.",
            status="completed",
            notice_message=f"Found {len(existing_clips)} of {len(existing_clips) + additional_count} clips. The video may not have more strong moments."
        )
        return

    stream_urls = None
    if url:
        inspect_info = await asyncio.to_thread(inspect_video_streams, url)
        stream_urls = {
            "v_url": inspect_info.get("v_url"),
            "a_url": inspect_info.get("a_url")
        }

    start_idx = len(existing_clips) + 1
    new_clip_paths = []
    for offset, moment in enumerate(moments):
        curr_idx = start_idx + offset
        m_dur = moment["duration"]
        update_job_progress(
            job_id, stage="cropping", progress=65 + int((offset / len(moments)) * 30),
            current_step=f"Rendering additional clip #{curr_idx} ({m_dur:.1f}s)...",
            status="processing"
        )
        clip_path = await render_single_moment(
            job_id=job_id,
            idx=curr_idx,
            moment=moment,
            url=url,
            source_file=source_file,
            stream_urls=stream_urls,
            crop_mode=crop_mode,
            fps=fps,
            resolution=resolution,
            target_language=target_language,
            custom_subtitle_style=custom_subtitle_style,
            enable_ai_upscale=enable_ai_upscale
        )
        if clip_path:
            new_clip_paths.append(clip_path)

    # Re-package ZIP with all clips
    all_clips = get_job_clips(job_id)
    all_paths = [c["video_path"] for c in all_clips if c.get("video_path") and Path(c["video_path"]).exists()]
    if all_paths:
        zip_dest = str(settings.EXPORTS_DIR / f"{job_id}_all_shorts.zip")
        await asyncio.to_thread(package_clips_zip, job_id, all_paths, zip_dest)

    notice_msg = detection_meta.get("notice_message")
    update_job_progress(
        job_id,
        stage="completed",
        progress=100,
        current_step=f"Successfully added {len(new_clip_paths)} more clips!",
        status="completed",
        target_clip_count=len(existing_clips) + additional_count,
        actual_clip_count=len(all_clips),
        notice_message=notice_msg
    )
    logger.info(f"Job {job_id} successfully augmented with {len(new_clip_paths)} new clips.")
