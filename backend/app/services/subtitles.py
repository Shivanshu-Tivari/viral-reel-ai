import json
import logging
import re
from pathlib import Path
from typing import List, Dict, Any, Optional
from app.config import settings
from app.services.db import get_setting

logger = logging.getLogger(__name__)

SUPPORTED_LANGUAGES = {
    "original": "Keep Original Language",
    "en": "English",
    "es": "Spanish (Español)",
    "fr": "French (Français)",
    "de": "German (Deutsch)",
    "it": "Italian (Italiano)",
    "pt": "Portuguese (Português)",
    "hi": "Hindi (हिन्दी)",
    "ja": "Japanese (日本語)",
    "ko": "Korean (한국어)",
    "zh": "Chinese Simplified (简体中文)",
    "zh-TW": "Chinese Traditional (繁體中文)",
    "ar": "Arabic (العربية)",
    "ru": "Russian (Русский)",
    "id": "Indonesian (Bahasa Indonesia)",
    "tr": "Turkish (Türkçe)",
    "nl": "Dutch (Nederlands)",
    "pl": "Polish (Polski)",
    "sv": "Swedish (Svenska)",
    "vi": "Vietnamese (Tiếng Việt)",
    "th": "Thai (ไทย)",
    "el": "Greek (Ελληνικά)",
    "he": "Hebrew (עברית)",
    "da": "Danish (Dansk)",
    "fi": "Finnish (Suomi)",
    "no": "Norwegian (Norsk)",
    "cs": "Czech (Čeština)",
    "hu": "Hungarian (Magyar)",
    "ro": "Romanian (Română)",
    "uk": "Ukrainian (Українська)",
    "bn": "Bengali (বাংলা)",
    "ur": "Urdu (اردو)",
    "ms": "Malay (Bahasa Melayu)",
    "fa": "Persian (فارسی)",
    "tl": "Filipino (Tagalog)",
    "sw": "Swahili (Kiswahili)",
    "ta": "Tamil (தமிழ்)",
    "te": "Telugu (తెలుగు)",
    "mr": "Marathi (मराठी)",
    "gu": "Gujarati (ગુજરાતી)",
    "kn": "Kannada (ಕನ್ನಡ)",
    "ml": "Malayalam (മലയാളം)",
    "pa": "Punjabi (ਪੰਜਾਬੀ)",
    "sr": "Serbian (Српски)",
    "hr": "Croatian (Hrvatski)",
    "sk": "Slovak (Slovenčina)",
    "bg": "Bulgarian (Български)",
    "lt": "Lithuanian (Lietuvių)",
    "lv": "Latvian (Latviešu)",
    "et": "Estonian (Eesti)",
    "sl": "Slovenian (Slovenščina)"
}

DEFAULT_STYLE = {
    "font_name": "Montserrat",
    "font_size": 98,
    "primary_color": "&H00FFFFFF",    # White (ASS format: &HAABBGGRR)
    "highlight_color": "&H003AD4FF",  # Gold / Accent Yellow-Orange
    "outline_color": "&H00000000",    # Black outline
    "outline_width": 7,
    "shadow_width": 3.0,
    "alignment": 2,                   # 2 = Bottom-Center, 5 = Middle-Center
    "margin_v": 288,                  # 15% safe margin from bottom on 1080x1920 (prevents TikTok/Reels UI cutoff)
}

def format_ass_time(seconds: float) -> str:
    """Format seconds into ASS timestamp format: H:MM:SS.cs"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

def _seg_get(obj: Any, key: str, default: Any = None) -> Any:
    """Safely read a field from either a dict or a Pydantic model (e.g. SubtitleSegment)."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


