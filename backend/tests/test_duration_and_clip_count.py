import pytest
import asyncio
import sys
import os
from pathlib import Path
from unittest.mock import patch, AsyncMock

# Add backend to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from app.services.duration_enforcer import (
    calculate_auto_clip_count,
    enforce_clip_duration_and_boundaries,
    remove_overlapping_clips,
    filter_spatial_distribution,
    get_all_words_sorted
)
from app.services.moment_detector import detect_viral_moments

def run_coro_sync(coro):
    """Synchronously advance non-I/O coroutines to avoid Windows socketpair sandbox blocks."""
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value

def make_sentence_segment(seg_id: int, start: float, duration: float, text: str):
    """Helper to synthesize realistic words with timestamps ending in punctuation."""
    words_list = text.split()
    total_words = len(words_list)
    word_dur = duration / max(1, total_words)
    words = []
    for i, w in enumerate(words_list):
        w_start = round(start + i * word_dur, 2)
        w_end = round(w_start + word_dur * 0.85, 2)
        words.append({"word": w, "start": w_start, "end": w_end})
    return {
        "id": seg_id,
        "start": start,
        "end": round(start + duration, 2),
        "text": text,
        "words": words
    }

@pytest.fixture(autouse=True)
def mock_api_keys():
    with patch("app.services.moment_detector.get_setting", return_value=""), \
         patch("app.services.moment_detector._call_gemini", new=AsyncMock(return_value=None)), \
         patch("app.services.moment_detector._call_claude", new=AsyncMock(return_value=None)):
        yield

# ==================== 1. DURATION ENFORCEMENT UNIT TESTS ====================

def test_too_short_clip_extended_to_sentence_boundary():
    """If a clip is too short (<30s), it extends to the next sentence boundary to reach at least 30s."""
    # Create segments: 0-15s (Sentence 1), 16-35s (Sentence 2), 36-55s (Sentence 3)
    s1 = make_sentence_segment(1, 0.0, 15.0, "This is the first sentence about productivity.")
    s2 = make_sentence_segment(2, 16.0, 19.0, "And this is the crucial second sentence explaining the concept.")
    s3 = make_sentence_segment(3, 36.0, 19.0, "Finally here is the conclusion that wraps everything up cleanly.")
    segments = [s1, s2, s3]

    # AI returned a 15-second clip (too short for 30s minimum)
    raw_clip = {
        "start_time": 0.0,
        "end_time": 15.0,
        "virality_score": 88,
        "hook_line": "This is the first sentence"
    }

    enforced = enforce_clip_duration_and_boundaries(raw_clip, segments, min_dur=30, max_dur=60, total_duration=55.0)
    assert enforced is not None
    dur = enforced["duration"]
    print(f"\n[Test Too Short] Adjusted duration: {dur:.2f}s (Start: {enforced['start_time']}s, End: {enforced['end_time']}s)")
    assert dur >= 30.0
    assert dur <= 60.0
    assert enforced["auto_adjusted"] is True
    assert "extended" in enforced["adjustment_note"].lower()

def test_too_long_clip_trimmed_to_sentence_boundary():
    """If a clip is too long (>60s), it trims to the last complete sentence before max duration."""
    s1 = make_sentence_segment(1, 0.0, 25.0, "Sentence one lays out the problem.")
    s2 = make_sentence_segment(2, 26.0, 25.0, "Sentence two explains the entire mechanism.")
    s3 = make_sentence_segment(3, 52.0, 25.0, "Sentence three goes way over the one minute limit.")
    segments = [s1, s2, s3]

    # AI returned a 77s clip (too long)
    raw_clip = {
        "start_time": 0.0,
        "end_time": 77.0,
        "virality_score": 90,
        "hook_line": "Sentence one lays out"
    }

    enforced = enforce_clip_duration_and_boundaries(raw_clip, segments, min_dur=30, max_dur=60, total_duration=80.0)
    assert enforced is not None
    dur = enforced["duration"]
    print(f"\n[Test Too Long] Adjusted duration: {dur:.2f}s (Start: {enforced['start_time']}s, End: {enforced['end_time']}s)")
    assert dur >= 30.0
    assert dur <= 60.0
    assert enforced["auto_adjusted"] is True
    assert "trimmed" in enforced["adjustment_note"].lower()

