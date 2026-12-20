import os
import re
import math
import json
import asyncio
import logging
import subprocess
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

from app.config import settings
from app.services.db import get_setting
from app.utils.ffmpeg_utils import find_ffmpeg

logger = logging.getLogger(__name__)


def compute_split_plan_preview(
    total_duration: float,
    min_duration: int = 30,
    max_duration: int = 50,
    range_start: Optional[float] = None,
    range_end: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Calculate the deterministic part count and estimated render time before starting.
    Target length is centered around ~40s (midpoint of min/max).
    """
    min_d = max(5, int(min_duration))
    max_d = max(min_d + 5, int(max_duration))
    eff_start = max(0.0, float(range_start or 0.0))
    eff_end = min(float(total_duration), float(range_end)) if range_end and range_end > 0 else float(total_duration)
    if eff_end <= eff_start:
        eff_start = 0.0
        eff_end = float(total_duration)

    span = max(0.0, eff_end - eff_start)
    if span <= 0:
        return {
            "num_parts": 0,
            "span_seconds": 0.0,
            "estimated_minutes": 0.0,
            "short_video": False,
        }

    if span <= min_d:
        return {
            "num_parts": 1,
            "span_seconds": round(span, 2),
            "estimated_minutes": 0.4,
            "short_video": True,
        }

    target_len = (min_d + max_d) / 2.0
    n_min = max(1, math.ceil(span / max_d))
    n_max = max(1, math.floor(span / min_d))

    raw_n = max(1, math.ceil(span / target_len))
    if n_min <= n_max:
        num_parts = max(n_min, min(n_max, raw_n))
    else:
        # Rare narrow custom range (e.g. span=55s with 30-50s)
        num_parts = n_min

    # Estimate ~20s per part with 3x parallel rendering (~0.12 min/part + overhead)
    est_minutes = round(max(0.5, (num_parts * 20.0 / 2.5) / 60.0 + 0.3), 1)
    return {
        "num_parts": num_parts,
        "span_seconds": round(span, 2),
        "estimated_minutes": est_minutes,
        "short_video": False,
    }


def detect_silence_and_scene_cuts(
    media_path: str,
    start_time: float,
    end_time: float,
) -> List[float]:
    """
    Fallback cut-point finder when no speech transcript is available.
    Uses FFmpeg silencedetect first, then FFmpeg scene change detection.
    Returns sorted list of candidate boundary timestamps in seconds.
    """
    if not media_path or not Path(media_path).exists():
        return []

    ffmpeg_exe = find_ffmpeg()
    span = max(1.0, end_time - start_time)
    cuts: List[float] = []

    # 1. Detect audio silence midpoints
    try:
        cmd = [
            ffmpeg_exe, "-hide_banner", "-nostats",
            "-ss", str(start_time), "-t", str(span),
            "-i", media_path,
            "-af", "silencedetect=noise=-32dB:d=0.4",
            "-f", "null", "-"
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=45)
        sil_starts = [float(m) for m in re.findall(r"silence_start:\s*([0-9.]+)", res.stderr)]
        sil_ends = [float(m) for m in re.findall(r"silence_end:\s*([0-9.]+)", res.stderr)]
        for i, s in enumerate(sil_starts):
            e = sil_ends[i] if i < len(sil_ends) else s + 0.4
            cuts.append(round(start_time + (s + e) / 2.0, 2))
    except Exception as e:
        logger.debug(f"Silence detection skipped: {e}")

    # 2. If few/no silences and input has video, detect scene transitions
    if len(cuts) < 2:
        try:
            cmd_scene = [
                ffmpeg_exe, "-hide_banner",
                "-ss", str(start_time), "-t", str(span),
                "-i", media_path,
                "-vf", "select='gt(scene,0.35)',showinfo",
                "-f", "null", "-"
            ]
            res_sc = subprocess.run(cmd_scene, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
            for m in re.findall(r"pts_time:([0-9.]+)", res_sc.stderr):
                cuts.append(round(start_time + float(m), 2))
        except Exception as e:
            logger.debug(f"Scene detection skipped: {e}")

    return sorted(set(c for c in cuts if start_time < c < end_time))


def _extract_speech_cut_candidates(
    transcript_data: Optional[Dict[str, Any]],
    range_start: float,
    range_end: float,
) -> Tuple[List[float], List[float]]:
    """
    Returns (sentence_end_times, pause_times) from transcript segments/words.
    """
    if not transcript_data:
        return [], []

    sentence_ends: List[float] = []
    pause_points: List[float] = []

    all_words: List[Dict[str, Any]] = []
    for seg in transcript_data.get("segments", []):
        words = seg.get("words") or []
        if words:
            for w in words:
                w_end = float(w.get("end", seg.get("end", 0.0)))
                w_start = float(w.get("start", seg.get("start", 0.0)))
                if range_start <= w_end <= range_end:
                    all_words.append({"word": str(w.get("word", "")), "start": w_start, "end": w_end})
        else:
            seg_end = float(seg.get("end", 0.0))
            txt = str(seg.get("text", "")).strip()
            if range_start < seg_end < range_end:
                if txt.endswith((".", "?", "!")):
                    sentence_ends.append(round(seg_end, 2))
                else:
                    pause_points.append(round(seg_end, 2))

    all_words.sort(key=lambda x: x["start"])
    for i, w in enumerate(all_words):
        txt = w["word"].strip()
        if txt.endswith((".", "?", "!", "।")):
            sentence_ends.append(round(w["end"], 2))
        if i + 1 < len(all_words):
            gap = all_words[i + 1]["start"] - w["end"]
            if gap >= 0.35:
                pause_points.append(round((w["end"] + all_words[i + 1]["start"]) / 2.0, 2))

    return sorted(set(sentence_ends)), sorted(set(pause_points))


def split_video_into_parts(
    total_duration: float,
    min_duration: int = 30,
    max_duration: int = 50,
    range_start: Optional[float] = None,
    range_end: Optional[float] = None,
    transcript_data: Optional[Dict[str, Any]] = None,
    fallback_cuts: Optional[List[float]] = None,
    max_parts: int = 30,
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """
    Deterministically splits a video (or chosen range) into consecutive, non-overlapping,
    gap-free parts bounded by [min_duration, max_duration].

    Each cut boundary moves up to +/- 5s to snap to the nearest sentence end, speech pause,
    or silence/scene transition while guaranteeing both adjacent parts stay within [min, max].
    """
    min_d = float(max(5, int(min_duration)))
    max_d = float(max(min_d + 5, int(max_duration)))

    eff_start = max(0.0, float(range_start or 0.0))
    eff_end = min(float(total_duration), float(range_end)) if range_end and range_end > 0 else float(total_duration)
    if eff_end <= eff_start:
        eff_start = 0.0
        eff_end = float(total_duration)

    span = eff_end - eff_start
    if span <= 0.5:
        raise ValueError("Selected video range has zero duration.")

    # Edge case: entire video or selected range is shorter than min_duration
    if span < min_d:
        notice = (
            f"Video/range duration ({span:.1f}s) is shorter than minimum part length ({int(min_d)}s). "
            "Created 1 single clip covering the full duration."
        )
        return [{
            "index": 1,
            "start_time": round(eff_start, 2),
            "end_time": round(eff_end, 2),
            "duration": round(span, 2),
            "cut_reason": "single_short_clip",
        }], notice

    target_len = (min_d + max_d) / 2.0  # e.g. 40s for 30-50s
    num_parts = max(1, math.ceil(span / target_len))

    # Tail rule:
    # Step 1: check if naive target-length slicing would leave a short remainder (< min_d)
    # and merge or rebalance cleanly so every single part is inside [min_d, max_d].
    n_min = max(1, math.ceil(span / max_d))
    n_max = max(1, math.floor(span / min_d))

    if n_min <= n_max:
        num_parts = max(n_min, min(n_max, num_parts))
    else:
        # Unsplittable awkward length like 55s with 30-50s bounds
        notice = (
            f"Video/range duration ({span:.1f}s) cannot be evenly divided into parts within {int(min_d)}-{int(max_d)}s. "
            "Created 1 single clip."
        )
        return [{
            "index": 1,
            "start_time": round(eff_start, 2),
            "end_time": round(eff_end, 2),
            "duration": round(span, 2),
            "cut_reason": "single_unsplit_clip",
        }], notice

    notice = None
    if max_parts > 0 and num_parts > max_parts:
        # Respect user's max_parts cap by capping covered end if needed, or warn
        capped_end = min(eff_end, eff_start + max_parts * max_d)
        if capped_end < eff_end:
            notice = f"Split reached max parts limit ({max_parts}). Covered {eff_start:.0f}s to {capped_end:.0f}s."
            eff_end = capped_end
            span = eff_end - eff_start
        num_parts = max_parts

    # Balanced nominal cut points
    part_len = span / num_parts
    sentence_ends, pause_points = _extract_speech_cut_candidates(transcript_data, eff_start, eff_end)
    media_cuts = sorted(set(fallback_cuts or []))

    cuts: List[float] = [round(eff_start, 2)]
    cut_reasons: List[str] = []

    for i in range(1, num_parts):
        prev_cut = cuts[-1]
        remaining_parts = num_parts - i
        nominal = eff_start + (i * part_len)

        # Strict feasible window for this cut so current part AND remaining parts stay inside [min_d, max_d]
        min_for_curr = prev_cut + min_d
        max_for_curr = prev_cut + max_d
        min_for_rem = eff_end - (remaining_parts * max_d)
        max_for_rem = eff_end - (remaining_parts * min_d)

        feasible_low = max(min_for_curr, min_for_rem, nominal - 5.0)
        feasible_high = min(max_for_curr, max_for_rem, nominal + 5.0)

        # Fallback clamp if floating boundaries are slightly tight
        strict_low = max(min_for_curr, min_for_rem)
        strict_high = min(max_for_curr, max_for_rem)

        chosen = round(max(strict_low, min(strict_high, nominal)), 2)
        reason = "exact_interval"

        if feasible_low <= feasible_high:
            # Prefer sentence ends first, then speech pauses, then silence/scene cuts
            sent_candidates = [c for c in sentence_ends if feasible_low <= c <= feasible_high]
            pause_candidates = [c for c in pause_points if feasible_low <= c <= feasible_high]
            media_candidates = [c for c in media_cuts if feasible_low <= c <= feasible_high]

            if sent_candidates:
                chosen = min(sent_candidates, key=lambda c: abs(c - nominal))
                reason = "sentence_boundary"
            elif pause_candidates:
                chosen = min(pause_candidates, key=lambda c: abs(c - nominal))
                reason = "speech_pause"
            elif media_candidates:
                chosen = min(media_candidates, key=lambda c: abs(c - nominal))
                reason = "silence_or_scene"

        cuts.append(round(chosen, 2))
        cut_reasons.append(reason)

    cuts.append(round(eff_end, 2))

    parts: List[Dict[str, Any]] = []
    for i in range(num_parts):
        p_start = cuts[i]
        p_end = cuts[i + 1]
        p_dur = round(p_end - p_start, 2)
        parts.append({
            "index": i + 1,
            "start_time": p_start,
            "end_time": p_end,
            "duration": p_dur,
            "cut_reason": cut_reasons[i - 1] if i > 0 else "start_of_range",
        })

    return parts, notice


def slice_transcript_for_part(
    transcript_data: Optional[Dict[str, Any]],
    part_start: float,
    part_end: float,
) -> Tuple[List[Dict[str, Any]], str]:
    """
    Slices transcript segments/words into clip-relative timestamps [0.0, duration]
    and builds the real spoken text string for this part.
    """
    if not transcript_data:
        return [], ""

    rel_segments: List[Dict[str, Any]] = []
    text_chunks: List[str] = []

    for seg_idx, seg in enumerate(transcript_data.get("segments", [])):
        s_start = float(seg.get("start", 0.0))
        s_end = float(seg.get("end", 0.0))
        if s_end <= part_start or s_start >= part_end:
            continue

        words = seg.get("words") or []
        rel_words = []
        for w in words:
            w_s = float(w.get("start", s_start))
            w_e = float(w.get("end", s_end))
            if w_e <= part_start or w_s >= part_end:
                continue
            rel_s = max(0.0, round(w_s - part_start, 2))
            rel_e = min(round(part_end - part_start, 2), round(w_e - part_start, 2))
            if rel_e > rel_s:
                rel_words.append({
                    "word": w.get("word", ""),
                    "start": rel_s,
                    "end": rel_e,
                })

        if rel_words:
            seg_text = " ".join(rw["word"].strip() for rw in rel_words).strip()
            rel_segments.append({
                "id": seg_idx,
                "start": rel_words[0]["start"],
                "end": rel_words[-1]["end"],
                "text": seg_text,
                "words": rel_words,
            })
            text_chunks.append(seg_text)
        else:
            seg_text = str(seg.get("text", "")).strip()
            if seg_text:
                rel_s = max(0.0, round(s_start - part_start, 2))
                rel_e = min(round(part_end - part_start, 2), round(s_end - part_start, 2))
                if rel_e > rel_s:
                    rel_segments.append({
                        "id": seg_idx,
                        "start": rel_s,
                        "end": rel_e,
                        "text": seg_text,
                        "words": [],
                    })
                    text_chunks.append(seg_text)

    return rel_segments, " ".join(text_chunks).strip()


def _fallback_part_metadata(
    source_title: str,
    part_idx: int,
    total_parts: int,
    part_text: str,
) -> Dict[str, Any]:
    """Deterministic fallback metadata built from real video title and transcript words."""
    clean_title = (source_title or "Video").strip()
    part_tag = f"Part {part_idx}/{total_parts}"
    title_with_part = f"{clean_title} — {part_tag}"

    from app.services.subtitle_script import sanitize_hashtags
    tags = sanitize_hashtags([], source_title=clean_title, part_text=part_text)

    snippet = " ".join(part_text.split()[:16]).strip() if part_text else clean_title
    if part_idx < total_parts:
        next_line = f"Watch Part {part_idx + 1} next"
    else:
        next_line = f"Final part ({part_tag})"

    caption = f"{snippet} ({part_tag}). {next_line}".strip()
    return {
        "hook_line": title_with_part,
        "title_variations": {
            "curiosity": title_with_part,
            "shock": title_with_part,
            "question": title_with_part,
        },
        "caption": caption,
        "hashtags": tags[:5],
    }


async def generate_part_text_metadata(
    source_title: str,
    part_idx: int,
    total_parts: int,
    part_text: str,
) -> Dict[str, Any]:
    """
    One cheap AI call per part based on that part's real transcript.
    If AI is unconfigured, subtitles are off, or AI fails, smoothly falls back
    to '{video_title} — Part X/N' and 'Watch Part X+1 next' without ever failing the job.
    """
    fallback = _fallback_part_metadata(source_title, part_idx, total_parts, part_text)
    if not part_text or len(part_text.strip()) < 20:
        return fallback

    gemini_key = get_setting("gemini_api_key", settings.GEMINI_API_KEY)
    claude_key = get_setting("claude_api_key", settings.ANTHROPIC_API_KEY)
    if not gemini_key and not claude_key:
        return fallback

    next_hint = f"Watch Part {part_idx + 1} next" if part_idx < total_parts else f"Part {part_idx}/{total_parts} finale"
    prompt = (
        f"You are titling {source_title} — Part {part_idx}/{total_parts}.\n"
        f"Using ONLY the real transcript snippet below, write a short JSON object with:\n"
        f'- "title": short topic title ending with "Part {part_idx}/{total_parts}"\n'
        f'- "caption": 1-2 sentence summary grounded in the transcript, ending with "{next_hint}"\n'
        f'- "hashtags": array of 4-5 relevant hashtags\n\n'
        f"Transcript:\n{part_text[:1800]}"
    )

    try:
        import httpx
        parsed = None
        if gemini_key:
            body = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 300}
            }
            async with httpx.AsyncClient(timeout=18.0) as client:
                for model in ["gemini-flash-lite-latest", "gemini-3-flash-preview"]:
                    resp = await client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}",
                        json=body,
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        txt = data["candidates"][0]["content"]["parts"][0]["text"]
                        parsed = json.loads(txt)
                        break
        elif claude_key:
            async with httpx.AsyncClient(timeout=18.0) as client:
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": claude_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": "claude-3-5-haiku-latest",
                        "max_tokens": 300,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                if resp.status_code == 200:
                    txt = resp.json()["content"][0]["text"]
                    m = re.search(r"\{.*\}", txt, re.DOTALL)
                    if m:
                        parsed = json.loads(m.group(0))

        if isinstance(parsed, dict):
            part_tag = f"Part {part_idx}/{total_parts}"
            ai_title = str(parsed.get("title") or "").strip() or fallback["hook_line"]
            if part_tag.lower() not in ai_title.lower():
                ai_title = f"{ai_title} — {part_tag}"

            ai_caption = str(parsed.get("caption") or "").strip() or fallback["caption"]
            if part_idx < total_parts and f"watch part {part_idx + 1} next" not in ai_caption.lower():
                ai_caption = f"{ai_caption.rstrip('.')} — Watch Part {part_idx + 1} next"

            ai_tags = parsed.get("hashtags")
            if isinstance(ai_tags, list) and ai_tags:
                from app.services.subtitle_script import sanitize_hashtags
                clean_tags = sanitize_hashtags([str(t) for t in ai_tags], source_title=source_title, part_text=part_text)
            else:
                clean_tags = fallback["hashtags"]

            return {
                "hook_line": ai_title,
                "title_variations": {
                    "curiosity": ai_title,
                    "shock": ai_title,
                    "question": ai_title,
                },
                "caption": ai_caption,
                "hashtags": clean_tags,
            }
    except Exception as e:
        logger.warning(f"Optional AI metadata call skipped for Part {part_idx}/{total_parts}: {e}")

    return fallback
