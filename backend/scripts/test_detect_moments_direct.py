import asyncio
import sys
import json
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.services.moment_detector import detect_viral_moments
from scripts.verify_5min_e2e_real_pipeline import make_speech_segments

async def main():
    segments = make_speech_segments()
    transcript_data = {
        "duration": 300.0,
        "language": "en",
        "language_probability": 0.99,
        "full_text": " ".join(s["text"] for s in segments),
        "segments": segments
    }
    try:
        moments, meta = await detect_viral_moments(
            transcript_data=transcript_data,
            min_duration=30,
            max_duration=60,
            num_clips=3,
            enable_external_ai=False
        )
        print(f"Moments extracted: {len(moments)}")
        for m in moments:
            print(f"Moment: start={m['start_time']}, end={m['end_time']}, dur={m['duration']}, hook={m['hook_line']}")
        print("Meta:", meta.get("ai_call_debug"))
    except Exception as e:
        print("DETECT ERROR:", type(e).__name__, str(e))

if __name__ == "__main__":
    asyncio.run(main())
