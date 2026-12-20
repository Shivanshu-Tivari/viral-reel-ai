import json
import logging
import math
import os
import re
import unicodedata
import wave
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import hashlib

from app.config import settings
from app.services.db import get_setting

logger = logging.getLogger(__name__)

SUBTITLE_SCRIPT_OPTIONS = ("auto", "hinglish", "english", "original", "off")

LANGUAGE_LABELS = {
    "en": "English",
    "hi": "Hindi",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "pt": "Portuguese",
    "it": "Italian",
    "ja": "Japanese",
    "ko": "Korean",
    "zh": "Chinese",
    "ar": "Arabic",
    "ru": "Russian",
    "ur": "Urdu",
    "bn": "Bengali",
    "ta": "Tamil",
    "te": "Telugu",
    "mr": "Marathi",
    "pa": "Punjabi",
}


def normalize_language_code(lang: Optional[str]) -> str:
    """Normalize tags like 'hi-orig', 'hi-IN', 'en-US' to base ISO-639-1 code ('hi', 'en')."""
    raw = (lang or "").strip().lower()
    if not raw:
        return "en"
    for suffix in ("-orig", "_orig"):
        if raw.endswith(suffix):
            raw = raw[: -len(suffix)]
    if "-" in raw:
        raw = raw.split("-", 1)[0]
    if "_" in raw:
        raw = raw.split("_", 1)[0]
    iso3_map = {"hin": "hi", "eng": "en", "spa": "es", "fra": "fr", "deu": "de", "ger": "de"}
    return iso3_map.get(raw, raw or "en")


def contains_devanagari(text: str) -> bool:
    """Return True if text contains any Devanagari Unicode characters."""
    if not text:
        return False
    return bool(re.search(r"[\u0900-\u097F]", text))


def sanitize_hinglish_word(word: str) -> str:
    """
    Sanitize a Hinglish subtitle word:
    - NFKD normalize and remove all combining diacritic marks (e.g. i, t, s macrons/dots)
    - Lowercase
    - Strip digits inside/around words and keep only ASCII letters, apostrophes, and hyphens ([a-z'-])
    """
    if not word:
        return ""
    norm = unicodedata.normalize("NFKD", str(word))
    ascii_folded = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn" and ord(ch) < 128)
    lowered = ascii_folded.lower()
    cleaned = re.sub(r"[^a-z'\-]", "", lowered)
    cleaned = cleaned.strip("'-")
    return cleaned


def sanitize_hinglish_caption_text(text: str) -> str:
    """
    Sanitize Hinglish caption/title text: remove combining diacritics, strip digits inside words
    (e.g. 'ghar3i' -> 'ghari'), and keep clean readable punctuation without Devanagari or symbols.
    Preserves standalone numbers only when not fused inside letters, and preserves 'Part X/N' markers
    which are re-applied cleanly by the caller.
    """
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", str(text))
    ascii_folded = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn" and ord(ch) < 128)
    tokens: List[str] = []
    for tok in ascii_folded.split():
        # Preserve explicit Part X/N marker tokens verbatim
        if re.fullmatch(r"\(?\d+/\d+\)?\.?", tok):
            tokens.append(tok)
            continue
        # Strip digits embedded inside alphabetic words (e.g. ghar3i, sh2ona)
        cleaned = re.sub(r"(?<=[A-Za-z])\d+|\d+(?=[A-Za-z])", "", tok)
        cleaned = re.sub(r"[^A-Za-z0-9'\-.,!?():/]", "", cleaned)
        if cleaned:
            tokens.append(cleaned)
    return " ".join(tokens).strip()


def resolve_subtitle_script_mode(
    subtitle_script: str = "auto",
    detected_language: str = "en",
    target_language: str = "original",
) -> str:
    """
    Resolve effective subtitle script mode ('english', 'hinglish', 'original', 'off', or target code):
    - 'auto': English audio -> 'english'; Hindi audio -> 'hinglish'; other -> 'original' (or target_language if chosen).
    """
    script = (subtitle_script or "auto").strip().lower()
    if script == "off":
        return "off"
    if script in ("hinglish", "english", "original"):
        return script

    # Auto mode
    tgt = (target_language or "original").strip().lower()
    if tgt not in ("original", "auto", ""):
        if tgt == "en":
            return "english"
        return tgt

    lang = normalize_language_code(detected_language)
    if lang.startswith("hi"):
        return "hinglish"
    if lang.startswith("en"):
        return "english"
    return "original"


