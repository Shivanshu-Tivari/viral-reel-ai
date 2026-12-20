import pytest
import os
import sys
from pathlib import Path

# Add backend to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.services.security import encrypt_secret, decrypt_secret, mask_secret, validate_url_safe
from app.services.subtitles import generate_tiktok_style_ass, SUPPORTED_LANGUAGES
from app.trends.engine import trend_engine

def test_secret_encryption():
    key = "sk-test-secret-1234567890abcdef"
    enc = encrypt_secret(key)
    assert enc != key
    assert len(enc) > 10
    dec = decrypt_secret(enc)
    assert dec == key

def test_mask_secret():
    key = "AIzaSyD-1234567890abcdef"
    masked = mask_secret(key)
    assert masked.startswith("AIza")
    assert masked.endswith("cdef")
    assert "****" in masked

def test_ssrf_validator_blocks_internal_and_metadata():
    # Should block localhost
    safe, msg = validate_url_safe("http://localhost:8000/internal")
    assert not safe
    
    # Should block loopback IP
    safe, msg = validate_url_safe("http://127.0.0.1:5000/admin")
    assert not safe
    
    # Should block cloud metadata endpoint
    safe, msg = validate_url_safe("http://169.254.169.254/latest/meta-data")
    assert not safe
    
    # Should block private class A
    safe, msg = validate_url_safe("http://10.0.0.5/secret.mp4")
    assert not safe
    
    # Should block private class C
    safe, msg = validate_url_safe("http://192.168.1.1/video.mp4")
    assert not safe

def test_ssrf_validator_allows_valid_public_urls():
    safe, msg = validate_url_safe("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert safe

def test_tiktok_style_ass_generation(tmp_path):
    segments = [
        {
            "id": 1,
            "start": 0.5,
            "end": 2.5,
            "text": "This will change your life",
            "words": [
                {"word": "This", "start": 0.5, "end": 0.8},
                {"word": "will", "start": 0.85, "end": 1.1},
                {"word": "change", "start": 1.15, "end": 1.7},
                {"word": "your", "start": 1.75, "end": 2.0},
                {"word": "life", "start": 2.05, "end": 2.5}
            ]
        }
    ]
    out_ass = tmp_path / "test.ass"
    res = generate_tiktok_style_ass(segments, str(out_ass))
    assert Path(res).exists()
    content = Path(res).read_text(encoding="utf-8")
    assert "[Script Info]" in content
    assert "TikTokDefault" in content
    assert "\\fscx110" in content # Word pop highlight tag
    assert "Dialogue:" in content

def test_supported_languages_has_50_plus():
    assert len(SUPPORTED_LANGUAGES) >= 50
    assert "en" in SUPPORTED_LANGUAGES
    assert "es" in SUPPORTED_LANGUAGES
    assert "hi" in SUPPORTED_LANGUAGES
    assert "ja" in SUPPORTED_LANGUAGES
