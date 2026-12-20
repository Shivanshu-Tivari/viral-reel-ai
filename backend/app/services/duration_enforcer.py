import logging
from typing import List, Dict, Any, Optional, Tuple

logger = logging.getLogger(__name__)

def calculate_auto_clip_count(duration_seconds: float, user_requested_count: Optional[int] = None) -> int:
    """
    AUTO MODE RULES (based on video duration):
    - Under 10 minutes (< 600s): 3 clips minimum
    - 10 to 60 minutes (600s - 3600s): 5 clips minimum
    - 1 hour or longer (>= 3600s): at least 5 clips, plus 1 extra clip for every additional 15 minutes
      (example: 2 hours = 9 clips, 10 hours = about 41 clips)
    - Cap Auto mode at 30 clips. The user can raise it manually up to 50.
    - If user picks a number, use exactly that as the target.
    """
    if user_requested_count is not None and user_requested_count > 0:
        return max(1, min(50, int(user_requested_count)))
    
    duration_minutes = duration_seconds / 60.0
    if duration_minutes < 10.0:
        return 3
    elif duration_minutes <= 60.0:
        return 5
    else:
        extra_15min_blocks = int((duration_minutes - 60.0) // 15)
        auto_count = 5 + extra_15min_blocks
        return min(30, auto_count)

def get_all_words_sorted(segments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Extract flat list of all words with absolute timestamps."""
    words = []
    for s in segments:
        for w in s.get("words", []):
            words.append({
                "word": w.get("word", "").strip(),
                "start": float(w.get("start", 0.0)),
                "end": float(w.get("end", 0.0))
            })
    words.sort(key=lambda x: x["start"])
    return words

def enforce_clip_duration_and_boundaries(
    clip: Dict[str, Any],
    segments: List[Dict[str, Any]],
    min_dur: int = 30,
    max_dur: int = 60,
    total_duration: float = 0.0,
    allow_slight_widening: bool = False
) -> Optional[Dict[str, Any]]:
    """
    Enforce clip duration strictly between min_dur and max_dur:
    - Duration = end - start
    - Snap start to sentence beginning or word boundary.
    - Snap end to sentence ending (. ! ?) or natural pause.
    - Remove silence longer than 1.0s at start or end.
    - Too short: extend to next/previous sentence boundary.
    - Too long: trim to last complete sentence before max. If none, cut at pause.
    - Never cut a word in half.
    """
    effective_min = (min_dur - 2) if allow_slight_widening else min_dur
    effective_max = (max_dur + 5) if allow_slight_widening else max_dur

    raw_start = float(clip.get("start_time", 0.0))
    raw_end = float(clip.get("end_time", raw_start + 45.0))
    raw_dur = raw_end - raw_start

    words = get_all_words_sorted(segments)
    if not words:
        # If no words available, enforce mathematical bounds
        start = max(0.0, raw_start)
        end = max(start + effective_min, min(raw_end, start + effective_max))
        dur = end - start
        if total_duration > 0 and end > total_duration:
            end = total_duration
            start = max(0.0, end - effective_min)
            dur = end - start
        if dur < effective_min * 0.8:
            return None
        clip_copy = dict(clip)
        clip_copy["start_time"] = round(start, 2)
        clip_copy["end_time"] = round(end, 2)
        clip_copy["duration"] = round(dur, 2)
        return clip_copy

    # Find words inside or adjacent to candidate range (within 10s)
    candidate_words = [w for w in words if w["end"] >= raw_start - 5.0 and w["start"] <= raw_end + 5.0]
    if not candidate_words:
        # No speech in this section: enforce mathematical bounds without snapping to distant words at 0:00!
        start = max(0.0, raw_start)
        end = max(start + effective_min, min(raw_end, start + effective_max))
        if total_duration > 0 and end > total_duration:
            end = total_duration
            start = max(0.0, end - effective_min)
        dur = end - start
        if dur < effective_min * 0.8:
            return None
        clip_copy = dict(clip)
        clip_copy["start_time"] = round(start, 2)
        clip_copy["end_time"] = round(end, 2)
        clip_copy["duration"] = round(dur, 2)
        clip_copy["auto_adjusted"] = True
        clip_copy["adjustment_note"] = "Exact time boundaries applied (music/action section)."
        return clip_copy

    # 1. Snap start to closest word boundary within reasonable window
    closest_start_idx = min(range(len(words)), key=lambda idx: abs(words[idx]["start"] - raw_start))
    if abs(words[closest_start_idx]["start"] - raw_start) <= 10.0:
        start_word_idx = closest_start_idx
        spoken_start = words[start_word_idx]["start"]
        start_time = spoken_start if spoken_start > raw_start + 1.0 else words[start_word_idx]["start"]
    else:
        start_time = max(0.0, raw_start)
        start_word_idx = closest_start_idx

    # 2. Snap end to word boundary
    closest_end_idx = min(range(start_word_idx, len(words)), key=lambda idx: abs(words[idx]["end"] - raw_end))
    if abs(words[closest_end_idx]["end"] - raw_end) <= 10.0:
        end_word_idx = closest_end_idx
        end_time = words[end_word_idx]["end"]
    else:
        end_time = min(total_duration if total_duration > 0 else raw_end, max(start_time + effective_min, raw_end))
        end_word_idx = closest_end_idx

    dur = end_time - start_time
    auto_adjusted = False
    adjustment_note = None

    # Sentence boundary helpers (check if word ends with . ! ?)
    def is_sentence_end(w_idx: int) -> bool:
        if w_idx < 0 or w_idx >= len(words):
            return True
        w_text = words[w_idx]["word"]
        return bool(w_text and w_text[-1] in ".!?")

    # 3. IF TOO SHORT: extend end (or start) to next sentence boundary
    if dur < effective_min:
        logger.info(f"Clip too short ({dur:.1f}s < {effective_min}s). Extending to sentence boundaries...")
        # Extend forward first
        curr_idx = end_word_idx
        extended = False
        while curr_idx + 1 < len(words):
            curr_idx += 1
            cand_dur = words[curr_idx]["end"] - start_time
            if cand_dur >= effective_min and (is_sentence_end(curr_idx) or cand_dur >= effective_min + 5.0):
                end_time = words[curr_idx]["end"]
                end_word_idx = curr_idx
                dur = end_time - start_time
                extended = True
                break
            if cand_dur > effective_max:
                # Can't extend forward without exceeding max, stop
                break

        # If still too short, extend backward
        if dur < effective_min and start_word_idx > 0:
            b_idx = start_word_idx
            while b_idx > 0:
                b_idx -= 1
                cand_dur = end_time - words[b_idx]["start"]
                if cand_dur >= effective_min:
                    start_time = words[b_idx]["start"]
                    start_word_idx = b_idx
                    dur = end_time - start_time
                    extended = True
                    break
                if cand_dur > effective_max:
                    break

        if dur >= effective_min:
            auto_adjusted = True
            adjustment_note = f"Extended from {raw_dur:.1f}s to {dur:.1f}s to meet {min_dur}s minimum."
            logger.warning(f"Clip duration adjusted: {adjustment_note}")

    # 4. IF TOO LONG: trim to last complete sentence before maximum
    if dur > effective_max:
        logger.info(f"Clip too long ({dur:.1f}s > {effective_max}s). Trimming to sentence boundary or natural pause...")
        # Search backwards from end_word_idx for a sentence end
        trimmed = False
        best_pause_idx = -1
        max_pause_gap = 0.0

        for idx in range(end_word_idx, start_word_idx, -1):
            cand_dur = words[idx]["end"] - start_time
            if cand_dur <= effective_max:
                if is_sentence_end(idx) and cand_dur >= effective_min:
                    end_time = words[idx]["end"]
                    end_word_idx = idx
                    dur = end_time - start_time
                    trimmed = True
                    break
                # Keep track of natural pauses (gap between words >= 0.4s)
                if idx < len(words) - 1:
                    gap = words[idx + 1]["start"] - words[idx]["end"]
                    if gap >= 0.4 and gap > max_pause_gap and cand_dur >= effective_min:
                        max_pause_gap = gap
                        best_pause_idx = idx

        # If no sentence boundary fit, cut at nearest pause
        if not trimmed and best_pause_idx != -1:
            end_time = words[best_pause_idx]["end"]
            end_word_idx = best_pause_idx
            dur = end_time - start_time
            trimmed = True

        # Last resort: cut at latest word that fits within max
        if not trimmed:
            for idx in range(end_word_idx, start_word_idx, -1):
                cand_dur = words[idx]["end"] - start_time
                if cand_dur <= effective_max:
                    end_time = words[idx]["end"]
                    dur = cand_dur
                    trimmed = True
                    break

        if trimmed:
            auto_adjusted = True
            adjustment_note = f"Trimmed from {raw_dur:.1f}s to {dur:.1f}s to fit within {max_dur}s maximum."
            logger.warning(f"Clip duration adjusted: {adjustment_note}")

    # Final validity check
    if dur < effective_min or dur > effective_max:
        logger.warning(f"Clip could not fit target duration range ({dur:.1f}s vs {min_dur}-{max_dur}s). Discarding candidate.")
        return None

    # Never cut a word in half: start_time and end_time already aligned to word boundaries
    clip_copy = dict(clip)
    clip_copy["start_time"] = round(start_time, 2)
    clip_copy["end_time"] = round(end_time, 2)
    clip_copy["duration"] = round(dur, 2)
    clip_copy["auto_adjusted"] = auto_adjusted
    clip_copy["adjustment_note"] = adjustment_note
    return clip_copy

def remove_overlapping_clips(clips: List[Dict[str, Any]], max_overlap_seconds: float = 3.0) -> List[Dict[str, Any]]:
    """Sort clips by virality_score descending and discard any that overlap by more than max_overlap_seconds."""
    sorted_clips = sorted(clips, key=lambda c: c.get("virality_score", 0), reverse=True)
    kept = []
    
    for c in sorted_clips:
        s1 = c["start_time"]
        e1 = c["end_time"]
        overlaps = False
        for k in kept:
            s2 = k["start_time"]
            e2 = k["end_time"]
            overlap_dur = max(0.0, min(e1, e2) - max(s1, s2))
            if overlap_dur > max_overlap_seconds:
                overlaps = True
                logger.info(f"Discarding overlapping clip ({s1:.1f}s-{e1:.1f}s) in favor of higher-score clip ({s2:.1f}s-{e2:.1f}s)")
                break
        if not overlaps:
            kept.append(c)
            
    # Re-sort kept clips chronologically or preserve rank
    return kept

def filter_spatial_distribution(clips: List[Dict[str, Any]], target_count: int, max_pct_per_10min: float = 0.30) -> List[Dict[str, Any]]:
    """
    Ensure no more than 30% of clips originate from the same 10-minute section of the video.
    Spreads clips across the video timeline.
    """
    max_per_bucket = max(2, int(round(target_count * max_pct_per_10min)))
    bucket_counts: Dict[int, int] = {}
    distributed = []
    overflow = []

    # Process in score order
    for c in sorted(clips, key=lambda x: x.get("virality_score", 0), reverse=True):
        bucket_idx = int(c["start_time"] // 600.0) # 600 seconds = 10 minutes
        curr_count = bucket_counts.get(bucket_idx, 0)
        if curr_count < max_per_bucket:
            bucket_counts[bucket_idx] = curr_count + 1
            distributed.append(c)
        else:
            overflow.append(c)

    # If distributed count is below target and we have overflow, fill from overflow
    while len(distributed) < target_count and overflow:
        distributed.append(overflow.pop(0))

    return distributed