def detect_audio_language_majority(model: Any, wav_path: str) -> Tuple[str, float, Dict[str, Any]]:
    """
    Detect spoken language using Whisper across 3 to 5 chunks spaced across the audio,
    taking the probability-weighted majority vote rather than relying only on the first 30s.
    """
    try:
        from faster_whisper.audio import decode_audio
        audio_arr = decode_audio(wav_path, sampling_rate=16000)
        total_samples = len(audio_arr)
        sample_rate = 16000
        total_dur = total_samples / float(sample_rate)

        if total_samples < sample_rate * 2:
            lang, prob, _ = model.detect_language(audio_arr, vad_filter=True)
            return lang, float(prob), {"chunks_checked": 1, "votes": {lang: round(float(prob), 3)}}

        chunk_len = 20 * sample_rate  # 20s per chunk
        if total_dur <= 45.0:
            # 3 overlapping/spaced chunks for short audio
            fracs = [0.05, 0.35, 0.65]
        else:
            # 5 spaced chunks across long audio
            fracs = [0.08, 0.28, 0.50, 0.70, 0.88]

        votes: Dict[str, float] = defaultdict(float)
        counts: Dict[str, int] = defaultdict(int)
        chunk_details: List[Dict[str, Any]] = []

        for idx, frac in enumerate(fracs):
            start_s = int(max(0, min(total_samples - sample_rate * 3, frac * total_samples)))
            end_s = min(total_samples, start_s + chunk_len)
            chunk = audio_arr[start_s:end_s]
            if len(chunk) < sample_rate * 2:
                continue
            try:
                lang, prob, _ = model.detect_language(chunk, vad_filter=True)
                p = float(prob or 0.0)
                if lang and p > 0.05:
                    votes[lang] += p
                    counts[lang] += 1
                    chunk_details.append({
                        "chunk": idx + 1,
                        "offset_sec": round(start_s / sample_rate, 1),
                        "language": lang,
                        "probability": round(p, 3),
                    })
            except Exception as chunk_err:
                logger.debug(f"Language chunk {idx + 1} skipped: {chunk_err}")

        if votes:
            # Weighted majority vote (count + cumulative confidence)
            winner = max(votes.keys(), key=lambda l: (counts[l], votes[l]))
            avg_prob = votes[winner] / max(1, counts[winner])
            logger.info(
                f"Multi-chunk language vote ({len(chunk_details)} chunks): winner='{winner}' "
                f"(avg prob={avg_prob:.2f}, counts={dict(counts)})"
            )
            return winner, round(avg_prob, 3), {
                "chunks_checked": len(chunk_details),
                "votes": dict(counts),
                "details": chunk_details,
            }
    except Exception as e:
        logger.warning(f"Multi-chunk language detection fallback triggered: {e}")

    return "en", 0.0, {"chunks_checked": 0, "votes": {}}


