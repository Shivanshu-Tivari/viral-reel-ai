import sys
import os
from pathlib import Path
import yt_dlp

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.utils.ffmpeg_utils import find_ffmpeg
from anywhere.downloader import get_ffmpeg_path

ffmpeg_app = find_ffmpeg()
ffmpeg_aw = get_ffmpeg_path()

print("=" * 80)
print(f"find_ffmpeg() says: '{ffmpeg_app}' (exists: {Path(ffmpeg_app).exists()})")
print(f"get_ffmpeg_path() says: '{ffmpeg_aw}' (exists: {Path(ffmpeg_aw).exists()})")
print(f"backend/bin/ffmpeg.exe exists: {Path('D:/Viral Reel Ai/backend/bin/ffmpeg.exe').exists()}")
print(f"backend/bin/ffprobe.exe exists: {Path('D:/Viral Reel Ai/backend/bin/ffprobe.exe').exists()}")
print("=" * 80)

# Exact URL from the failed job:
url = "https://youtu.be/Dz0naoD1QWo"
out_dir = Path("D:/Viral Reel Ai/storage/test_run/diag_ytdlp")
out_dir.mkdir(parents=True, exist_ok=True)
output_tmpl = str(out_dir / "test_download.%(ext)s")

# Test 1: Testing with anywhere options (verbose to capture full stderr)
ydl_opts = {
    "outtmpl": output_tmpl,
    "format": "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
    "ffmpeg_location": ffmpeg_aw,
    "verbose": True,
    "merge_output_format": "mp4",
}

print(f"\nRunning yt-dlp download with ffmpeg_location='{ffmpeg_aw}'...")
try:
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])
    print("DOWNLOAD SUCCESSFUL!")
except Exception as e:
    print("\n" + "!" * 80)
    print("YT-DLP DOWNLOAD EXCEPTION:")
    print(f"Type: {type(e).__name__}")
    print(f"Message: {e}")
    print("!" * 80)
