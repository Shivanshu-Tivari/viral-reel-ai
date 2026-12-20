import os
import sys
import json
import uuid
import asyncio
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.subtitle_script import (
    resolve_subtitle_script_mode,
    apply_subtitle_script_rules,
    format_part_metadata_for_script,
    sanitize_hashtags,
    contains_devanagari,
    basic_hinglish_transliterate,
)
from app.services.subtitles import generate_tiktok_style_ass
from app.services.exporter import burn_subtitles_and_export
from app.utils.ffmpeg_utils import find_ffmpeg

ARTIFACT_DIR = Path(r"C:\Users\rahul\.gemini\antigravity\brain\0354d82b-1fe1-45e3-a186-ab3bddef24a4")
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)


def render_test_frame(ass_path: str, out_png: str) -> bool:
    """Render a 1080x1920 vertical frame with libass + fontsdir onto PNG for visual verification."""
    ffmpeg_exe = find_ffmpeg()
    fonts_dir = (Path(__file__).resolve().parent.parent / "fonts").resolve()
    clean_ass = str(Path(ass_path).resolve()).replace("\\", "/").replace(":", "\\:")
    clean_fonts = str(fonts_dir).replace("\\", "/").replace(":", "\\:")
    vf = f"subtitles='{clean_ass}':fontsdir='{clean_fonts}'"
    cmd = [
        ffmpeg_exe, "-y",
        "-f", "lavfi", "-i", "color=c=#1F2937:s=1080x1920:d=3",
        "-vf", vf,
        "-ss", "0.5",
        "-frames:v", "1",
        out_png,
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        print("FFmpeg frame render error:", res.stderr[-500:])
        return False
    return Path(out_png).exists()


def _make_sample_segment(text: str, start: float = 0.2, end: float = 2.8):
    tokens = text.split()
    step = (end - start) / max(1, len(tokens))
    words = [
        {"word": t, "start": round(start + i * step, 2), "end": round(start + (i + 1) * step, 2)}
        for i, t in enumerate(tokens)
    ]
    return [{"id": 0, "start": start, "end": end, "text": text, "words": words}]


def main():
    temp_dir = Path("storage/subtitles/test_render")
    temp_dir.mkdir(parents=True, exist_ok=True)

    # 0. Dedicated Devanagari Image Render Test
    dev_phrase = "कभी नजर से कुछ पे हमला कर रहे थे"
    dev_ass = str(temp_dir / "devanagari_test.ass")
    generate_tiktok_style_ass(
        segments=_make_sample_segment(dev_phrase),
        output_ass_path=dev_ass,
        part_label="Part 1/3",
        clip_duration=3.0,
    )
    dev_png = str(ARTIFACT_DIR / "test_devanagari_original.png")
    assert render_test_frame(dev_ass, dev_png), "Failed to render Devanagari test image"

    # Also assert sanitize_hashtags blocks random numbers like #1127
    clean_tags = sanitize_hashtags(["#1127", "#2026", "daily", "#SpiderMan", "1127"], source_title="Spider-Man Fight Scene Explained", part_text="report 1127 universe")
    assert all(not t.lstrip("#").isdigit() for t in clean_tags), f"Numeric hashtag leaked: {clean_tags}"
    assert "#1127" not in clean_tags and "#Shorts" in clean_tags and "#Reels" in clean_tags

    results_table = []

    # Case 1: English video -> English subtitles
    en_segs = _make_sample_segment("Nobody expected this secret Spider-Man moment in the multiverse.")
    res_en, script_en, notice_en = asyncio.run(apply_subtitle_script_rules(en_segs, subtitle_script="auto", detected_language="en"))
    assert script_en == "english"
    assert not contains_devanagari(res_en[0]["text"])
    ass_en = str(temp_dir / "case1_en.ass")
    generate_tiktok_style_ass(res_en, ass_en, part_label="Part 1/3", clip_duration=3.0)
    png_en = str(ARTIFACT_DIR / "frame_en.png")
    assert render_test_frame(ass_en, png_en)
    results_table.append(("Part 1", "en", script_en, res_en[0]["text"], png_en))

    # Case 2: Hindi-audio video -> Hinglish subtitles (auto mode)
    hi_segs = _make_sample_segment(dev_phrase)
    res_hi, script_hi, notice_hi = asyncio.run(apply_subtitle_script_rules(hi_segs, subtitle_script="auto", detected_language="hi"))
    assert script_hi == "hinglish"
    assert not contains_devanagari(res_hi[0]["text"]), f"Devanagari leaked in Hinglish mode: {res_hi}"
    meta_hi = asyncio.run(format_part_metadata_for_script(
        {"hook_line": "Spider-Man Explained — Part 1/3", "caption": dev_phrase, "hashtags": ["#1127", "#SpiderMan"]},
        source_title="Spider-Man Explained", part_idx=1, total_parts=3, part_text=dev_phrase, resolved_script="hinglish"
    ))
    assert not contains_devanagari(meta_hi["caption"])
    assert "Watch Part 2 next" in meta_hi["caption"]
    assert "#1127" not in meta_hi["hashtags"]
    ass_hi = str(temp_dir / "case2_hi_hinglish.ass")
    generate_tiktok_style_ass(res_hi, ass_hi, part_label="Part 1/3", clip_duration=3.0)
    png_hi = str(ARTIFACT_DIR / "frame_hi_hinglish.png")
    assert render_test_frame(ass_hi, png_hi)
    results_table.append(("Part 1", "hi", script_hi, res_hi[0]["text"], png_hi))

    # Case 3: Mixed Hindi + English speech -> Hinglish preserving English words
    mix_segs = _make_sample_segment("daily report मुझे चाहिए universe में")
    res_mix, script_mix, _ = asyncio.run(apply_subtitle_script_rules(mix_segs, subtitle_script="auto", detected_language="hi"))
    assert script_mix == "hinglish"
    assert "daily" in res_mix[0]["text"].lower() and "report" in res_mix[0]["text"].lower() and "universe" in res_mix[0]["text"].lower()
    assert not contains_devanagari(res_mix[0]["text"])
    ass_mix = str(temp_dir / "case3_mixed.ass")
    generate_tiktok_style_ass(res_mix, ass_mix, part_label="Part 2/4", clip_duration=3.0)
    png_mix = str(ARTIFACT_DIR / "frame_mixed_hinglish.png")
    assert render_test_frame(ass_mix, png_mix)
    results_table.append(("Part 2", "hi (mixed)", script_mix, res_mix[0]["text"], png_mix))

    # Case 4: Original script mode (Devanagari)
    res_orig, script_orig, _ = asyncio.run(apply_subtitle_script_rules(hi_segs, subtitle_script="original", detected_language="hi"))
    assert script_orig == "original"
    assert contains_devanagari(res_orig[0]["text"])
    ass_orig = str(temp_dir / "case4_original.ass")
    generate_tiktok_style_ass(res_orig, ass_orig, part_label="Part 1/3", clip_duration=3.0)
    png_orig = str(ARTIFACT_DIR / "frame_hi_original.png")
    assert render_test_frame(ass_orig, png_orig)
    results_table.append(("Part 1", "hi", script_orig, res_orig[0]["text"], png_orig))

    # Case 5: No AI key fallback (strict offline indic-transliteration)
    from app.config import settings
    from app.services import subtitle_script as ss_mod
    orig_g, orig_c = settings.GEMINI_API_KEY, settings.ANTHROPIC_API_KEY
    orig_get_setting = ss_mod.get_setting
    settings.GEMINI_API_KEY = ""
    settings.ANTHROPIC_API_KEY = ""
    ss_mod.get_setting = lambda k, d=None: ""
    try:
        # Use unique phrase to bypass any cached AI result
        unique_hi = _make_sample_segment("कहाँ जा रहे हो तुम daily report लेकर")
        res_noai, script_noai, notice_noai = asyncio.run(
            apply_subtitle_script_rules(unique_hi, subtitle_script="auto", detected_language="hi")
        )
        assert script_noai == "hinglish"
        assert notice_noai == "Basic Hinglish (AI unavailable)"
        assert "daily" in res_noai[0]["text"].lower() and "report" in res_noai[0]["text"].lower()
        assert not contains_devanagari(res_noai[0]["text"])
        ass_noai = str(temp_dir / "case5_noai.ass")
        generate_tiktok_style_ass(res_noai, ass_noai, part_label="Part 1/2", clip_duration=3.0)
        png_noai = str(ARTIFACT_DIR / "frame_hi_noai.png")
        assert render_test_frame(ass_noai, png_noai)
        results_table.append(("Part 1 (No AI Key)", "hi", f"{script_noai} [{notice_noai}]", res_noai[0]["text"], png_noai))
    finally:
        settings.GEMINI_API_KEY, settings.ANTHROPIC_API_KEY = orig_g, orig_c
        ss_mod.get_setting = orig_get_setting

    print("\n==================== SUBTITLE SCRIPT TEST RESULTS ====================")
    print(f"{'Part #':<18} | {'Detected':<10} | {'Subtitle Script':<34} | {'First Subtitle Line'}")
    print("-" * 110)
    for part_no, lang, scr, line, png in results_table:
        print(f"{part_no:<18} | {lang:<10} | {scr:<34} | {line}")
        print(f"   Frame saved: {png}")


if __name__ == "__main__":
    main()