def basic_hinglish_transliterate(text: str) -> str:
    """
    Offline fallback Devanagari -> natural WhatsApp-style Hinglish transliteration
    using indic-transliteration + conversational phonetic normalization.
    Preserves existing English/Latin words as-is.
    """
    if not text or not contains_devanagari(text):
        return text

    try:
        from indic_transliteration import sanscript
        from indic_transliteration.sanscript import transliterate
    except Exception:
        return text

    # Process token-by-token so English words are untouched
    out_tokens: List[str] = []
    for raw_tok in text.split():
        if not contains_devanagari(raw_tok):
            sanitized = sanitize_hinglish_word(raw_tok)
            if sanitized:
                out_tokens.append(sanitized)
            continue

        # Pre-normalize Chandra vowels & Nukta forms not handled cleanly by Harvard-Kyoto
        # e.g. ॉ (\u0949) -> ो (\u094b), ऑ (\u0911) -> ओ (\u0913), ॅ (\u0945) -> े (\u0947), ऍ (\u090d) -> ए (\u090f)
        pre_tok = (
            raw_tok
            .replace("\u0949", "\u094b")
            .replace("\u0911", "\u0913")
            .replace("\u0945", "\u0947")
            .replace("\u090d", "\u090f")
            .replace("\u093c", "")
            .replace("\u0901", "\u0902")
        )

        # Convert Devanagari token via Harvard-Kyoto then clean to natural WhatsApp Hinglish
        hk = transliterate(pre_tok, sanscript.DEVANAGARI, sanscript.HK)
        w = hk
        # Long vowels & nasalization (including Chandrabindu '~' -> 'n', 'c' -> 'ch' for conversational Hinglish)
        w = w.replace("RRi", "ri").replace("RRI", "ri").replace("lRi", "lri")
        w = w.replace("A", "a").replace("I", "i").replace("U", "u")
        w = w.replace("M", "n").replace("~", "n").replace("H", "h").replace("G", "n").replace("J", "ny")
        w = w.replace("T", "t").replace("D", "d").replace("N", "n")
        w = w.replace("z", "sh").replace("S", "sh")
        w = re.sub(r"c(?!h)", "ch", w)
        # Remove Devanagari danda punctuation into standard dot
        w = w.replace("।", ".").replace("॥", ".")
        w = w.lower()

        # Trim common trailing schwa 'a' from multi-letter Hindi stems (WhatsApp style)
        # Keep short 1-2 char tokens and natural vowel endings
        stem = w.rstrip(".,!?;:\"'")
        punct = w[len(stem):]
        common_map = {
            "yaha": "ye",
            "vaha": "wo",
            "aura": "aur",
            "hama": "hum",
            "tuma": "tum",
            "kabhii": "kabhi",
            "kabhi": "kabhi",
            "kuchha": "kuch",
            "kucha": "kuch",
            "najara": "nazar",
            "najaraa": "nazar",
            "hamala": "hamla",
            "hamalaa": "hamla",
            "kara": "kar",
            "lekara": "lekar",
            "nahin": "nahi",
            "nahiin": "nahi",
            "hain": "hai",
            "kyonki": "kyuki",
            "kyaa": "kya",
            "bata": "baat",
            "baata": "baat",
            "saba": "sab",
            "aba": "ab",
            "jaba": "jab",
            "taba": "tab",
            "kaha": "kah",
            "dekha": "dekh",
            "liya": "liya",
            "diya": "diya",
            "kiya": "kiya",
            "raha": "raha",
            "rahe": "rahe",
            "rahi": "rahi",
            "chahie": "chahiye",
        }
        if stem in common_map:
            stem = common_map[stem]
        elif len(stem) >= 5 and stem.endswith("a") and not stem.endswith(("ia", "ya", "aa", "la", "na", "ha", "ga", "ta", "da", "ka", "pa", "ba", "ma", "sa", "wa")):
            stem = stem[:-1]

        sanitized = sanitize_hinglish_word(stem)
        if sanitized:
            out_tokens.append(sanitized)

    return " ".join(out_tokens)


def _subtitle_cache_path(
    cache_key_data: str,
) -> Path:
    cache_dir = settings.STORAGE_DIR / "cache" / "subtitles"
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(("v2:" + cache_key_data).encode("utf-8")).hexdigest()[:24]
    return cache_dir / f"{digest}.json"


def _redistribute_phrase_words(
    new_words: List[str],
    start: float,
    end: float,
) -> List[Dict[str, Any]]:
    """Evenly distribute replacement words across [start, end] when counts differ."""
    if not new_words:
        return []
    dur = max(0.2, end - start)
    step = dur / len(new_words)
    out = []
    for i, w in enumerate(new_words):
        out.append({
            "word": w,
            "start": round(start + i * step, 2),
            "end": round(start + (i + 1) * step, 2),
        })
    return out


