import os
import uuid
import logging
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional
from app.config import settings
from app.services.db import get_setting
from app.utils.ffmpeg_utils import extract_audio_for_transcription

logger = logging.getLogger(__name__)

_WHISPER_MODEL = None

def get_whisper_model(model_size: str = "base"):
    """Lazy-load the faster-whisper WhisperModel."""
    global _WHISPER_MODEL
    if _WHISPER_MODEL is None:
        try:
            from faster_whisper import WhisperModel
            import torch
            device = "cuda" if torch.cuda.is_available() else "cpu"
            compute_type = "float16" if device == "cuda" else "int8"
            logger.info(f"Loading faster-whisper model '{model_size}' on {device} ({compute_type})...")
            _WHISPER_MODEL = WhisperModel(model_size, device=device, compute_type=compute_type)
        except Exception as e:
            logger.warning(f"Could not load faster-whisper model directly: {e}. Falling back to CPU tiny.")
            try:
                from faster_whisper import WhisperModel
                _WHISPER_MODEL = WhisperModel("tiny", device="cpu", compute_type="int8")
            except Exception as e2:
                logger.error(f"WhisperModel loading failed completely: {e2}")
                _WHISPER_MODEL = None
    return _WHISPER_MODEL

def transcribe_video(
    video_path: str,
    model_size: str = "base",
    language_override: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Transcribe video audio with word-level timestamps and multi-chunk majority language detection.
    """
    from app.services.subtitle_script import detect_audio_language_majority

    temp_wav = settings.STORAGE_DIR / f"temp_{uuid.uuid4().hex[:8]}.wav"
    try:
        ok = extract_audio_for_transcription(video_path, str(temp_wav))
        if not ok or not temp_wav.exists():
            raise RuntimeError("Failed to extract audio track from video.")

        model = get_whisper_model(model_size)
        if model is None:
            gemini_key = get_setting("gemini_api_key", settings.GEMINI_API_KEY)
            if gemini_key:
                logger.info("Attempting audio transcription via Gemini API...")
                try:
                    gemini_transcript = _transcribe_with_gemini(str(temp_wav), gemini_key)
                    if gemini_transcript:
                        return gemini_transcript
                except Exception as e:
                    logger.warning(f"Gemini transcription failed: {e}")
            raise RuntimeError(
                "Whisper transcription engine is unavailable. Please verify faster-whisper installation or configure a Gemini API key in Settings."
            )

        lang_vote_meta = {}
        if language_override and language_override.strip().lower() not in ("", "auto", "original"):
            chosen_lang = language_override.strip().lower()
            lang_prob = 1.0
            logger.info(f"Using manual spoken language override: {chosen_lang}")
        else:
            chosen_lang, lang_prob, lang_vote_meta = detect_audio_language_majority(model, str(temp_wav))

        segments_iter, info = model.transcribe(
            str(temp_wav),
            language=chosen_lang if chosen_lang else None,
            beam_size=5,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500)
        )

        detected_lang = chosen_lang or info.language
        if not lang_prob:
            lang_prob = info.language_probability
        logger.info(f"Transcribed with language: {detected_lang} (confidence: {lang_prob:.2f})")

        formatted_segments = []
        full_text_parts = []
        seg_id = 0

        for segment in segments_iter:
            words_list = []
            if segment.words:
                for w in segment.words:
                    words_list.append({
                        "word": w.word.strip(),
                        "start": round(w.start, 2),
                        "end": round(w.end, 2)
                    })
            else:
                # If word timestamps were not generated for this segment, estimate them
                text_words = segment.text.strip().split()
                if text_words:
                    seg_dur = segment.end - segment.start
                    w_dur = seg_dur / len(text_words)
                    for i, tw in enumerate(text_words):
                        words_list.append({
                            "word": tw,
                            "start": round(segment.start + i * w_dur, 2),
                            "end": round(segment.start + (i + 1) * w_dur, 2)
                        })

            clean_text = segment.text.strip()
            full_text_parts.append(clean_text)
            formatted_segments.append({
                "id": seg_id,
                "start": round(segment.start, 2),
                "end": round(segment.end, 2),
                "text": clean_text,
                "words": words_list
            })
            seg_id += 1

        return {
            "language": detected_lang,
            "language_probability": round(lang_prob, 3),
            "language_vote": lang_vote_meta,
            "duration": round(info.duration, 2),
            "full_text": " ".join(full_text_parts),
            "segments": formatted_segments
        }

    finally:
        if temp_wav.exists():
            temp_wav.unlink(missing_ok=True)

def _transcribe_with_gemini(audio_path: str, api_key: str) -> Optional[Dict[str, Any]]:
    """Transcribe audio using Gemini 1.5/2.5 Flash if available."""
    import base64
    import httpx
    try:
        with open(audio_path, "rb") as f:
            audio_b64 = base64.b64encode(f.read()).decode("utf-8")

        prompt = (
            "Transcribe this audio file accurately. Output strict JSON with: "
            "{\"language\": \"en\", \"duration\": float, \"full_text\": \"...\", "
            "\"segments\": [{\"id\": 0, \"start\": float, \"end\": float, \"text\": \"...\", "
            "\"words\": [{\"word\": \"...\", \"start\": float, \"end\": float}]}]}"
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={api_key}"
        body = {
            "contents": [{
                "parts": [
                    {"inline_data": {"mime_type": "audio/wav", "data": audio_b64}},
                    {"text": prompt}
                ]
            }],
            "generationConfig": {"responseMimeType": "application/json"}
        }
        res = httpx.post(url, json=body, timeout=45.0)
        if res.status_code == 200:
            data = res.json()
            parts = data.get("candidates", [])[0].get("content", {}).get("parts", [])
            if parts:
                import json
                return json.loads(parts[0].get("text", "{}"))
    except Exception as e:
        logger.warning(f"Gemini audio transcription error: {e}")
    return None