async def translate_subtitles_ai(
    segments: List[Any],
    target_language: str
) -> List[Dict[str, Any]]:
    """
    Translate subtitle segments into target language using Gemini or Claude.
    Maintains approximate word-level timestamp distribution.
    """
    if target_language in ("original", "auto", ""):
        return [
            seg.model_dump() if hasattr(seg, "model_dump") else dict(seg)
            for seg in (segments or [])
        ]

    target_lang_name = SUPPORTED_LANGUAGES.get(target_language, target_language)
    texts_to_translate = [str(_seg_get(s, "text", "")) for s in (segments or [])]
    
    prompt = f"""
Translate the following video caption segments into {target_lang_name}.
Preserve natural spoken cadence and punchy short-form style.
Return strictly a JSON array of strings matching the length of the input array.

Input sentences:
{json.dumps(texts_to_translate, ensure_ascii=False)}
"""
    translated_texts = None
    gemini_key = get_setting("gemini_api_key", settings.GEMINI_API_KEY)
    if gemini_key:
        try:
            import httpx
            candidate_models = ["gemini-flash-lite-latest", "gemini-3-flash-preview", "gemini-flash-latest"]
            body = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"}
            }
            async with httpx.AsyncClient(timeout=30.0) as client:
                for model in candidate_models:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
                    res = await client.post(url, json=body, headers={"Content-Type": "application/json"})
                    if res.status_code == 200:
                        parts = res.json().get("candidates", [])[0].get("content", {}).get("parts", [])
                        if parts:
                            translated_texts = json.loads(parts[0].get("text", "[]"))
                            break
        except Exception as e:
            logger.error(f"Gemini translation failed: {e}")

    if not translated_texts:
        claude_key = get_setting("claude_api_key", settings.ANTHROPIC_API_KEY)
        if claude_key:
            try:
                import anthropic
                client = anthropic.AsyncAnthropic(api_key=claude_key)
                msg = await client.messages.create(
                    model="claude-3-5-sonnet-20241022",
                    max_tokens=2000,
                    messages=[{"role": "user", "content": prompt}]
                )
                m = re.search(r'\[[\s\S]*\]', msg.content[0].text)
                if m:
                    translated_texts = json.loads(m.group(0))
            except Exception as e:
                logger.error(f"Claude translation failed: {e}")

    # Fallback: if no translation API succeeded, keep original
    if not translated_texts or len(translated_texts) != len(segments):
        logger.info(f"Using original language subtitle text (translation API not configured).")
        return segments

    # Distribute timestamps across new words
    new_segments = []
    for i, seg in enumerate(segments):
        t_text = str(translated_texts[i]).strip()
        words = t_text.split()
        s_start = float(_seg_get(seg, "start", 0.0))
        s_end = float(_seg_get(seg, "end", s_start + 1.0))
        dur = max(0.2, s_end - s_start)
        w_dur = dur / max(1, len(words))

        w_objs = []
        for w_idx, w in enumerate(words):
            w_objs.append({
                "word": w,
                "start": round(s_start + w_idx * w_dur, 2),
                "end": round(s_start + (w_idx + 1) * w_dur, 2)
            })

        new_segments.append({
            "id": _seg_get(seg, "id", i),
            "start": s_start,
            "end": s_end,
            "text": t_text,
            "words": w_objs
        })

    return new_segments


def _resolve_position_geometry(
    subtitle_position: str,
    video_width: int,
    video_height: int,
    alignment_override: Optional[int] = None,
    margin_v_override: Optional[int] = None,
) -> tuple:
    """
    Compute (alignment, margin_lr, margin_v) for libass based on position option:
    - 'bottom' (default): bottom edge ~15% above frame bottom (safe from Reels/Shorts UI), 8% side margins
    - 'below_video': lower blurred area (~9% above frame bottom, clear of centered 16:9 video)
    - 'middle': centered vertically
    - 'top': safe zone below top badge (~14% from top)
    """
    margin_lr = max(60, int(round(video_width * 0.08)))
    pos = (subtitle_position or "bottom").strip().lower()
    if pos == "below_video":
        alignment = 2
        margin_v = max(140, int(round(video_height * 0.095)))
    elif pos == "middle":
        alignment = 5
        margin_v = 0
    elif pos == "top":
        alignment = 8
        margin_v = max(int(round(video_height * 0.14)), int(round(video_height * 0.075)) + 95)
    else:
        alignment = 2
        margin_v = max(int(round(video_height * 0.15)), int(margin_v_override or 288))

    if alignment_override is not None and subtitle_position in ("bottom", "", None):
        alignment = int(alignment_override)
    return alignment, margin_lr, margin_v