async def _ai_hinglish_words_call(orig_words: List[str], strict_ascii: bool = False) -> Optional[List[str]]:
    """
    One cheap AI call per part converting original Hindi/mixed transcript words
    into natural lowercase WhatsApp-style Hinglish while preserving English words
    and keeping the same word count and order.
    """
    gemini_key = get_setting("gemini_api_key", settings.GEMINI_API_KEY)
    claude_key = get_setting("claude_api_key", settings.ANTHROPIC_API_KEY)
    if not gemini_key and not claude_key:
        return None

    extra_rule = (
        " CRITICAL: Every single output word MUST use ONLY plain lowercase ASCII letters a-z "
        "(plus optional apostrophe/hyphen). NO digits, NO accents/macrons/diacritics, NO Devanagari."
        if strict_ascii else ""
    )
    prompt = (
        "Convert this Hindi transcript into natural Hinglish (Roman script), lowercase, "
        "WhatsApp-style spelling, plain ASCII letters a-z only (no digits or accent marks), "
        "keep English words as they are, keep the SAME number of words "
        f"and order so timestamps still match.{extra_rule} Return JSON only.\n\n"
        f"Format: {{\"words\": [\"word1\", \"word2\", ...]}} (must have {len(orig_words)} items)\n\n"
        f"Input words ({len(orig_words)}): {json.dumps(orig_words, ensure_ascii=False)}"
    )

    try:
        import httpx
        if gemini_key:
            body = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 1200},
            }
            async with httpx.AsyncClient(timeout=20.0) as client:
                for model in ["gemini-flash-lite-latest", "gemini-3-flash-preview", "gemini-flash-latest"]:
                    resp = await client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}",
                        json=body,
                    )
                    if resp.status_code == 200:
                        txt = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                        parsed = json.loads(txt)
                        if isinstance(parsed, dict) and isinstance(parsed.get("words"), list):
                            return [str(w).strip() for w in parsed["words"] if str(w).strip()]
                        if isinstance(parsed, list):
                            return [str(w).strip() for w in parsed if str(w).strip()]
        elif claude_key:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": claude_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": "claude-3-5-haiku-latest",
                        "max_tokens": 1200,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                if resp.status_code == 200:
                    txt = resp.json()["content"][0]["text"]
                    m = re.search(r"\{.*\}", txt, re.DOTALL)
                    if m:
                        parsed = json.loads(m.group(0))
                        if isinstance(parsed.get("words"), list):
                            return [str(w).strip() for w in parsed["words"] if str(w).strip()]
    except Exception as e:
        logger.warning(f"AI Hinglish conversion call failed: {e}")

    return None