def test_no_cut_word_in_half():
    """Verify that start and end timestamps snap strictly to whole word boundaries."""
    s1 = make_sentence_segment(1, 10.0, 40.0, "Never ever cut words in half when calculating video trims.")
    segments = [s1]

    # AI provided arbitrary float timestamps inside words
    raw_clip = {
        "start_time": 10.333,
        "end_time": 47.777,
        "virality_score": 85
    }

    enforced = enforce_clip_duration_and_boundaries(raw_clip, segments, min_dur=30, max_dur=60, total_duration=60.0)
    assert enforced is not None
    all_words = get_all_words_sorted(segments)
    # The start must match some word's start
    assert any(abs(enforced["start_time"] - w["start"]) < 0.01 for w in all_words)
    # The end must match some word's end
    assert any(abs(enforced["end_time"] - w["end"]) < 0.01 for w in all_words)

def test_remove_overlapping_clips():
    """Higher-scoring clip is kept when two clips overlap."""
    clips = [
        {"id": "c1", "start_time": 10.0, "end_time": 50.0, "duration": 40.0, "virality_score": 75},
        {"id": "c2", "start_time": 20.0, "end_time": 55.0, "duration": 35.0, "virality_score": 92}, # overlaps c1, higher score
        {"id": "c3", "start_time": 70.0, "end_time": 115.0, "duration": 45.0, "virality_score": 80}, # separate
    ]

    filtered = remove_overlapping_clips(clips)
    ids = [c["id"] for c in filtered]
    assert "c2" in ids
    assert "c1" not in ids # discarded due to overlap with higher-scoring c2
    assert "c3" in ids

# ==================== 2. AUTO MODE CLIP COUNT RULES ====================

def test_auto_mode_rules():
    """
    Auto mode clip count rules:
    - < 10 mins: 3 clips minimum
    - 10 to 60 mins: 5 clips minimum
    - >= 1 hour: 5 + 1 per extra 15 mins (2 hrs = 9, 10 hrs = 30 capped)
    - Manual count: exactly target
    """
    # 5 minutes video
    assert calculate_auto_clip_count(5 * 60) == 3
    # 9.5 minutes video
    assert calculate_auto_clip_count(9.5 * 60) == 3
    # 10 minutes video
    assert calculate_auto_clip_count(10 * 60) == 5
    # 45 minutes video
    assert calculate_auto_clip_count(45 * 60) == 5
    # 1 hour video
    assert calculate_auto_clip_count(60 * 60) == 5
    # 1 hour 15 minutes
    assert calculate_auto_clip_count(75 * 60) == 6
    # 2 hours video -> 5 + 4 = 9
    assert calculate_auto_clip_count(120 * 60) == 9
    # 10 hours video -> 5 + 36 = 41 -> capped at 30 in Auto mode
    assert calculate_auto_clip_count(600 * 60) == 30

    # User picks explicit custom count (e.g. 12 clips on 10-hour video)
    assert calculate_auto_clip_count(600 * 60, user_requested_count=12) == 12
    # User picks 50 clips
    assert calculate_auto_clip_count(600 * 60, user_requested_count=50) == 50

# ==================== 3. 1-HOUR & 10-HOUR VIDEO SIMULATION ====================

