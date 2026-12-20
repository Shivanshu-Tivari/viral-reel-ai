# 🎬 ViralReel AI

**AI-Powered Video to Viral Shorts, Reels & TikTok Studio**

ViralReel AI automatically repurposes any long-form video URL (YouTube, Instagram, X/Twitter, Vimeo, direct MP4) or file upload (up to 2 GB) into ready-to-post 9:16 vertical shorts optimized for high algorithmic retention.

---

## ✨ Features

- **Link & Upload Ingestion**: Accepts URLs from YouTube, Instagram, X/Twitter, Vimeo, or direct video uploads up to 2 GB with SSRF protection.
- **Selective Slice Download (Zero Full Video Waste)**: When creating shorts, the app extracts lightweight audio first for transcription and AI moment picking, and downloads *only* the specific 30–60s video slices. It never downloads the entire multi-gigabyte video!
- **Create Shorts — Dual Modes**:
  - **Split Whole Video into Parts (Default Mode)**: Splits the entire video (or a custom `START` to `END` range) into consecutive, gap-free, non-overlapping reels (`Part-01.mp4`, `Part-02.mp4`, ...) bounded within `30–50s` (editable). Automatically aligns cut points within `±5s` to sentence endings, speech pauses, silences, or scene changes.
    - Displays pre-start `"This will create N parts"` estimate with a safety limit prompt if parts exceed `30` (adjustable **Max parts**).
    - Optional **"Show Part 1/N label"** top safe-zone badge (enabled by default).
    - Optional subtitles: transcribes only when subtitles are enabled and only for the selected range.
    - Optional cheap per-part AI titles/captions (`"Part X/N"` + `"Watch Part X+1 next"`), cleanly falling back to `"Video Title — Part X/N"` if no AI key is configured.
    - Renders up to 3 parts in parallel and streams each part to the Results page in sequential order.
  - **Find Best Moments (AI Mode)**: Uses AI virality analysis & trend signals to extract top standalone clips (30–60s standard).
- **Clip Length Presets & Analyze Range**:
  - Split Mode defaults to `30-50 s (default)`; AI Mode defaults to `30-60 s (default, recommended)`. Also supports `15-30 s`, `60-90 s`, and `Custom Range`.
  - Optional `Analyze Range` (`Whole video` or `Start to End` timestamps) avoids downloading/splitting full multi-hour videos when only a section is needed.
- **Long Video Parallel Processing (Up to 10-Hour Inputs)**:
  - Automatically batches candidate windows into chunks for parallel AI processing to avoid token limits.
  - Zero-full-download stream ingestion captures dialogue captions and targeted audio streams across the full duration.
  - Enforces spatial distribution so no more than 30% of clips originate in any single 10-minute section.
- **Safe Face Zoom & Aspect Ratio (Strict 9:16 Vertical)**:
  - Face height is capped at 45% of frame height to prevent over-zoomed awkward crops.
  - Automatic blurred-background fallback for gameplay, landscapes, screen captures, and multi-speaker group scenes.
  - Strictly outputs 1080x1920 (SAR 1:1, DAR 9:16) with no rotation tags.
  - Subtitle safe zones enforce a 15% bottom margin (288px) and 10% top margin to prevent TikTok/Reels UI overlay cutoffs.
  - Smart thumbnail generation samples ~45% into each clip with brightness verification to eliminate black transition frames.
- **Backend Duration Enforcement (Never Trusts AI Timestamps)**:
  - Snaps clip start to beginning of sentence and end to punctuation (`.`, `!`, `?`) or natural speech pause.
  - Never cuts words in half; removes silences > 1.0s.
  - Too short clips are extended to the next sentence boundary; too long clips are trimmed to the nearest complete sentence.
  - Discards overlapping clips (keeps higher virality score) and enforces spatial distribution (&le; 30% clips from any single 10-minute section).
- **4-Step Fallback Ladder**:
  - If insufficient clips survive strict validation, the engine automatically:
    1. Scans supplemental candidate windows.
    2. Slightly widens bounds to 28–65s with an "Auto-adjusted" note.
    3. Incorporates moderate-potential clips with a "Lower potential" badge.
    4. Surrounds with a transparent notice banner: *"Found X of Y clips. The video may not have more strong moments."* Never duplicates filler.
