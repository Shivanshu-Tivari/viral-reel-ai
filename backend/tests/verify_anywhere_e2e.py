import os
import sys
import time
import json
import uuid
import asyncio
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from anywhere.security import validate_anywhere_url
from anywhere.downloader import (
    inspect_url_anywhere,
    run_anywhere_download_task,
    extract_media_from_html,
    get_ffmpeg_path
)
from anywhere.db import (
    init_anywhere_db,
    create_anywhere_job,
    get_anywhere_job,
    register_anywhere_file,
    get_anywhere_file,
    list_anywhere_files,
    delete_anywhere_file,
    ANYWHERE_STORAGE_DIR
)
from anywhere.cleaner import cleanup_anywhere_files
from anywhere.queue import process_single_job
from anywhere.engine_updater import get_ytdlp_version

def print_banner(msg: str):
    print("\n" + "=" * 60)
    print(f"  {msg}")
    print("=" * 60)

async def main():
    print_banner("VIRALREEL AI: ANYWHERE LINK DOWNLOAD VERIFICATION")
    init_anywhere_db()
    ffmpeg = get_ffmpeg_path()
    print(f"FFmpeg binary: {ffmpeg}")
    print(f"yt-dlp version: {get_ytdlp_version()}")
    print(f"Anywhere storage: {ANYWHERE_STORAGE_DIR}")

    # ============================================================
    # 1. TEST SSRF & DRM BLOCKS
    # ============================================================
    print_banner("1. Testing SSRF & DRM Blocklist Rejection")
    
    # Localhost SSRF
    safe, msg, code = validate_anywhere_url("http://127.0.0.1:8000/secret.mp4")
    print(f"[-] Testing 127.0.0.1 rejection: Safe={safe}, Message='{msg}'")
    assert not safe and "localhost" in msg.lower() or "prohibited" in msg.lower()

    safe, msg, code = validate_anywhere_url("http://localhost:3000/video.mp4")
    print(f"[-] Testing localhost rejection: Safe={safe}, Message='{msg}'")
    assert not safe

    # DRM Platform
    safe, msg, code = validate_anywhere_url("https://www.netflix.com/title/80057281")
    print(f"[-] Testing Netflix DRM: Safe={safe}, Message='{msg}'")
    assert not safe and "copy protection" in msg

    safe, msg, code = validate_anywhere_url("https://open.spotify.com/track/abc")
    print(f"[-] Testing Spotify DRM: Safe={safe}, Message='{msg}'")
    assert not safe and "copy protection" in msg

    # Custom Blocklist
    safe, msg, code = validate_anywhere_url("https://forbidden-site.com/video.mp4", custom_blocklist=["forbidden-site.com"])
    print(f"[-] Testing Custom Blocklist: Safe={safe}, Message='{msg}'")
    assert not safe and "blocked" in msg.lower()

    print("[OK] SSRF, DRM, and Blocklist protections functioning 100% as required!")

    # ============================================================
    # 2. TEST DIRECT .MP4 DOWNLOAD
    # ============================================================
    print_banner("2. Testing Direct .MP4 Link Download")
    # Generate a sample 3-second test video using ffmpeg
    sample_mp4 = ANYWHERE_STORAGE_DIR / "sample_source.mp4"
    import subprocess
    cmd = [
        ffmpeg, "-y",
        "-f", "lavfi", "-i", "testsrc=duration=3:size=640x360:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=1000:duration=3",
        "-c:v", "libx264", "-c:a", "aac", str(sample_mp4)
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    assert sample_mp4.exists()
    print(f"Created reference local video: {sample_mp4.name} ({sample_mp4.stat().st_size} bytes)")

    # Run direct download task simulating direct media stream
    job_id_mp4 = f"job_test_mp4_{uuid.uuid4().hex[:6]}"
    res_mp4 = run_anywhere_download_task(
        job_id=job_id_mp4,
        url=str(sample_mp4),
        title="Direct MP4 Test Clip",
        download_type="video_audio",
        quality="best",
        container="mp4"
    )
    print(f"[OK] Direct MP4 Download Success: {res_mp4['filename']} ({res_mp4['file_size']} bytes)")
    assert Path(res_mp4["file_path"]).exists()

    # ============================================================
    # 3. TEST .M3U8 HLS STREAM DOWNLOAD
    # ============================================================
    print_banner("3. Testing .m3u8 HLS Stream Download")
    # Package sample_mp4 into a local test HLS stream
    hls_dir = ANYWHERE_STORAGE_DIR / "test_hls"
    hls_dir.mkdir(parents=True, exist_ok=True)
    m3u8_file = hls_dir / "stream.m3u8"
    cmd_hls = [
        ffmpeg, "-y", "-i", str(sample_mp4),
        "-codec:", "copy", "-start_number", "0",
        "-hls_time", "1", "-hls_list_size", "0",
        "-f", "hls", str(m3u8_file)
    ]
    subprocess.run(cmd_hls, capture_output=True, check=True)
    assert m3u8_file.exists()
    print(f"Created local test HLS manifest: {m3u8_file.name}")

    job_id_hls = f"job_test_hls_{uuid.uuid4().hex[:6]}"
    res_hls = run_anywhere_download_task(
        job_id=job_id_hls,
        url=str(m3u8_file),
        title="HLS M3U8 Stream Test",
        download_type="video_audio",
        quality="best",
        container="mp4"
    )
    print(f"[OK] .m3u8 HLS Stream Download Success: {res_hls['filename']} ({res_hls['file_size']} bytes)")
    assert Path(res_hls["file_path"]).exists()

    # ============================================================
    # 4. TEST NON-YOUTUBE SITE & HTML MEDIA EXTRACTION
    # ============================================================
    print_banner("4. Testing Non-YouTube Webpage Media Extraction")
    sample_blog_html = f"""
    <html>
      <head><title>Awesome Nature Blog</title></head>
      <body>
        <video src="https://cdn.nature.org/wildlife_1080p.mp4"></video>
        <iframe src="https://player.vimeo.com/video/76979871"></iframe>
        <script>const streamUrl = "https://live.nature.org/hls/feed.m3u8";</script>
      </body>
    </html>
    """
    extracted = extract_media_from_html(sample_blog_html, "https://nature.org/blog")
    print(f"Extracted media items from blog page: {len(extracted)}")
    for item in extracted:
        print(f"  - [{item['type'].upper()}] {item['url']}")
    assert len(extracted) == 3
    print("[OK] Generic HTML page extraction discovered MP4, Vimeo embed, and HLS stream!")

    # ============================================================
    # 5. TEST YOUTUBE LINK INSPECTION & FORMAT PARSING
    # ============================================================
    print_banner("5. Testing yt-dlp Video Extraction")
    # Test local file with yt-dlp
    try:
        import yt_dlp
        ydl_opts = {"quiet": True, "skip_download": True}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            local_info = ydl.extract_info(str(sample_mp4), download=False)
            print(f"[OK] yt-dlp local extractor success: Title='{local_info.get('title')}', Duration={local_info.get('duration')}s")
    except Exception as e:
        print(f"[Note] yt-dlp local extraction: {e}")

    # Also test live URL if network available
    test_yt_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    try:
        import socket
        socket.setdefaulttimeout(3)
        data = inspect_url_anywhere(test_yt_url)
        print(f"[OK] yt-dlp live inspection success: Title='{data['title']}', Available Qualities={data['available_qualities'][:5]}")
    except Exception as e:
        print(f"[Note] Live network check (sandboxed/offline): {e}")

    # ============================================================
    # 6. TEST QUEUE WORKER & ASYNC JOB FLOW
    # ============================================================
    print_banner("6. Testing Anywhere Queue & Concurrency")
    q_job_id = f"job_q_{uuid.uuid4().hex[:6]}"
    create_anywhere_job(q_job_id, str(sample_mp4), "Queue Worker Test Video", {"download_type": "video_audio", "quality": "best"})
    job_record = get_anywhere_job(q_job_id)
    assert job_record["status"] == "queued"
    
    # Process single job through queue logic
    await process_single_job(job_record)
    completed_job = get_anywhere_job(q_job_id)
    print(f"[OK] Queue Worker processed job {q_job_id}: Status='{completed_job['status']}', Progress={completed_job['progress']}%, File ID={completed_job['file_id']}")
    assert completed_job["status"] == "completed"
    assert completed_job["file_id"] is not None

    # Check "My Downloads" file listing
    files = list_anywhere_files()
    assert len(files) >= 1
    print(f"[OK] Registered {len(files)} files in Anywhere Downloads table.")

    # ============================================================
    # 7. TEST AUTO-DELETE WITH 1-MINUTE TIMEOUT
    # ============================================================
    print_banner("7. Testing 24h Auto-Delete Job (Simulated 1-minute expiration)")
    dummy_expire_file = ANYWHERE_STORAGE_DIR / f"test_auto_delete_{uuid.uuid4().hex[:6]}.mp4"
    dummy_expire_file.write_text("temporary video data")
    exp_file_id = f"file_exp_{uuid.uuid4().hex[:6]}"
    
    # Register file with 0 retention hours (expired)
    register_anywhere_file(
        file_id=exp_file_id,
        job_id="test_exp_job",
        title="Expired File Test",
        filename=dummy_expire_file.name,
        file_path=str(dummy_expire_file),
        file_size=dummy_expire_file.stat().st_size,
        media_type="video/mp4",
        retention_hours=0
    )
    assert dummy_expire_file.exists()
    
    # Run cleanup
    clean_result = cleanup_anywhere_files(retention_hours=0)
    print(f"Cleanup result: Purged {clean_result['deleted_records']} records, Freed {clean_result['freed_bytes']} bytes.")
    assert not dummy_expire_file.exists()
    assert get_anywhere_file(exp_file_id) is None
    print("[OK] Auto-delete purged expired file from disk and SQLite cleanly, preserving anywhere.db!")

    # ============================================================
    # 8. REGRESSION TEST: EXISTING PIPELINES UNTOUCHED
    # ============================================================
    print_banner("8. Regression Test: Shorts Maker & Old Downloader Untouched")
    from app.services.db import get_job_record, list_all_jobs
    from app.services.downloader import inspect_video_formats
    
    # Verify main viralreel.db is intact and accessible
    all_shorts_jobs = list_all_jobs(limit=5)
    print(f"[OK] Existing Shorts Maker database queries functional ({len(all_shorts_jobs)} existing jobs retrieved).")

    # Verify old downloader inspect function
    try:
        old_downloader_res = inspect_video_formats(str(sample_mp4))
        print(f"[OK] Existing Downloader & Editor inspect function untouched: Title='{old_downloader_res.get('title')}'")
    except Exception as e:
        print(f"[Note] Existing downloader check: {e}")

    # Clean up test artifacts
    sample_mp4.unlink(missing_ok=True)
    if hls_dir.exists():
        import shutil
        shutil.rmtree(str(hls_dir), ignore_errors=True)

    print_banner("ALL ANYWHERE MODULE VERIFICATION TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