async def apply_subtitle_script_rules(
    segments: List[Dict[str, Any]],
    subtitle_script: str = "auto",
    detected_language: str = "en",
    target_language: str = "original",
) -> Tuple[List[Dict[str, Any]], str, Optional[str]]:
    """
    Transform a part's subtitle segments according to the selected subtitle script rule:
    - 'off' -> empty segments
    - 'original' -> preserve original segments untouched
    - 'hinglish' -> natural Roman Hinglish (AI per-part with exact word timestamp mapping, fallback to indic-transliteration)
    - 'english' -> English (translated if source audio is non-English)
    Returns (transformed_segments, resolved_script, optional_notice).
    Never raises: falls back cleanly on any failure.
    """
    resolved = resolve_subtitle_script_mode(subtitle_script, detected_language, target_language)
    if resolved == "off" or not segments:
        return ([] if resolved == "off" else segments), resolved, None

    if resolved == "original":
        return segments, resolved, None

    # Check per-part disk cache so re-renders are instant
    cache_payload = json.dumps({
        "segments": segments,
        "resolved": resolved,
        "detected": detected_language,
        "target": target_language,
    }, ensure_ascii=False, sort_keys=True)
    cache_file = _subtitle_cache_path(cache_payload)
    if cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and isinstance(cached.get("segments"), list):
                return cached["segments"], resolved, cached.get("notice")
        except Exception:
            pass

    notice: Optional[str] = None
    out_segments = segments

    if resolved == "hinglish":
        try:
            # Gather flat list of original words with timestamps
            flat_word_refs: List[Tuple[int, int, Dict[str, Any]]] = []
            orig_words: List[str] = []
            for s_idx, seg in enumerate(segments):
                words = seg.get("words") or []
                if words:
                    for w_idx, w in enumerate(words):
                        flat_word_refs.append((s_idx, w_idx, w))
                        orig_words.append(str(w.get("word", "")).strip())
                else:
                    txt_words = str(seg.get("text", "")).strip().split()
                    s_s = float(seg.get("start", 0.0))
                    s_e = float(seg.get("end", s_s + 1.0))
                    step = max(0.05, (s_e - s_s) / max(1, len(txt_words)))
                    for w_idx, tw in enumerate(txt_words):
                        w_obj = {"word": tw, "start": round(s_s + w_idx * step, 2), "end": round(s_s + (w_idx + 1) * step, 2)}
                        flat_word_refs.append((s_idx, w_idx, w_obj))
                        orig_words.append(tw)

            if orig_words:
                def _needs_retry_chars(words_list: List[str]) -> bool:
                    for tok in words_list:
                        if re.search(r"[^a-zA-Z'\-]", str(tok or "").strip()):
                            return True
                    return False

                needs_conversion = any(contains_devanagari(w) for w in orig_words) or normalize_language_code(detected_language).startswith("hi") or _needs_retry_chars(orig_words)
                if needs_conversion:
                    ai_words = await _ai_hinglish_words_call(orig_words)
                    if ai_words and _needs_retry_chars(ai_words):
                        retry_words = await _ai_hinglish_words_call(orig_words, strict_ascii=True)
                        if retry_words:
                            ai_words = retry_words
                    if ai_words and len(ai_words) == len(orig_words):
                        # 1-to-1 timestamp preservation with strict ASCII Hinglish sanitization
                        new_segs = []
                        cursor = 0
                        for seg in segments:
                            w_count = len(seg.get("words") or str(seg.get("text", "")).strip().split())
                            mapped_words = []
                            orig_seg_words = seg.get("words") or _redistribute_phrase_words(
                                str(seg.get("text", "")).strip().split(),
                                float(seg.get("start", 0.0)),
                                float(seg.get("end", 0.0)),
                            )
                            for k in range(w_count):
                                raw_hw = ai_words[cursor + k]
                                ow = orig_seg_words[k]
                                hw = sanitize_hinglish_word(raw_hw) or sanitize_hinglish_word(basic_hinglish_transliterate(str(ow.get("word", ""))))
                                if hw:
                                    mapped_words.append({
                                        "word": hw,
                                        "start": ow["start"],
                                        "end": ow["end"],
                                    })
                            cursor += w_count
                            if mapped_words:
                                new_segs.append({
                                    "id": seg.get("id", len(new_segs)),
                                    "start": seg.get("start", 0.0),
                                    "end": seg.get("end", 0.0),
                                    "text": " ".join(mw["word"] for mw in mapped_words).strip(),
                                    "words": mapped_words,
                                })
                        out_segments = new_segs
                    elif ai_words:
                        # Word counts differed: evenly distribute replacement words across original total phrase duration
                        clean_ai = [sanitize_hinglish_word(w) or sanitize_hinglish_word(basic_hinglish_transliterate(w)) for w in ai_words]
                        clean_ai = [w for w in clean_ai if w]
                        total_s = float(segments[0].get("start", 0.0))
                        total_e = float(segments[-1].get("end", total_s + 1.0))
                        phrase_words = _redistribute_phrase_words(clean_ai, total_s, total_e)
                        chunk_n = max(1, math.ceil(len(phrase_words) / max(1, len(segments))))
                        new_segs = []
                        for idx in range(0, len(phrase_words), chunk_n):
                            sub_w = phrase_words[idx:idx + chunk_n]
                            if sub_w:
                                new_segs.append({
                                    "id": len(new_segs),
                                    "start": sub_w[0]["start"],
                                    "end": sub_w[-1]["end"],
                                    "text": " ".join(x["word"] for x in sub_w),
                                    "words": sub_w,
                                })
                        out_segments = new_segs
                    else:
                        # Offline fallback with indic-transliteration + NFKD/ASCII sanitizer
                        new_segs = []
                        for seg in segments:
                            orig_seg_words = seg.get("words") or _redistribute_phrase_words(
                                str(seg.get("text", "")).strip().split(),
                                float(seg.get("start", 0.0)),
                                float(seg.get("end", 0.0)),
                            )
                            mapped_words = []
                            for ow in orig_seg_words:
                                clean_w = sanitize_hinglish_word(basic_hinglish_transliterate(str(ow.get("word", ""))))
                                if clean_w:
                                    mapped_words.append({
                                        "word": clean_w,
                                        "start": ow["start"],
                                        "end": ow["end"],
                                    })
                            clean_line = " ".join(mw["word"] for mw in mapped_words).strip()
                            if not clean_line:
                                clean_line = " ".join(
                                    filter(None, (sanitize_hinglish_word(t) for t in basic_hinglish_transliterate(seg.get("text", "")).split()))
                                )
                            if clean_line:
                                new_segs.append({
                                    "id": seg.get("id", len(new_segs)),
                                    "start": seg.get("start", 0.0),
                                    "end": seg.get("end", 0.0),
                                    "text": clean_line,
                                    "words": mapped_words,
                                })
                        out_segments = new_segs
                        if any(contains_devanagari(w) for w in orig_words):
                            notice = "Basic Hinglish (AI unavailable)"
        except Exception as e:
            logger.warning(f"Hinglish subtitle conversion failed cleanly, falling back to plain segments: {e}")
            out_segments = segments

    elif resolved == "english" and not detected_language.startswith("en"):
        try:
            from app.services.subtitles import translate_subtitles_ai
            out_segments = await translate_subtitles_ai(segments, "en")
        except Exception as e:
            logger.warning(f"English translation fallback to original: {e}")
            out_segments = segments

    elif resolved not in ("english", "hinglish", "original", "off"):
        # Explicit target language code (e.g. 'es', 'fr', 'hi')
        try:
            from app.services.subtitles import translate_subtitles_ai
            out_segments = await translate_subtitles_ai(segments, resolved)
        except Exception as e:
            logger.warning(f"Target language '{resolved}' translation fallback: {e}")
            out_segments = segments

    # Save to disk cache
    try:
        cache_file.write_text(
            json.dumps({"segments": out_segments, "notice": notice}, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass

    return out_segments, resolved, notice


def sanitize_hashtags(raw_tags: List[str], source_title: str = "", part_text: str = "") -> List[str]:
    """
    Ensure hashtags never contain random numbers (like #1127) or junk stopwords.
    Uses clean topic words from title and part text + #Shorts #Reels.
    """
    stopwords = {
        "that", "this", "with", "from", "have", "they", "what", "when", "where",
        "about", "there", "your", "their", "just", "would", "could", "should",
        "part", "watch", "next", "video", "youtube", "official", "full", "episode",
        "hindi", "english", "live", "stream", "here", "then", "than", "them",
        "very", "some", "more", "most", "into", "only", "also", "been", "were",
    }

    cleaned: List[str] = []

    def _is_valid_tag(tag_body: str) -> bool:
        if not tag_body or len(tag_body) < 3 or len(tag_body) > 28:
            return False
        # Reject pure numbers or tags starting with digits like #1127 or #2026
        if tag_body.isdigit() or re.match(r"^\d+$", tag_body):
            return False
        # Require at least 2 alphabetic letters
        if len(re.findall(r"[A-Za-z]", tag_body)) < 3:
            return False
        if tag_body.lower() in stopwords:
            return False
        return True

    for raw in raw_tags or []:
        body = re.sub(r"[^A-Za-z0-9]", "", str(raw).lstrip("#"))
        if _is_valid_tag(body):
            candidate = f"#{body[0].upper() + body[1:]}" if body[0].islower() else f"#{body}"
            if candidate.lower() not in [c.lower() for c in cleaned]:
                cleaned.append(candidate)

    # Supplement from clean title words (prioritized over transcript to stay on-topic)
    if len(cleaned) < 4 and source_title:
        for tok in re.split(r"\s+", source_title):
            if contains_devanagari(tok):
                tok = basic_hinglish_transliterate(tok)
            body = re.sub(r"[^A-Za-z0-9]", "", tok)
            if _is_valid_tag(body):
                candidate = f"#{body.capitalize()}"
                if candidate.lower() not in [c.lower() for c in cleaned]:
                    cleaned.append(candidate)
            if len(cleaned) >= 4:
                break

    # Supplement from transcript words if still < 3 topic tags
    if len(cleaned) < 3 and part_text:
        for tok in re.split(r"\s+", part_text):
            if contains_devanagari(tok):
                tok = basic_hinglish_transliterate(tok)
            body = re.sub(r"[^A-Za-z0-9]", "", tok)
            if _is_valid_tag(body):
                candidate = f"#{body.capitalize()}"
                if candidate.lower() not in [c.lower() for c in cleaned]:
                    cleaned.append(candidate)
            if len(cleaned) >= 3:
                break

    # Cap topic tags at 3 so #Shorts and #Reels are always preserved within 5 tags
    topic_tags = [t for t in cleaned if t.lower() not in ("#shorts", "#reels")][:3]
    for base_tag in ("#Shorts", "#Reels"):
        topic_tags.append(base_tag)

    return topic_tags[:5]


async def format_part_metadata_for_script(
    base_meta: Dict[str, Any],
    source_title: str,
    part_idx: int,
    total_parts: int,
    part_text: str,
    resolved_script: str,
) -> Dict[str, Any]:
    """
    Ensures title, caption, and hashtags match the chosen script:
    - Hinglish script -> Hinglish title/caption (NO Devanagari), keeping 'Part X/N' and 'Watch Part Y next' in English.
    - English script -> English.
    - Original script -> original script allowed.
    - Strictly filters hashtags with sanitize_hashtags (no random numbers like #1127).
    """
    title = str(base_meta.get("hook_line") or f"{source_title} — Part {part_idx}/{total_parts}").strip()
    caption = str(base_meta.get("caption") or "").strip()
    tags = sanitize_hashtags(base_meta.get("hashtags", []), source_title=source_title, part_text=part_text)

    if resolved_script == "hinglish":
        # Ensure zero Devanagari leaks into title or caption
        if contains_devanagari(title):
            title = basic_hinglish_transliterate(title)
        if contains_devanagari(caption):
            caption = basic_hinglish_transliterate(caption)
        # Try optional cheap AI polish to natural Hinglish if Devanagari was originally present
        gemini_key = get_setting("gemini_api_key", settings.GEMINI_API_KEY)
        if gemini_key and (contains_devanagari(part_text) or contains_devanagari(source_title)):
            try:
                import httpx
                next_hint = f"Watch Part {part_idx + 1} next" if part_idx < total_parts else f"Part {part_idx}/{total_parts} finale"
                prompt = (
                    f"Write a short Hinglish (Hindi written in English Roman script, WhatsApp style) title & caption for Part {part_idx}/{total_parts}.\n"
                    f"Rules:\n"
                    f"- Keep 'Part {part_idx}/{total_parts}' in title and end caption with '{next_hint}' in English.\n"
                    f"- NO Devanagari characters anywhere.\n"
                    f"- Keep English words as normal English.\n"
                    f"- Return JSON: {{\"title\": \"...\", \"caption\": \"...\", \"hashtags\": [\"#Topic1\", \"#Topic2\"]}}\n\n"
                    f"Video title: {source_title}\nTranscript: {part_text[:1200]}"
                )
                body = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 300},
                }
                async with httpx.AsyncClient(timeout=15.0) as client:
                    for model in ["gemini-flash-lite-latest", "gemini-3-flash-preview"]:
                        resp = await client.post(
                            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}",
                            json=body,
                        )
                        if resp.status_code == 200:
                            parsed = json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
                            if isinstance(parsed, dict):
                                t = str(parsed.get("title") or "").strip()
                                c = str(parsed.get("caption") or "").strip()
                                if t and not contains_devanagari(t):
                                    title = t if f"Part {part_idx}/{total_parts}" in t else f"{t} — Part {part_idx}/{total_parts}"
                                if c and not contains_devanagari(c):
                                    caption = c if (part_idx >= total_parts or f"watch part {part_idx + 1} next" in c.lower()) else f"{c.rstrip('.')} — Watch Part {part_idx + 1} next"
                                if isinstance(parsed.get("hashtags"), list):
                                    tags = sanitize_hashtags(parsed["hashtags"], source_title=source_title, part_text=part_text)
                            break
            except Exception as e:
                logger.debug(f"Hinglish metadata AI polish skipped: {e}")

        title = sanitize_hinglish_caption_text(title) or f"Clip Part {part_idx}/{total_parts}"
        caption = sanitize_hinglish_caption_text(caption) or ""

    # Final English marker enforcement on Part X/N & Watch Part Y next
    part_tag = f"Part {part_idx}/{total_parts}"
    if part_tag.lower() not in title.lower():
        title = f"{title} — {part_tag}"
    if part_idx < total_parts:
        next_phrase = f"Watch Part {part_idx + 1} next"
        if next_phrase.lower() not in caption.lower():
            caption = f"{caption.rstrip('. ')} ({part_tag}). {next_phrase}".strip()

    return {
        "hook_line": title,
        "title_variations": {
            "curiosity": title,
            "shock": title,
            "question": title,
        },
        "caption": caption,
        "hashtags": tags,
    }