- **Interactive Results Studio**:
  - Displays `"X of Y clips generated"` with score badges on each card.
  - Shows exact duration (e.g. `0:47`).
  - Real-time partial results: rendered clips appear immediately as they finish.
  - **"Generate More Clips" Button**: Finds N more clips using the cached transcript without re-downloading or re-transcribing.
  - Multi-filter toggle: `Top 5 only`, `All clips`, `Trending only`.
  - Precision duration trim handles restricted to target bounds with live out-of-range warnings.
- **Dedicated Video Downloader & Quick Studio Editor (`/downloader`)**:
  - Paste any web video URL to inspect available resolutions (4K, 1440p, 1080p, 720p, 480p, or MP3 Audio).
  - Download full videos or audio directly to your device with zero re-encoding fast path.
  - In-browser precision trim handles (set custom Start/End timestamps).
  - One-click aspect ratio conversion: Original, 9:16 Vertical Reel, or 1:1 Square.
  - Audio mute toggle.
- **Anywhere Link Download Section (`/anywhere`) [NEW STANDALONE MODULE]**:
  - **Standalone Isolation**: Dedicated route `/anywhere`, API prefix `/api/anywhere/*`, worker queue `anywhere`, and storage directory `storage/anywhere/` with 24-hour auto-delete. Zero impact on existing features.
  - **Multi-Source Fallback Engine**:
    1. `yt-dlp` (1000+ sites) with `-N 8` concurrent fragment downloads and engine auto-updater.
    2. Direct media link capture (.mp4, .webm, .mkv, .mov, .mp3, .m3u8 HLS, .mpd DASH via FFmpeg).
    3. Generic HTML extraction (discovers `<video>`, `<source>`, `og:video`, Twitter player, JSON-LD `VideoObject`, and iframe embeds on blogs/websites).
    4. Optional Deep Detect mode using headless browser sniffing.
    5. Optional Video Search Box powered by YouTube Data API v3.
  - **Download Options**: Video + Audio, Video Only, Audio Only (MP3/M4A/WAV/FLAC), Subtitles Only (SRT/VTT), Thumbnail (JPG), quality selectors (Best down to 360p), custom time range trims (`--download-sections`), playlist / channel batch selectors, and multi-link batch queue.
  - **Download Manager**: Live progress, speed, ETA, pause, resume, cancel, and retry. Max 3 concurrent jobs to maintain system responsiveness.
  - **My Downloads Tab**: In-browser video/audio preview player, direct laptop download, auto-deletion countdown, and one-way shortcuts ("Send to Shorts Maker" and "Open in Downloader & Editor").
  - **Security & Protections**: Strict SSRF prevention (blocking localhost, 127.0.0.1, private IP ranges, cloud metadata IPs, and non-HTTP schemes across all redirects), copy-protection/DRM detection (Netflix, Disney+, Spotify, Prime Video, etc.), and editable domain blocklist.
- **Word-by-Word Transcription**: Uses `faster-whisper` for timestamped transcription with automatic language detection.
- **Viral Trend Intelligence Layer**:
  - **YouTube Data API v3**: Most popular videos and top 7-day Shorts.
  - **Google Trends**: Real-time rising search queries by country.
  - **TikTok Creative Center**: High FYP velocity hashtags and sound formats.
  - **Instagram Reels**: Inferred trend signals synthesized from cross-platform velocity (clearly disclosed in the UI).