def _build_non_overlapping_blocks(segments: List[Any]) -> List[List[Dict[str, Any]]]:
    """
    Normalize input segments (supporting overlapping YouTube auto-captions and missing word lists)
    into strictly sequential, non-overlapping caption blocks of 3 to 6 words each.
    Guarantees block_i.end <= block_{i+1}.start so libass never stacks multiple blocks at once.
    """
    if not segments:
        return []

    raw_segs: List[Dict[str, Any]] = []
    for s in segments:
        s_start = max(0.0, float(_seg_get(s, "start", 0.0) or 0.0))
        s_end = max(s_start + 0.15, float(_seg_get(s, "end", s_start + 1.0) or (s_start + 1.0)))
        s_text = str(_seg_get(s, "text", "") or "").strip()
        s_words_raw = _seg_get(s, "words", None) or []
        s_words: List[Dict[str, Any]] = []
        for w in s_words_raw:
            wt = str(_seg_get(w, "word", "") or "").strip()
            if not wt:
                continue
            ws = max(0.0, float(_seg_get(w, "start", s_start) or s_start))
            we = max(ws + 0.05, float(_seg_get(w, "end", ws + 0.2) or (ws + 0.2)))
            s_words.append({"word": wt, "start": ws, "end": we})
        if not s_words and s_text:
            tokens = s_text.split()
            step = max(0.08, (s_end - s_start) / max(1, len(tokens)))
            for idx, tok in enumerate(tokens):
                s_words.append({
                    "word": tok,
                    "start": round(s_start + idx * step, 2),
                    "end": round(s_start + (idx + 1) * step, 2),
                })
        if s_words:
            raw_segs.append({"start": s_start, "end": s_end, "words": s_words})

    if not raw_segs:
        return []

    raw_segs.sort(key=lambda x: (x["start"], x["end"]))

    # Clamp overlapping segment intervals first (common in rolling YouTube auto-captions)
    clamped_words: List[Dict[str, Any]] = []
    cursor_time = 0.0
    for idx, seg in enumerate(raw_segs):
        eff_start = max(cursor_time, seg["start"])
        next_start = raw_segs[idx + 1]["start"] if idx + 1 < len(raw_segs) else None
        eff_end = seg["end"]
        if next_start is not None and eff_end > next_start:
            # Clamp end so this cue finishes right when the next cue begins
            eff_end = max(eff_start + 0.25, next_start)
        if eff_end <= eff_start + 0.05:
            eff_end = eff_start + 0.25

        words = seg["words"]
        # Check if word timestamps already fit cleanly inside [eff_start, eff_end]
        w_min = words[0]["start"]
        w_max = words[-1]["end"]
        needs_rescale = (w_min < eff_start - 0.05) or (w_max > eff_end + 0.05)
        if needs_rescale:
            step = (eff_end - eff_start) / max(1, len(words))
            for k, w in enumerate(words):
                ws = round(eff_start + k * step, 2)
                we = round(eff_start + (k + 1) * step, 2)
                clamped_words.append({"word": w["word"], "start": ws, "end": max(ws + 0.05, we)})
        else:
            prev_w_end = eff_start
            for w in words:
                ws = max(prev_w_end, w["start"])
                we = min(eff_end, max(ws + 0.05, w["end"]))
                if we <= ws:
                    we = ws + 0.05
                clamped_words.append({"word": w["word"], "start": round(ws, 2), "end": round(we, 2)})
                prev_w_end = we
        cursor_time = max(cursor_time, clamped_words[-1]["end"])

    if not clamped_words:
        return []

    # Group into chunks of 3 to 5 words (avoiding 1-2 word orphans when total >= 3)
    blocks: List[List[Dict[str, Any]]] = []
    cur: List[Dict[str, Any]] = []
    for w in clamped_words:
        cur.append(w)
        char_len = sum(len(x["word"]) + 1 for x in cur)
        if len(cur) >= 5 or (len(cur) >= 3 and char_len >= 24):
            blocks.append(cur)
            cur = []
    if cur:
        if blocks and len(cur) <= 2 and len(blocks[-1]) + len(cur) <= 6:
            blocks[-1].extend(cur)
        else:
            blocks.append(cur)

    # Strictly enforce block_i.end <= block_{i+1}.start and contiguous word highlight slices
    for b_idx, blk in enumerate(blocks):
        b_start = blk[0]["start"]
        if b_idx > 0:
            prev_end = blocks[b_idx - 1][-1]["end"]
            if b_start < prev_end:
                b_start = prev_end
        b_end = max(b_start + 0.12 * len(blk), blk[-1]["end"])
        if b_idx + 1 < len(blocks):
            next_start = blocks[b_idx + 1][0]["start"]
            if next_start > b_start + 0.10 and b_end > next_start:
                b_end = next_start

        span = max(0.15, b_end - b_start)
        step = span / len(blk)
        # Preserve proportional word lengths if they fit cleanly inside [b_start, b_end]
        orig_ok = (
            blk[0]["start"] >= b_start - 0.02
            and blk[-1]["end"] <= b_end + 0.02
            and all(blk[k]["end"] > blk[k]["start"] + 0.02 for k in range(len(blk)))
        )
        if orig_ok:
            for k in range(len(blk)):
                blk[k]["start"] = round(b_start if k == 0 else max(b_start, blk[k]["start"], blk[k - 1]["end"]), 2)
                if k < len(blk) - 1:
                    next_ws = max(blk[k]["start"] + 0.04, blk[k + 1]["start"])
                    blk[k]["end"] = round(min(b_end, next_ws), 2)
                else:
                    blk[k]["end"] = round(max(blk[k]["start"] + 0.04, b_end), 2)
        else:
            for k in range(len(blk)):
                blk[k]["start"] = round(b_start + k * step, 2)
                blk[k]["end"] = round(b_start + (k + 1) * step, 2)

    return blocks


