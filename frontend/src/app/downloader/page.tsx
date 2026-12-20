"use client";

import { useState } from "react";
import {
  Download,
  Scissors,
  Video,
  Film,
  Music,
  Clock,
  Sparkles,
  Layers,
  Volume2,
  VolumeX,
  ExternalLink,
  AlertCircle,
  CheckCircle2,
  RefreshCw,
  Search,
  ChevronDown,
  ChevronUp,
  Shield,
} from "lucide-react";

interface FormatOption {
  format_id: string;
  label: string;
  resolution: string;
  height?: number;
  ext: string;
  filesize_mb?: number | null;
  is_audio_only: boolean;
}

interface VideoMetadata {
  title: string;
  duration: number;
  thumbnail: string;
  uploader: string;
  description: string;
  formats: FormatOption[];
  webpage_url: string;
}

export default function DownloaderPage() {
  const [url, setUrl] = useState("");
  const [isInspecting, setIsInspecting] = useState(false);
  const [metadata, setMetadata] = useState<VideoMetadata | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cookiesBrowser, setCookiesBrowser] = useState<string>("none");
  const [technicalDetails, setTechnicalDetails] = useState<string | null>(null);
  const [showTechnicalDetails, setShowTechnicalDetails] = useState<boolean>(false);
  const [errorCategory, setErrorCategory] = useState<string | null>(null);
  const [isUpdatingEngine, setIsUpdatingEngine] = useState<boolean>(false);
  const [engineStatusMsg, setEngineStatusMsg] = useState<string | null>(null);

  // Editor states
  const [selectedFormatId, setSelectedFormatId] = useState<string>("best");
  const [trimStart, setTrimStart] = useState<number>(0);
  const [trimEnd, setTrimEnd] = useState<number>(0);
  const [aspectRatio, setAspectRatio] = useState<"original" | "9:16" | "1:1">("original");
  const [muteAudio, setMuteAudio] = useState<boolean>(false);
  const [isProcessing, setIsProcessing] = useState<boolean>(false);
  const [downloadSuccess, setDownloadSuccess] = useState<boolean>(false);

  const handleUpdateEngine = async () => {
    setIsUpdatingEngine(true);
    setEngineStatusMsg(null);
    try {
      const res = await fetch("/api/downloader/update-engine", { method: "POST" });
      const data = await res.json();
      if (data.success) {
        setEngineStatusMsg(`Engine updated: yt-dlp v${data.version}`);
      } else {
        setEngineStatusMsg(data.error || "Engine is up to date");
      }
    } catch {
      setEngineStatusMsg("Engine update check failed");
    } finally {
      setIsUpdatingEngine(false);
      setTimeout(() => setEngineStatusMsg(null), 6000);
    }
  };

  const handleInspect = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim()) return;

    setError(null);
    setTechnicalDetails(null);
    setErrorCategory(null);
    setIsInspecting(true);
    setMetadata(null);
    setDownloadSuccess(false);

    try {
      const res = await fetch("/api/downloader/inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: url.trim(),
          cookies_browser: cookiesBrowser !== "none" ? cookiesBrowser : undefined,
        }),
      });

      if (!res.ok) {
        const rawText = await res.text().catch(() => "");
        let err: any = {};
        try {
          err = rawText ? JSON.parse(rawText) : {};
        } catch {
          err = {};
        }
        const isBackendDown = res.status >= 502 || rawText.includes("ECONNREFUSED") || (!err.detail && res.status === 500);
        const detailMsg = err.detail || (isBackendDown
          ? "Backend downloader server is offline (port 8001). Please start the backend or run START.bat."
          : `Inspection failed (HTTP ${res.status}).`);
        setTechnicalDetails(err.technical_details || (rawText && !err.detail ? rawText.slice(0, 600) : null));
        setErrorCategory(err.category || (isBackendDown ? "backend_offline" : "general"));
        throw new Error(detailMsg);
      }

      const data: VideoMetadata = await res.json();
      setMetadata(data);
      setTrimStart(0);
      setTrimEnd(data.duration || 60);
      if (data.formats?.length > 0) {
        setSelectedFormatId(data.formats[0].format_id);
      }
    } catch (err: any) {
      setError(err.message || "Could not read this video link. Please verify the URL.");
    } finally {
      setIsInspecting(false);
    }
  };

  const handleProcessDownload = async (customTrim = false) => {
    if (!metadata) return;
    setIsProcessing(true);
    setError(null);
    setDownloadSuccess(false);

    try {
      const payload = {
        url: url.trim(),
        format_id: selectedFormatId,
        start_time: customTrim ? trimStart : 0,
        end_time: customTrim && trimEnd > trimStart ? trimEnd : undefined,
        aspect_ratio: customTrim ? aspectRatio : "original",
        mute_audio: customTrim ? muteAudio : false,
        cookies_browser: cookiesBrowser !== "none" ? cookiesBrowser : undefined,
      };

      const res = await fetch("/api/downloader/process-edit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Download failed" }));
        const cleanMsg = (err.detail || "Download failed.")
          .replace(/\x1b\[[0-9;]*m/g, '')
          .replace(/\[0;[0-9;]*m/g, '')
          .replace(/ERROR:\s*/gi, '')
          .trim();
        throw new Error(cleanMsg);
      }

      const data = await res.json();
      if (data.download_url) {
        // Bypass Next.js dev proxy for potentially large file downloads when running on port 3000
        const directUrl =
          typeof window !== "undefined" && window.location.port === "3000"
            ? `${window.location.protocol}//${window.location.hostname}:8001${data.download_url}`
            : data.download_url;
        // Trigger direct native browser file download into Downloads folder
        const a = document.createElement("a");
        a.href = directUrl;
        a.setAttribute("download", data.filename || "video.mp4");
        document.body.appendChild(a);
        a.click();
        a.remove();

        setDownloadSuccess(true);
        setTimeout(() => setDownloadSuccess(false), 5000);
      }
    } catch (err: any) {
      setError(err.message || "Failed to download and edit video.");
    } finally {
      setIsProcessing(false);
    }
  };

  const formatSeconds = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${s < 10 ? "0" : ""}${s}`;
  };

  return (
    <div className="max-w-4xl mx-auto space-y-8 pb-16">
      {/* Page Header */}
      <div className="text-center space-y-3 pt-4">
        <div className="flex flex-wrap items-center justify-center gap-2.5">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#D4603A]/10 border border-[#D4603A]/20 text-[#D4603A] text-xs font-mono font-medium">
            <Download className="w-3.5 h-3.5" />
            Universal Web Video Downloader & Editor
          </div>
          <button
            type="button"
            onClick={handleUpdateEngine}
            disabled={isUpdatingEngine}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[#161616]/5 hover:bg-[#161616]/10 border border-[#161616]/10 text-[#161616] text-xs font-mono transition-all disabled:opacity-50"
            title="Check for and install yt-dlp downloader engine updates"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-[#D4603A] ${isUpdatingEngine ? "animate-spin" : ""}`} />
            {isUpdatingEngine ? "Updating Engine..." : "Update Downloader Engine"}
          </button>
        </div>
        {engineStatusMsg && (
          <div className="text-xs text-[#D4603A] font-medium animate-fade-in">
            {engineStatusMsg}
          </div>
        )}
        <h1 className="font-playfair text-3xl sm:text-4xl lg:text-5xl font-bold text-[#161616] tracking-tight">
          Download & Edit Any <span className="text-[#D4603A]">Video Link</span>
        </h1>
        <p className="text-xs sm:text-sm text-[#161616]/75 max-w-2xl mx-auto leading-relaxed">
          Paste any link from YouTube, Instagram, X/Twitter, TikTok, Facebook, Vimeo, or browser sites. Select your desired resolution, trim custom clips, or convert aspect ratios directly.
        </p>
      </div>

      {/* URL Input Form */}
      <div className="card-white p-6 space-y-4">
        <form onSubmit={handleInspect} className="space-y-3">
          <div className="flex flex-col sm:flex-row items-center gap-3">
            <div className="relative flex-1 w-full">
              <input
                type="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="Paste video URL (YouTube, Instagram, TikTok, X, Facebook, MP4)..."
                className="w-full px-4 py-3 pl-10 rounded-xl bg-[#FAF7F2] border border-[#E2DCCE] text-sm text-[#161616] placeholder:text-[#161616]/40 focus:ring-2 focus:ring-[#D4603A] outline-none"
              />
              <Search className="w-4 h-4 text-[#161616]/40 absolute left-3.5 top-1/2 -translate-y-1/2" />
            </div>

            <button
              type="submit"
              disabled={isInspecting || !url.trim()}
              className="w-full sm:w-auto px-6 py-3 rounded-xl bg-[#161616] hover:bg-[#D4603A] text-white text-xs sm:text-sm font-medium transition-all shadow-sm flex items-center justify-center gap-2 shrink-0 disabled:opacity-50"
            >
              {isInspecting ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin text-[#D4603A]" />
                  Inspecting...
                </>
              ) : (
                <>
                  <Video className="w-4 h-4 text-[#D4603A]" />
                  Inspect Video
                </>
              )}
            </button>
          </div>

          {/* Browser Cookies Selector for Bot Check / Verification */}
          <div className="flex flex-wrap items-center gap-2 pt-1 text-xs text-[#161616]/75">
            <span className="font-medium flex items-center gap-1.5 text-[#161616]">
              <Shield className="w-3.5 h-3.5 text-[#D4603A]" />
              Use cookies from browser:
            </span>
            <select
              value={cookiesBrowser}
              onChange={(e) => setCookiesBrowser(e.target.value)}
              className="px-2.5 py-1 rounded-lg bg-[#FAF7F2] border border-[#E2DCCE] text-xs text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
            >
              <option value="none">None (Standard)</option>
              <option value="edge">Microsoft Edge</option>
              <option value="chrome">Google Chrome</option>
              <option value="firefox">Mozilla Firefox</option>
              <option value="brave">Brave Browser</option>
            </select>
            <span className="text-[11px] text-[#737373]">
              (Optional: enables yt-dlp to inspect restricted videos or bypass bot verification)
            </span>
          </div>
        </form>

        {/* Actionable Error Banner with Expandable Technical Details */}
        {error && (
          <div className="p-4 bg-red-50 border border-red-200 rounded-xl space-y-2.5 text-xs text-red-800">
            <div className="flex items-start gap-2.5">
              <AlertCircle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
              <div className="flex-1 space-y-1">
                <div className="font-semibold text-red-900">{error}</div>
                {errorCategory === "bot_check" && (
                  <p className="text-[11px] text-red-700">
                    Next step: Try selecting your browser from <strong>&ldquo;Use cookies from browser&rdquo;</strong> above and click Inspect Video again.
                  </p>
                )}
                {errorCategory === "engine_outdated" && (
                  <p className="text-[11px] text-red-700">
                    Next step: Click <strong>&ldquo;Update Downloader Engine&rdquo;</strong> above to refresh extractors and challenge solvers.
                  </p>
                )}
                {errorCategory === "live_stream" && (
                  <p className="text-[11px] text-red-700">
                    Next step: Please wait until the live stream finishes and YouTube processes the on-demand recording.
                  </p>
                )}
                {errorCategory === "rate_limit" && (
                  <p className="text-[11px] text-red-700">
                    Next step: YouTube has temporarily rate-limited your IP. Wait 2-3 minutes before attempting another download.
                  </p>
                )}
              </div>
            </div>

            {technicalDetails && (
              <div className="pt-2 border-t border-red-200/60">
                <button
                  type="button"
                  onClick={() => setShowTechnicalDetails(!showTechnicalDetails)}
                  className="flex items-center gap-1.5 text-[11px] font-medium text-red-700 hover:text-red-900 transition-colors"
                >
                  {showTechnicalDetails ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  {showTechnicalDetails ? "Hide technical details" : "Show technical details (yt-dlp stderr)"}
                </button>
                {showTechnicalDetails && (
                  <pre className="mt-2 p-3 bg-red-950 text-red-100 rounded-lg text-[11px] font-mono whitespace-pre-wrap overflow-x-auto max-h-56 leading-relaxed">
                    {technicalDetails}
                  </pre>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Inspected Video Details & Studio Editor */}
      {metadata && (
        <div className="space-y-6">
          {/* Overview Info Card */}
          <div className="card-white p-6 flex flex-col sm:flex-row gap-6 items-start">
            {metadata.thumbnail && (
              <div className="relative w-full sm:w-48 aspect-video sm:aspect-auto rounded-xl overflow-hidden bg-black shrink-0 border border-[#E2DCCE]">
                <img
                  src={metadata.thumbnail}
                  alt={metadata.title}
                  className="w-full h-full object-cover"
                />
                <span className="absolute bottom-2 right-2 px-1.5 py-0.5 rounded bg-black/80 text-[10px] font-mono text-white">
                  {formatSeconds(metadata.duration)}
                </span>
              </div>
            )}

            <div className="flex-1 space-y-2">
              <h2 className="font-playfair text-lg sm:text-xl font-bold text-[#161616] leading-snug">
                {metadata.title}
              </h2>
              <p className="text-xs text-[#737373]">
                Creator: <span className="font-medium text-[#161616]">{metadata.uploader}</span> • Duration:{" "}
                <span className="font-mono">{formatSeconds(metadata.duration)}</span>
              </p>

              {/* Fast Full Video Download Button */}
              <div className="pt-2 flex flex-wrap items-center gap-3">
                <button
                  onClick={() => handleProcessDownload(false)}
                  disabled={isProcessing}
                  className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#D4603A] hover:bg-[#C0522E] text-white text-xs font-semibold shadow transition-all disabled:opacity-50"
                >
                  <Download className="w-3.5 h-3.5" />
                  {isProcessing ? "Downloading..." : "Download Full Video"}
                </button>
              </div>
            </div>
          </div>

          {/* Quick Studio Editor Section */}
          <div className="card-white p-6 sm:p-8 space-y-6">
            <div className="flex items-center justify-between border-b border-[#E2DCCE] pb-3">
              <span className="text-xs font-mono uppercase tracking-wider text-[#161616] font-bold flex items-center gap-2">
                <Scissors className="w-4 h-4 text-[#D4603A]" />
                In-Browser Quick Trim & Format Studio
              </span>
              <span className="badge-tag px-2 py-0.5 rounded bg-[#FAF7F2] border border-[#E2DCCE] text-[10px] text-[#737373]">
                Edit & Cut Online
              </span>
            </div>

            {/* Resolution Format Picker */}
            <div className="space-y-2">
              <label className="block text-xs font-mono uppercase text-[#737373]">
                1. Select Quality / Format
              </label>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2.5">
                {metadata.formats?.map((fmt) => (
                  <button
                    key={fmt.format_id}
                    type="button"
                    onClick={() => setSelectedFormatId(fmt.format_id)}
                    className={`p-3 rounded-xl border text-left transition-all ${
                      selectedFormatId === fmt.format_id
                        ? "border-[#D4603A] bg-[#D4603A]/5 shadow-sm"
                        : "border-[#E2DCCE] bg-[#FAF7F2] hover:border-[#161616]/30"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-[#161616]">{fmt.label}</span>
                      {fmt.is_audio_only && <Music className="w-3 h-3 text-[#D4603A]" />}
                    </div>
                    <span className="text-[10px] font-mono text-[#737373] block mt-1">
                      {fmt.filesize_mb ? `~${fmt.filesize_mb} MB` : fmt.resolution}
                    </span>
                  </button>
                ))}
              </div>
            </div>

            {/* Aspect Ratio Switcher */}
            <div className="space-y-2 pt-2 border-t border-[#E2DCCE]/60">
              <label className="block text-xs font-mono uppercase text-[#737373]">
                2. Output Aspect Ratio
              </label>
              <div className="grid grid-cols-3 gap-3 max-w-lg">
                <button
                  type="button"
                  onClick={() => setAspectRatio("original")}
                  className={`py-2 px-3 rounded-xl border text-xs font-medium transition-all ${
                    aspectRatio === "original"
                      ? "bg-[#161616] text-white border-[#161616]"
                      : "bg-[#FAF7F2] border-[#E2DCCE] text-[#161616]"
                  }`}
                >
                  Original Ratio
                </button>
                <button
                  type="button"
                  onClick={() => setAspectRatio("9:16")}
                  className={`py-2 px-3 rounded-xl border text-xs font-medium transition-all ${
                    aspectRatio === "9:16"
                      ? "bg-[#161616] text-white border-[#161616]"
                      : "bg-[#FAF7F2] border-[#E2DCCE] text-[#161616]"
                  }`}
                >
                  9:16 Vertical Reel
                </button>
                <button
                  type="button"
                  onClick={() => setAspectRatio("1:1")}
                  className={`py-2 px-3 rounded-xl border text-xs font-medium transition-all ${
                    aspectRatio === "1:1"
                      ? "bg-[#161616] text-white border-[#161616]"
                      : "bg-[#FAF7F2] border-[#E2DCCE] text-[#161616]"
                  }`}
                >
                  1:1 Square Feed
                </button>
              </div>
            </div>

            {/* Precision Trim Sliders */}
            <div className="space-y-4 pt-2 border-t border-[#E2DCCE]/60">
              <div className="flex items-center justify-between">
                <label className="text-xs font-mono uppercase text-[#737373]">
                  3. Precision Trim Handles
                </label>
                <span className="text-xs font-mono font-semibold text-[#D4603A]">
                  Selected Length: {formatSeconds(Math.max(0, trimEnd - trimStart))}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 bg-[#FAF7F2] p-4 rounded-xl border border-[#E2DCCE]">
                {/* Trim Start */}
                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs font-mono">
                    <span className="text-[#737373]">Start Time</span>
                    <span className="font-bold text-[#161616]">{formatSeconds(trimStart)}</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max={Math.max(1, trimEnd - 1)}
                    step="1"
                    value={trimStart}
                    onChange={(e) => setTrimStart(Number(e.target.value))}
                    className="w-full accent-[#D4603A] cursor-pointer"
                  />
                </div>

                {/* Trim End */}
                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs font-mono">
                    <span className="text-[#737373]">End Time</span>
                    <span className="font-bold text-[#161616]">{formatSeconds(trimEnd)}</span>
                  </div>
                  <input
                    type="range"
                    min={trimStart + 1}
                    max={Math.max(1, metadata.duration)}
                    step="1"
                    value={trimEnd}
                    onChange={(e) => setTrimEnd(Number(e.target.value))}
                    className="w-full accent-[#D4603A] cursor-pointer"
                  />
                </div>
              </div>
            </div>

            {/* Audio Toggle */}
            <div className="flex items-center justify-between pt-2">
              <label className="flex items-center gap-2 cursor-pointer select-none text-xs font-medium text-[#161616]">
                <input
                  type="checkbox"
                  checked={muteAudio}
                  onChange={(e) => setMuteAudio(e.target.checked)}
                  className="w-4 h-4 accent-[#D4603A] rounded cursor-pointer"
                />
                Mute Audio in exported clip
              </label>

              {downloadSuccess && (
                <span className="flex items-center gap-1.5 text-xs text-emerald-700 font-semibold animate-pulse">
                  <CheckCircle2 className="w-4 h-4" /> Download started! Check your downloads folder.
                </span>
              )}
            </div>

            {/* Render & Download Edited Clip Button */}
            <button
              onClick={() => handleProcessDownload(true)}
              disabled={isProcessing}
              className="w-full py-3.5 rounded-xl bg-[#161616] hover:bg-[#D4603A] text-white font-medium text-sm flex items-center justify-center gap-2 shadow-md hover:shadow-lg transition-all disabled:opacity-50"
            >
              {isProcessing ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin text-[#D4603A]" />
                  Trimming & Rendering Selected Segment...
                </>
              ) : (
                <>
                  <Download className="w-4 h-4" />
                  Render & Download Edited Clip
                </>
              )}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
