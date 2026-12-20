import os
import sys
import time
import pytest
from pathlib import Path
from datetime import datetime, timezone, timedelta

# Ensure backend in path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from anywhere.security import validate_anywhere_url, is_ip_prohibited
from anywhere.downloader import (
    extract_media_from_html,
    inspect_url_anywhere,
    run_anywhere_download_task,
    format_bytes,
    format_duration
)
from anywhere.db import (
    init_anywhere_db,
    create_anywhere_job,
    get_anywhere_job,
    update_anywhere_job,
    register_anywhere_file,
    get_anywhere_file,
    list_anywhere_files,
    delete_anywhere_file,
    get_anywhere_blocklist,
    set_anywhere_blocklist,
    ANYWHERE_STORAGE_DIR
)
from anywhere.cleaner import cleanup_anywhere_files

# 1. SSRF & Security Tests
def test_ssrf_prohibitions():
    # Localhost
    safe, msg, code = validate_anywhere_url("http://localhost:8000/video.mp4")
    assert not safe
    assert "localhost" in msg.lower() or "prohibited" in msg.lower()

    safe, msg, code = validate_anywhere_url("http://127.0.0.1:3000")
    assert not safe

    # Non-HTTP(S)
    safe, msg, code = validate_anywhere_url("file:///etc/passwd")
    assert not safe
    assert "scheme" in msg.lower()

    # Private IP check
    assert is_ip_prohibited("127.0.0.1")
    assert is_ip_prohibited("10.0.0.5")
    assert is_ip_prohibited("192.168.1.100")
    assert is_ip_prohibited("172.16.0.1")
    assert is_ip_prohibited("169.254.169.254")
    assert not is_ip_prohibited("8.8.8.8")

# 2. DRM Platform Rejection
def test_drm_rejection():
    safe, msg, code = validate_anywhere_url("https://www.netflix.com/watch/80057281")
    assert not safe
    assert "copy protection" in msg or "DRM" in msg
    assert code == "drm_protected"

    safe, msg, code = validate_anywhere_url("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT")
    assert not safe
    assert "copy protection" in msg

    safe, msg, code = validate_anywhere_url("https://www.disneyplus.com/video/12345")
    assert not safe
    assert "copy protection" in msg

# 3. Custom Domain Blocklist
def test_custom_blocklist():
    custom_list = ["badsite.com", "forbidden-media.org"]
    safe, msg, code = validate_anywhere_url("https://badsite.com/video", custom_blocklist=custom_list)
    assert not safe
    assert "blocked" in msg.lower()
    assert code == "user_blocked"

    safe, msg, code = validate_anywhere_url("https://sub.forbidden-media.org/clip.mp4", custom_blocklist=custom_list)
    assert not safe

    safe, msg, code = validate_anywhere_url("https://example.com/video", custom_blocklist=custom_list)
    assert safe

# 4. HTML Media Extraction (Tier 3)
def test_generic_html_extraction():
    sample_html = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta property="og:video" content="https://cdn.example.com/stream/preview.mp4" />
        <script type="application/ld+json">
        {
            "@type": "VideoObject",
            "name": "Sample Video Title",
            "contentUrl": "https://cdn.example.com/jsonld_video.mp4"
        }
        </script>
    </head>
    <body>
        <video controls>
            <source src="/assets/movie.mp4" type="video/mp4">
            <source src="/assets/movie.webm" type="video/webm">
        </video>
        <iframe src="https://player.vimeo.com/video/76979871"></iframe>
        <script>
            var playerConfig = { stream: "https://streaming.example.com/live/playlist.m3u8?token=xyz" };
        </script>
    </body>
    </html>
    """
    extracted = extract_media_from_html(sample_html, "https://myblog.example.com/post/1")
    urls = [e["url"] for e in extracted]

    assert "https://cdn.example.com/stream/preview.mp4" in urls
    assert "https://cdn.example.com/jsonld_video.mp4" in urls
    assert "https://myblog.example.com/assets/movie.mp4" in urls
    assert "https://myblog.example.com/assets/movie.webm" in urls
    assert "https://player.vimeo.com/video/76979871" in urls
    assert "https://streaming.example.com/live/playlist.m3u8?token=xyz" in urls

# 5. Database CRUD & Isolation
def test_anywhere_db_operations():
    init_anywhere_db()
    test_id = f"test_job_{int(time.time())}"
    job = create_anywhere_job(test_id, "https://example.com/video.mp4", "Test Title", {"quality": "1080p"})
    assert job["id"] == test_id
    assert job["status"] == "queued"

    update_anywhere_job(test_id, {"status": "downloading", "progress": 45.5, "speed": "2.4 MB/s"})
    fetched = get_anywhere_job(test_id)
    assert fetched["status"] == "downloading"
    assert fetched["progress"] == 45.5
    assert fetched["speed"] == "2.4 MB/s"

    # Settings
    set_anywhere_blocklist(["blocked-one.com", "blocked-two.com"])
    b_list = get_anywhere_blocklist()
    assert "blocked-one.com" in b_list
    assert "blocked-two.com" in b_list

# 6. Auto-delete Job Verification
def test_anywhere_auto_delete():
    init_anywhere_db()
    ANYWHERE_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    
    # Create dummy file
    temp_file = ANYWHERE_STORAGE_DIR / f"test_expire_{int(time.time())}.mp4"
    temp_file.write_text("dummy video content")
    assert temp_file.exists()

    file_id = f"file_exp_{int(time.time())}"
    # Register file expiring in past (or simulate 1-minute expiration)
    register_anywhere_file(
        file_id=file_id,
        job_id="dummy_job",
        title="Expired Media",
        filename=temp_file.name,
        file_path=str(temp_file),
        file_size=temp_file.stat().st_size,
        media_type="video/mp4",
        retention_hours=0 # 0 hours = immediately expired
    )

    # Run cleanup
    future_iso = (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat()
    res = cleanup_anywhere_files(test_custom_cutoff_iso=future_iso)
    assert res["success"] is True
    assert res["deleted_records"] >= 1
    # Physical file should be gone
    assert not temp_file.exists()
    # Record in db should be gone
    assert get_anywhere_file(file_id) is None
    # Database itself must not be deleted!
    assert (ANYWHERE_STORAGE_DIR / "anywhere.db").exists()