- **Active Subject & Face Tracking**: MediaPipe 9:16 vertical subject framing with exponential camera smoothing. Automatically falls back to blurred-background layout when no faces are detected.
- **Subtitle Language, Position & Script Rules (Auto / Hinglish / English / Original / Off)**:
  - **Multi-Chunk Language Detection & Normalized Dropdowns**: Samples 3 to 5 audio chunks spaced evenly across the track via `faster-whisper` and takes the weighted majority vote, normalizing regional/origin tags (`hi-orig` $\to$ `hi`, `en-US` $\to$ `en`) so the Results language dropdown defaults to the real detected language.
  - **Source Burned-In Text & Music Detection**: Samples 5 to 8 bottom-half frames via `RapidOCR` (`source_has_text`) and measures VAD speech ratio (`is_music_video`). When burned-in lyrics/subtitles or music-heavy audio is detected in `Auto` mode, subtitles default to **Off** with clear UI notices (*"This video already has text on screen, so subtitles are off to avoid overlap. You can turn them on."* and *"Subtitles from songs are often inaccurate"*).
  - **Subtitle Position Control & Single-Block Layout**: Supports `Bottom` (default 15% bottom safe margin, 8% side margins), `Below video` (placed cleanly in the blurred lower bar below 16:9 content), `Middle`, and `Top`. Enforces strict non-overlapping sequential timestamps so only **one 3–6 word block (max 2 lines)** displays at a time.
  - **Smart Script Rules & Strict ASCII Hinglish Sanitizer**:
    - English audio $\to$ English subtitles and captions.
    - Hindi audio $\to$ **Hinglish** (natural WhatsApp-style lowercase Roman script, preserving English loanwords like `report`, `universe`, `daily`). Runs `unicodedata` NFKD diacritic stripping, maps Chandra vowels (`ॉ`/`ॅ`), strips digits embedded inside words (`ghar3i` $\to$ `ghari`), and retries AI conversion once if non-`a-z` characters remain before offline transliteration fallback.
    - Mixed/Other languages $\to$ preserves original language or translates to the chosen target language.
  - **Cancelable Clean-Cut Re-Rendering**: Language, script, and position overrides re-render only the selected part from its clean un-subtitled vertical cut (deleting stale `.ass`/`.srt` files first), with a live progress bar, **Cancel** button, and explicit error surfacing.
  - **Caption & Hashtag Sanitation**: Keeps `"Part X/N"` and `"Watch Part Y next"` in English, aligns caption script with subtitles, and blocks random numeric/junk hashtags (such as `#1127`), prioritizing clean title/topic tags plus `#Shorts` and `#Reels`.
  - **Bundled Fonts & `libass` Shaping**: Bundles `Montserrat-ExtraBold.ttf` (Latin/Hinglish) and `NotoSansDevanagari-Bold.ttf` (Devanagari Original script) inside `backend/fonts/`, passed via quoted `fontsdir=` to FFmpeg's `libass`/`libharfbuzz` subtitle renderer ($\ge 5\%$ height, bold, 2 lines max, safe zones).
- **Export Options**: 720p, 1080x1920 (Full HD), 2160x3840 (4K with honest notice regarding source fidelity and optional AI edge enhancement), single clip or bulk ZIP download.
- **Cryptographic Security**: API keys encrypted with Fernet symmetric cryptography in a local SQLite vault, never logged or saved to plain text files.
- **Auto-Cleanup**: Background task automatically cleans temporary files older than 24 hours.

---

## 🚀 Quick Start (Docker Compose)

The entire application (FastAPI backend + Next.js frontend + persistent storage) launches with a single command:

```bash
docker compose up --build
```

