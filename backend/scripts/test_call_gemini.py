import asyncio
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.config import settings
from app.services.moment_detector import _call_gemini

async def main():
    p = 'Extract 1 moment in JSON array format: [{"start_time": 15.0, "end_time": 48.0, "virality_score": 90, "hook_line": "The secret to focus", "caption": "Morning routine", "hashtags": ["#focus"]}]'
    res, model, toks, err = await _call_gemini(settings.GEMINI_API_KEY, p)
    print(f"Parsed: {res}")
    print(f"Model: {model}")
    print(f"Tokens: {toks}")
    print(f"Error: {err}")

if __name__ == "__main__":
    asyncio.run(main())