def cleanup_part_subtitle_files(clip_id: str, output_ass_path: Optional[str] = None):
    """Remove any leftover .ass or .srt files for this part before a fresh subtitle generation."""
    candidates: List[Path] = []
    if output_ass_path:
        p = Path(output_ass_path)
        candidates.append(p)
        candidates.append(p.with_suffix(".srt"))
    if clip_id and settings.SUBTITLES_DIR.exists():
        for ext in ("*.ass", "*.srt"):
            for fp in settings.SUBTITLES_DIR.glob(f"{clip_id}{ext[1:]}"):
                candidates.append(fp)
    for fp in set(candidates):
        try:
            fp.unlink(missing_ok=True)
        except Exception:
            pass


def generate_tiktok_style_ass(
    segments: List[Any],
    output_ass_path: str,
    custom_style: Optional[Dict[str, Any]] = None,
    video_width: int = 1080,
    video_height: int = 1920,
    part_label: Optional[str] = None,
    clip_duration: float = 0.0,
    subtitle_position: str = "bottom",
) -> str:
    """
    Generate an Advanced SubStation Alpha (.ass) file with ONE non-overlapping caption block
    at a time (3-6 words, max 2 lines), word-by-word highlighting, safe-zone positioning,
    plus an optional top badge (e.g. 'Part 1/4').
    """
    if isinstance(custom_style, str):
        try:
            custom_style = json.loads(custom_style)
        except Exception:
            custom_style = {}
    elif not isinstance(custom_style, dict):
        custom_style = {}
    style = {**DEFAULT_STYLE, **(custom_style or {})}

    from app.services.subtitle_script import contains_devanagari
    has_devanagari = any(contains_devanagari(str(_seg_get(seg, "text", ""))) for seg in (segments or []))

    if has_devanagari:
        font_name = "Noto Sans Devanagari"
    else:
        raw_fn = str(style.get("font_name", "Montserrat ExtraBold"))
        font_name = "Montserrat ExtraBold" if raw_fn.lower() in ("montserrat", "montserrat extrabold", "") else raw_fn
    badge_font_name = "Montserrat ExtraBold"

    # Subtitle font size MUST be >= 5% of video frame height (>= 96px on 1080x1920)
    min_required_font = max(96, int(video_height * 0.052))
    raw_font_size = style.get("font_size", min_required_font)
    font_size = max(min_required_font, int(raw_font_size) if int(raw_font_size) > 40 else min_required_font)

    primary_color = style.get("primary_color", "&H00FFFFFF")
    highlight_color = style.get("highlight_color", "&H003AD4FF")
    outline_color = style.get("outline_color", "&H00000000")
    outline_w = max(6, int(style.get("outline_width", 7)))
    shadow_w = max(2.0, float(style.get("shadow_width", 3.0)))

    eff_position = str(style.get("subtitle_position") or subtitle_position or "bottom")
    alignment, margin_lr, margin_v = _resolve_position_geometry(
        eff_position,
        video_width,
        video_height,
        alignment_override=style.get("alignment"),
        margin_v_override=style.get("margin_v"),
    )

    # Top badge margin inside safe area (~7.5% from top = 144px on 1080x1920)
    badge_font_size = max(40, int(video_height * 0.023))
    badge_margin_v = max(120, int(video_height * 0.075))

    spacing = 0 if has_devanagari else 1
    header = f"""[Script Info]
Title: ViralReel TikTok Subtitles
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
PlayResX: {video_width}
PlayResY: {video_height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: TikTokDefault,{font_name},{font_size},{primary_color},&H000000FF,{outline_color},&H80000000,-1,0,0,0,100,100,{spacing},0,1,{outline_w},{shadow_w},{alignment},{margin_lr},{margin_lr},{margin_v},1
Style: PartBadge,{badge_font_name},{badge_font_size},&H00FFFFFF,&H000000FF,&H00000000,&HB0161616,-1,0,0,0,100,100,0,0,3,10,0,8,40,40,{badge_margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events: List[str] = []
    if part_label:
        badge_end = format_ass_time(max(clip_duration, 60.0))
        safe_badge = part_label.replace("{", "").replace("}", "")
        events.append(f"Dialogue: 1,0:00:00.00,{badge_end},PartBadge,,0,0,0,,  {safe_badge}  ")

    blocks = _build_non_overlapping_blocks(segments or [])
    last_evt_end = 0.0

    for sc in blocks:
        total_chars = sum(len(str(c["word"])) for c in sc)
        split_idx = len(sc) // 2 if (len(sc) >= 4 or (len(sc) == 3 and total_chars > 18)) else -1
        for w_idx, active_word in enumerate(sc):
            ws = max(last_evt_end, float(active_word["start"]))
            we = max(ws + 0.03, float(active_word["end"]))
            last_evt_end = we
            w_start = format_ass_time(ws)
            w_end = format_ass_time(we)

            line_1 = []
            line_2 = []
            for c_idx, curr in enumerate(sc):
                clean_w = str(curr["word"]).replace("{", "").replace("}", "")
                if c_idx == w_idx:
                    tok = f"{{\\c{highlight_color}\\fscx110\\fscy110}}{clean_w}{{\\c{primary_color}\\fscx100\\fscy100}}"
                else:
                    tok = clean_w
                if split_idx > 0 and c_idx >= split_idx:
                    line_2.append(tok)
                else:
                    line_1.append(tok)

            formatted_line = (" ".join(line_1) + (r"\N" + " ".join(line_2) if line_2 else "")).strip()
            events.append(f"Dialogue: 0,{w_start},{w_end},TikTokDefault,,0,0,0,,{formatted_line}")

    content = header + "\n".join(events) + "\n"
    Path(output_ass_path).parent.mkdir(parents=True, exist_ok=True)
    # Remove any old stale .ass/.srt file at target path before writing
    Path(output_ass_path).unlink(missing_ok=True)
    with open(output_ass_path, "w", encoding="utf-8") as f:
        f.write(content)

    return output_ass_path