- **Web Studio UI**: [http://localhost:3000](http://localhost:3000)
- **FastAPI Backend API**: [http://localhost:8000](http://localhost:8000)
- **Interactive Swagger Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 🔑 How to Get API Keys (Free Tier)

API keys can be configured directly in the **Settings** page in the web app (stored encrypted), or provided in `.env`:

### 1. YouTube Data API v3 (Free 10,000 units/day)
1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (e.g. `ViralReel-Trends`).
3. Navigate to **APIs & Services** > **Library**, search for **YouTube Data API v3**, and click **Enable**.
4. Go to **APIs & Services** > **Credentials**, click **Create Credentials** > **API Key**.
5. Paste the key into the ViralReel AI Settings page or set `YOUTUBE_API_KEY` in `.env`.

### 2. Google Gemini API (Free Tier)
1. Visit [Google AI Studio](https://aistudio.google.com/app/apikey).
2. Click **Create API Key**.
3. Paste the key into the Settings page or set `GEMINI_API_KEY` in `.env`.

### 3. Anthropic Claude API (Optional Alternative)
1. Visit the [Anthropic Console](https://console.anthropic.com/).
2. Go to **API Keys** and generate a new key.
3. Paste the key into the Settings page or set `ANTHROPIC_API_KEY` in `.env`.

> **Note:** Even without an API key, ViralReel AI runs out-of-the-box using built-in algorithmic moment detection, Google Trends public feeds, and baseline creative trend models.

---

## 🛠️ Local Development (Without Docker)

### Prerequisites
- Python 3.11+
- Node.js 20+
- FFmpeg installed and in PATH

### 1. Start the Backend
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. Start the Frontend
```bash
cd frontend
npm install
npm run dev
```
Open [http://localhost:3000](http://localhost:3000) in your browser.

---

## 📁 Project Architecture

```
Viral Reel Ai/
├── docker-compose.yml              # Container orchestration
├── .env.example                    # Environment template
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                 # FastAPI endpoints & lifespans
│   │   ├── config.py               # Paths & settings
│   │   ├── models/                 # Pydantic schemas (jobs, clips, trends)
│   │   ├── services/
│   │   │   ├── downloader.py       # yt-dlp & safe 2GB upload handler
│   │   │   ├── transcriber.py      # faster-whisper word-level transcription
│   │   │   ├── moment_detector.py  # Gemini/Claude viral moment extraction
│   │   │   ├── video_processor.py  # MediaPipe face tracking & 9:16 cropping
│   │   │   ├── subtitles.py        # TikTok-style ASS karaoke subtitles
│   │   │   ├── exporter.py         # Multi-res rendering & ZIP packaging
│   │   │   ├── cleaner.py          # 24-hour file cleanup service
│   │   │   └── security.py         # Fernet encryption & SSRF validator
│   │   ├── trends/
│   │   │   ├── engine.py           # Trend manager & 6-hr cache
│   │   │   ├── youtube_provider.py # YouTube Data API v3
│   │   │   ├── google_trends.py    # Google Trends rising queries
│   │   │   ├── tiktok_provider.py  # TikTok Creative Center public signals
│   │   │   └── reels_inference.py  # Instagram Reels inference engine
│   │   └── workers/
│   │       └── job_runner.py       # Async pipeline orchestrator
│   └── tests/                      # Unit & integration tests
└── frontend/
    ├── Dockerfile
    ├── package.json
    ├── tailwind.config.ts          # Cream (#F2EDE4) & Terracotta (#D4603A) theme
    └── src/
        ├── app/
        │   ├── page.tsx            # Home Studio (URL input & 2GB upload)
        │   ├── processing/[id]/    # Step-by-step progress tracking
        │   ├── results/[id]/       # 9:16 player, A/B titles, subtitle editor
        │   ├── trending/           # Live Trending Now discovery
        │   ├── settings/           # Encrypted API keys vault
        │   └── history/            # Past generation projects
        └── components/             # Reusable UI components
```

---

## ⚖️ Legal & Honesty Rules

1. **Permission**: Only use videos you own or have explicit permission to use. Always credit the original creator.
2. **DRM & Access Restrictions**: This application does not bypass DRM or age/login walls. If a link cannot be processed, please use the direct file upload option instead.
3. **SSRF Protection**: Internal and loopback IP addresses (localhost, 127.0.0.1, 10.0.0.0/8, 169.254.169.254) are strictly blocked.
4. **Honesty on Scores & 4K**: Viral scores indicate algorithmic potential, never guaranteed view counts. 4K export achieves authentic 4K fidelity only if the source video is 4K or higher.

## Ready to Run

## Whenever you are ready to launch the full studio interface, start it with Docker Compose:

## bash
## docker compose up --build

## (Or double-click start-docker.bat)

## Then visit http://localhost:3000 in your browser to paste any video link or upload a file and generate ready-to-post vertical Shorts.

## it shows this error while opening terminal 
Why This Error Happens

## The popup error:

## An Application Control policy has blocked this file: d:\Antigravity IDE\resources\app\node_modules\node-pty\build\Release\conpty.node

## Windows Defender Application Control (WDAC) or Windows AppLocker on your system restricts executing unsigned or third-party native .node binary modules installed on secondary drives (such as D:\). The IDE’s built-in terminal attempts to spawn through conpty.node, which Windows blocked.

## 3 Easy Ways to Run Your App
Method 1: Double-Click the Launcher (Easiest — No Terminal Needed)

## You do not need the IDE's built-in terminal at all. Open Windows File Explorer, go to D:\Viral Reel Ai, and simply double-click:

## start-docker.bat — Runs Docker Compose.
## start-local.bat — Launches both Backend and Frontend locally.

## Because this runs through native Windows cmd.exe, it completely bypasses the IDE's conpty.node restriction.

## Method 2: Use an External Windows Terminal
## Press Win + R on your keyboard.
## Type powershell (or cmd) and press Enter.
## Run:
## powershell
## cd "d:\Viral Reel Ai"
## docker compose up --build
## Method 3: Fix Inside the IDE (Already Configured)

## I have added a configuration in .vscode/settings.json:

## json
## {
##  "terminal.integrated.windowsEnableConpty": false
## }

## This instructs the IDE to use the standard Windows shell spawner instead of conpty.node.

## Close the current terminal tab (click the trash can icon next to the error).
## Press Ctrl + ~ (or go to Terminal > New Terminal) to open a fresh terminal session."""

# http://localhost:3000 #   v i r a l - r e e l - a i  
 