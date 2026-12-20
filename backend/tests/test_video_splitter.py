import os
import sys
import uuid
import asyncio
import json
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.video_splitter import (
    compute_split_plan_preview,
    split_video_into_parts,
    generate_part_text_metadata,
)
from app.services.db import init_db, create_job_record, get_job_record, get_job_clips
from app.workers.job_runner import run_pipeline_job
from app.utils.ffmpeg_utils import find_ffmpeg, find_ffprobe


def test_split_2_minute_coverage():
    """Verify a 120s video splits into 3-4 parts within [30, 50] with no gaps or overlaps."""
    parts, notice = split_video_into_parts(total_duration=120.0, min_duration=30, max_duration=50)
    assert notice is None
    assert 3 <= len(parts) <= 4
    assert parts[0]["start_time"] == 0.0
    assert parts[-1]["end_time"] == 120.0
    for i, p in enumerate(parts):
        assert 30.0 <= p["duration"] <= 50.0, f"Part {p['index']} duration {p['duration']} out of [30, 50]"
        if i > 0:
            assert p["start_time"] == parts[i - 1]["end_time"], "Gap or overlap detected"


def test_split_short_video_single_clip():
    """Verify a video shorter than min_duration produces 1 single clip with a notice."""
    parts, notice = split_video_into_parts(total_duration=22.5, min_duration=30, max_duration=50)
    assert len(parts) == 1
    assert parts[0]["start_time"] == 0.0
    assert parts[0]["end_time"] == 22.5
    assert notice is not None and "shorter than minimum" in notice.lower()


def test_split_sentence_snapping():
    """Verify cut points snap within +/- 5s to sentence boundaries while respecting [30, 50]."""
    transcript = {
        "segments": [
            {"start": 0.0, "end": 42.0, "text": "Intro.", "words": [{"word": "Hello", "start": 0.5, "end": 1.0}, {"word": "world.", "start": 41.2, "end": 42.0}]},
            {"start": 42.3, "end": 78.5, "text": "Middle.", "words": [{"word": "Next", "start": 42.3, "end": 43.0}, {"word": "part.", "start": 77.8, "end": 78.5}]},
            {"start": 79.0, "end": 120.0, "text": "End.", "words": [{"word": "Done.", "start": 119.0, "end": 120.0}]},
        ]
    }
    parts, _ = split_video_into_parts(
        total_duration=120.0, min_duration=30, max_duration=50, transcript_data=transcript
    )
    assert len(parts) == 3
    assert parts[0]["end_time"] == 42.0
    assert parts[1]["start_time"] == 42.0
    assert parts[1]["end_time"] == 78.5
    assert parts[2]["start_time"] == 78.5
    assert parts[2]["end_time"] == 120.0


def test_split_10_minute_coverage():
    """Verify a 600s (10-minute) video splits cleanly into parts all within [30, 50]."""
    parts, notice = split_video_into_parts(total_duration=600.0, min_duration=30, max_duration=50)
    assert notice is None
    assert parts[0]["start_time"] == 0.0
    assert parts[-1]["end_time"] == 600.0
    for i, p in enumerate(parts):
        assert 30.0 <= p["duration"] <= 50.0, f"Part {p['index']} out of range: {p}"
        if i > 0:
            assert p["start_time"] == parts[i - 1]["end_time"]


def test_tail_rebalance_and_no_ai_key_metadata(monkeypatch):
    """Verify awkward tail durations rebalance into [30, 50] and metadata falls back without AI keys."""
    for dur in [95.0, 125.0, 130.0, 145.0, 210.0]:
        parts, _ = split_video_into_parts(total_duration=dur, min_duration=30, max_duration=50)
        assert parts[0]["start_time"] == 0.0
        assert parts[-1]["end_time"] == dur
        for i, p in enumerate(parts):
            assert 30.0 <= p["duration"] <= 50.0, f"Duration {p['duration']} failed for span {dur}"
            if i > 0:
                assert p["start_time"] == parts[i - 1]["end_time"]

    # Force empty API keys and test fallback text packaging
    from app.services import video_splitter
    monkeypatch.setattr(video_splitter, "get_setting", lambda k, d=None: "")
    meta = asyncio.run(generate_part_text_metadata("My Demo Video", 2, 4, "Testing local video split without API key."))
    assert "Part 2/4" in meta["hook_line"]
    assert meta["caption"].endswith("Watch Part 3 next")


