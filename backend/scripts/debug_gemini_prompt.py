import asyncio
import sys
import json
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.config import settings
from app.services.moment_detector import MOMENT_EXTRACTION_PROMPT, _parse_and_repair_json
from scripts.verify_5min_e2e_real_pipeline import make_speech_segments
import httpx

async def main():
    segments = make_speech_segments()
    formatted_windows_text = "\n---\n".join(
        f"[Window {i+1}: {s['start']:.1f}s to {s['end']:.1f}s]\n{s['text']}"
        for i, s in enumerate(segments)
    )
    prompt = MOMENT_EXTRACTION_PROMPT.format(
        target_count=3,
        candidate_count=5,
        min_duration=30,
        max_duration=60,
        trend_context="Trending educational and motivational shorts with high retention.",
        transcript_text=formatted_windows_text
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-lite-latest:generateContent?key={settings.GEMINI_API_KEY}"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 4096}
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        res = await client.post(url, json=body)
        print("Status:", res.status_code)
        if res.status_code == 200:
            data = res.json()
            candidates = data.get("candidates", [])
            print("Candidates count:", len(candidates))
            parts = candidates[0].get("content", {}).get("parts", [])
            raw_text = parts[0].get("text", "")
            print("Raw text:\n", raw_text)
            parsed = _parse_and_repair_json(raw_text)
            print("Parsed count:", len(parsed) if parsed else None)
        else:
            print("Error text:", res.text)

if __name__ == "__main__":
    asyncio.run(main())