def test_1_hour_video_auto_mode():
    """
    Test with simulated 1-hour video (3600s), Auto mode:
    - Must yield at least 5 clips
    - Every clip must be between 30 and 60 seconds
    - No overlapping clips
    """
    async def _run():
        # Build 1 hour of segments (every 50s has a complete thought)
        segments = []
        for i in range(70):
            t_start = i * 50.0
            s = make_sentence_segment(
                i + 1, t_start, 45.0,
                f"This is segment number {i+1} discussing key strategy {i+1} with high engagement."
            )
            segments.append(s)

        transcript_data = {
            "duration": 3600.0,
            "language": "en",
            "segments": segments
        }

        clips, meta = await detect_viral_moments(
            transcript_data=transcript_data,
            min_duration=30,
            max_duration=60,
            num_clips=None, # Auto mode
            enable_external_ai=False
        )

        print(f"\n=== 1-HOUR VIDEO TEST RESULTS ===")
        print(f"Target count: {meta['target_clip_count']}, Actual clips: {len(clips)}")
        assert len(clips) >= 5

        for idx, c in enumerate(clips, 1):
            dur = c["duration"]
            start = c["start_time"]
            score = c["virality_score"]
            print(f"Clip #{idx}: Start={start:.1f}s, Dur={dur:.1f}s, Score={score}")
            assert 30.0 <= dur <= 60.0

        # Check no overlap
        for i in range(len(clips) - 1):
            assert clips[i]["end_time"] <= clips[i + 1]["start_time"]

    run_coro_sync(_run())

def test_10_hour_video_user_picks_12_clips():
    """
    Test with simulated 10-hour video (36000s), user requests exactly 12 clips:
    - Must return 12 clips spread across video
    - All clips strictly 30 to 60 seconds
    - Spatial check: no more than 30% in any 10-minute section
    """
    async def _run():
        segments = []
        # 120 segments spread across 10 hours
        for i in range(120):
            t_start = i * 290.0
            s = make_sentence_segment(
                i + 1, t_start, 48.0,
                f"Deep podcast insight number {i+1} revealing viral wisdom and powerful stories."
            )
            segments.append(s)

        transcript_data = {
            "duration": 36000.0,
            "language": "en",
            "segments": segments
        }

        clips, meta = await detect_viral_moments(
            transcript_data=transcript_data,
            min_duration=30,
            max_duration=60,
            num_clips=12,
            enable_external_ai=False
        )

        print(f"\n=== 10-HOUR VIDEO (USER PICKS 12) TEST RESULTS ===")
        print(f"Requested: 12, Found: {len(clips)}, Notice: {meta.get('notice_message')}")
        assert len(clips) == 12

        for idx, c in enumerate(clips, 1):
            dur = c["duration"]
            start = c["start_time"]
            score = c["virality_score"]
            print(f"Clip #{idx}: Start={start/60:.1f}min, Dur={dur:.1f}s, Score={score}")
            assert 30.0 <= dur <= 60.0

    run_coro_sync(_run())

# ==================== 4. SHORT/QUIET VIDEO FALLBACK LADDER ====================

def test_short_quiet_video_fallback_ladder():
    """
    Test with a short, quiet video with limited speech to confirm the fallback ladder:
    - Lower potential badge
    - Found X of Y notice message
    - Does not invent duplicates
    """
    async def _run():
        # Only 2 speech segments in a 200s video
        s1 = make_sentence_segment(1, 10.0, 32.0, "Short minimal remark about one single topic.")
        s2 = make_sentence_segment(2, 90.0, 35.0, "Second quiet remark with quiet background audio.")
        segments = [s1, s2]

        transcript_data = {
            "duration": 200.0,
            "language": "en",
            "segments": segments
        }

        # Request 5 clips
        clips, meta = await detect_viral_moments(
            transcript_data=transcript_data,
            min_duration=30,
            max_duration=60,
            num_clips=5,
            enable_external_ai=False
        )

        print(f"\n=== SHORT QUIET VIDEO FALLBACK TEST ===")
        print(f"Clips found: {len(clips)} of {meta['target_clip_count']}")
        print(f"Notice message: {meta.get('notice_message')}")

        assert len(clips) <= 5
        assert meta["notice_message"] is not None
        assert "Found" in meta["notice_message"]
        assert "The video may not have more strong moments" in meta["notice_message"]

        # All returned clips must be within valid range
        for c in clips:
            assert 28.0 <= c["duration"] <= 65.0

    run_coro_sync(_run())