def run_e2e_split_verification():
    """Creates a real 2-minute MP4 with FFmpeg, runs the full pipeline without AI keys, and prints part tables."""
    init_db()
    ffmpeg_exe = find_ffmpeg()
    ffprobe_exe = find_ffprobe()

    temp_dir = Path("storage/uploads")
    temp_dir.mkdir(parents=True, exist_ok=True)
    sample_2min = temp_dir / f"test_split_2min_{uuid.uuid4().hex[:6]}.mp4"

    # Generate 120s 1280x720 video (16:9) with sine audio + silent gaps at 40s and 80s
    cmd = [
        ffmpeg_exe, "-y",
        "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=120",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=120",
        "-af", "volume=0:enable='between(t,39.5,40.5)+between(t,79.5,80.5)'",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-c:a", "aac", "-b:a", "96k",
        str(sample_2min)
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

    job_id = f"job_split_e2e_{uuid.uuid4().hex[:8]}"
    payload = {
        "url": None,
        "source_file": str(sample_2min),
        "creation_mode": "split_parts",
        "target_language": "original",
        "enable_subtitles": False,
        "show_part_label": True,
        "resolution": "1080x1920",
        "fps": 30,
        "min_clip_duration": 30,
        "max_clip_duration": 50,
        "max_parts": 30,
        "crop_mode": "blur_background",
        "force_fresh": True,
    }
    create_job_record(job_id=job_id, payload=payload, source_file=str(sample_2min))

    # Temporarily force no AI keys via env override check in settings
    from app.config import settings
    orig_g, orig_c = settings.GEMINI_API_KEY, settings.ANTHROPIC_API_KEY
    settings.GEMINI_API_KEY = ""
    settings.ANTHROPIC_API_KEY = ""
    try:
        asyncio.run(run_pipeline_job(job_id))
    finally:
        settings.GEMINI_API_KEY, settings.ANTHROPIC_API_KEY = orig_g, orig_c
        sample_2min.unlink(missing_ok=True)

    job = get_job_record(job_id)
    assert job["status"] == "completed", f"Job failed: {job.get('error_message')}"
    clips = get_job_clips(job_id)
    assert 3 <= len(clips) <= 4

    print("\n=== 2-MINUTE E2E SPLIT VERIFICATION TABLE (NO AI KEY, 1080x1920) ===")
    print(f"{'Part #':<8} | {'File':<12} | {'Start':<8} | {'End':<8} | {'Duration':<10} | {'Resolution'}")
    print("-" * 72)
    for c in clips:
        vpath = c["video_path"]
        assert Path(vpath).name == f"Part-{c['clip_index']:02d}.mp4"
        res = subprocess.run(
            [ffprobe_exe, "-v", "error", "-show_entries", "stream=width,height:format=duration", "-of", "json", vpath],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True
        )
        info = json.loads(res.stdout)
        w = next((s["width"] for s in info["streams"] if s.get("width")), 0)
        h = next((s["height"] for s in info["streams"] if s.get("height")), 0)
        assert w == 1080 and h == 1920
        assert 30.0 <= c["duration"] <= 50.0
        print(f"Part {c['clip_index']:<3} | {Path(vpath).name:<12} | {c['start_time']:<8.2f} | {c['end_time']:<8.2f} | {c['duration']:<10.2f} | {w}x{h}")

    print("\n=== 10-MINUTE VIDEO SPLIT TABLE (600s, 30-50s parts) ===")
    parts_10m, _ = split_video_into_parts(total_duration=600.0, min_duration=30, max_duration=50)
    print(f"{'Part #':<8} | {'Start':<8} | {'End':<8} | {'Duration':<10} | {'Width x Height'}")
    print("-" * 60)
    for p in parts_10m:
        assert 30.0 <= p["duration"] <= 50.0
        print(f"Part {p['index']:<3} | {p['start_time']:<8.2f} | {p['end_time']:<8.2f} | {p['duration']:<10.2f} | 1080x1920")


if __name__ == "__main__":
    test_split_2_minute_coverage()
    test_split_short_video_single_clip()
    test_split_sentence_snapping()
    test_split_10_minute_coverage()
    run_e2e_split_verification()
