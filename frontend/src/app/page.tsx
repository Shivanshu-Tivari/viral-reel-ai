"use client";

import { useState, useEffect, useRef, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Link as LinkIcon,
  UploadCloud,
  Sparkles,
  TrendingUp,
  Settings2,
  Video,
  Languages,
  Layers,
  Clock,
  ShieldCheck,
  AlertCircle,
  CheckCircle2,
  Sliders,
  RefreshCw,
} from "lucide-react";
import { createJob, uploadVideoFile, createJobFromUpload, getSupportedLanguages, estimateSplitParts } from "@/lib/api";
import { LanguageOption, SplitPartsEstimate } from "@/lib/types";

function parseTimeToSeconds(val: string): number | null {
  const trimmed = val.trim();
  if (!trimmed) return null;
  if (trimmed.includes(":")) {
    const parts = trimmed.split(":").map((p) => Number(p));
    if (parts.some((n) => Number.isNaN(n) || n < 0)) return null;
    if (parts.length === 2) return parts[0] * 60 + parts[1];
    if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
    return null;
  }
  const num = Number(trimmed);
  return Number.isNaN(num) || num < 0 ? null : num;
}

function formatSecLabel(sec: number): string {
  const s = Math.round(sec);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) return `${h}:${m.toString().padStart(2, "0")}:${r.toString().padStart(2, "0")}`;
  return `${m}:${r.toString().padStart(2, "0")}`;
}

function HomeContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  // Creation mode: 'split_parts' (default) vs 'ai_moments'
  const [creationMode, setCreationMode] = useState<"split_parts" | "ai_moments">(
    searchParams?.get("trend") ? "ai_moments" : "split_parts"
  );

  // Input Mode: link vs upload
  const [mode, setMode] = useState<"link" | "upload">("link");
  const [url, setUrl] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadedDuration, setUploadedDuration] = useState<number | null>(null);

  // Configuration options
  const [languages, setLanguages] = useState<LanguageOption[]>([]);
  const [selectedLanguage, setSelectedLanguage] = useState("original");
  const [subtitleScript, setSubtitleScript] = useState<"auto" | "hinglish" | "english" | "original" | "off">("auto");
  const [subtitlePosition, setSubtitlePosition] = useState<"bottom" | "below_video" | "middle" | "top">("bottom");
  const [spokenLanguage, setSpokenLanguage] = useState<string>("auto");
  const [resolution, setResolution] = useState("1080x1920");
  const [enableSubtitles, setEnableSubtitles] = useState(true);
  const [showPartLabel, setShowPartLabel] = useState(true);

  // Split Part Length controls (30 to 50s default for split_parts)
  const [clipDurationPreset, setClipDurationPreset] = useState<"30-50" | "30-60" | "15-30" | "60-90" | "custom">("30-50");
  const [minClipDuration, setMinClipDuration] = useState(30);
  const [maxClipDuration, setMaxClipDuration] = useState(50);

  // Range & safety controls for Split Parts
  const [rangeMode, setRangeMode] = useState<"whole" | "custom">("whole");
  const [rangeStartStr, setRangeStartStr] = useState("0:00");
  const [rangeEndStr, setRangeEndStr] = useState("");
  const [maxParts, setMaxParts] = useState<number>(30);
  const [confirmOverLimit, setConfirmOverLimit] = useState(false);

  // Live part estimate
  const [partsEstimate, setPartsEstimate] = useState<SplitPartsEstimate | null>(null);
  const [isEstimating, setIsEstimating] = useState(false);

  // Clip count controls (AI moments mode only)
  const [clipCountMode, setClipCountMode] = useState<"auto" | "3" | "5" | "10" | "15" | "20" | "custom">("auto");
  const [customClipCount, setCustomClipCount] = useState<number>(5);

  const [cropMode, setCropMode] = useState("auto_face");
  const [trendMode, setTrendMode] = useState(true);
  const [enableAiUpscale, setEnableAiUpscale] = useState(false);
  const [forceFresh, setForceFresh] = useState(false);

  // Pre-filled trend parameter from Trending page
  const targetTrendId = searchParams?.get("trend");
  const targetTrendTopic = searchParams?.get("topic");

  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getSupportedLanguages().then(setLanguages).catch(() => {});
  }, []);

  // Read local video duration in browser when a file is dropped/selected
  useEffect(() => {
    if (!uploadFile) {
      setUploadedDuration(null);
      return;
    }
    const vid = document.createElement("video");
    vid.preload = "metadata";
    const objUrl = URL.createObjectURL(uploadFile);
    vid.src = objUrl;
    vid.onloadedmetadata = () => {
      if (vid.duration && Number.isFinite(vid.duration)) {
        setUploadedDuration(vid.duration);
      }
      URL.revokeObjectURL(objUrl);
    };
    vid.onerror = () => URL.revokeObjectURL(objUrl);
  }, [uploadFile]);

  const parsedRangeStart = rangeMode === "custom" ? parseTimeToSeconds(rangeStartStr) : null;
  const parsedRangeEnd = rangeMode === "custom" ? parseTimeToSeconds(rangeEndStr) : null;

  // Estimate parts automatically when URL/file or part settings change in split_parts mode
  useEffect(() => {
    if (creationMode !== "split_parts") return;
    const hasLink = mode === "link" && url.trim().startsWith("http");
    const hasFileDur = mode === "upload" && uploadedDuration && uploadedDuration > 0;
    if (!hasLink && !hasFileDur) {
      setPartsEstimate(null);
      return;
    }

    const timer = setTimeout(async () => {
      setIsEstimating(true);
      try {
        const est = await estimateSplitParts({
          url: mode === "link" ? url.trim() : undefined,
          duration: mode === "upload" ? (uploadedDuration || undefined) : undefined,
          min_clip_duration: minClipDuration,
          max_clip_duration: maxClipDuration,
          range_start: parsedRangeStart,
          range_end: parsedRangeEnd,
        });
        setPartsEstimate(est);
      } catch {
        setPartsEstimate(null);
      } finally {
        setIsEstimating(false);
      }
    }, 600);

    return () => clearTimeout(timer);
  }, [creationMode, mode, url, uploadedDuration, minClipDuration, maxClipDuration, rangeMode, rangeStartStr, rangeEndStr]);

  // Reset confirmation whenever estimate changes
  useEffect(() => {
    setConfirmOverLimit(false);
  }, [partsEstimate?.num_parts, maxParts]);

  const handleCreationModeSwitch = (nextMode: "split_parts" | "ai_moments") => {
    setCreationMode(nextMode);
    if (nextMode === "split_parts") {
      setClipDurationPreset("30-50");
      setMinClipDuration(30);
      setMaxClipDuration(50);
    } else {
      setClipDurationPreset("30-60");
      setMinClipDuration(30);
      setMaxClipDuration(60);
    }
  };

  const handleDurationPresetChange = (preset: "30-50" | "30-60" | "15-30" | "60-90" | "custom") => {
    setClipDurationPreset(preset);
    if (preset === "30-50") {
      setMinClipDuration(30);
      setMaxClipDuration(50);
    } else if (preset === "30-60") {
      setMinClipDuration(30);
      setMaxClipDuration(60);
    } else if (preset === "15-30") {
      setMinClipDuration(15);
      setMaxClipDuration(30);
    } else if (preset === "60-90") {
      setMinClipDuration(60);
      setMaxClipDuration(90);
    }
  };

  const effectiveNumClips = clipCountMode === "auto" ? null : (clipCountMode === "custom" ? customClipCount : Number(clipCountMode));

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      setUploadFile(e.dataTransfer.files[0]);
      setMode("upload");
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (creationMode === "split_parts" && partsEstimate && partsEstimate.num_parts > maxParts && !confirmOverLimit) {
      setError(
        `This will create ${partsEstimate.num_parts} parts, which exceeds your Max Parts setting (${maxParts}). Please set an Analyze Range, raise Max Parts, or confirm below.`
      );
      return;
    }

    setIsLoading(true);

    try {
      if (mode === "link") {
        if (!url.trim()) {
          throw new Error("Please paste a valid video URL.");
        }
        const job = await createJob({
          url: url.trim(),
          creation_mode: creationMode,
          target_language: selectedLanguage,
          subtitle_script: subtitleScript,
          subtitle_position: subtitlePosition,
          spoken_language: spokenLanguage !== "auto" ? spokenLanguage : null,
          enable_subtitles: subtitleScript !== "off" && (creationMode === "split_parts" ? enableSubtitles : true),
          show_part_label: creationMode === "split_parts" ? showPartLabel : false,
          resolution,
          fps: 30,
          min_clip_duration: minClipDuration,
          max_clip_duration: maxClipDuration,
          clip_count_mode: creationMode === "ai_moments" ? (clipCountMode === "auto" ? "auto" : "custom") : "auto",
          num_clips: creationMode === "ai_moments" ? effectiveNumClips : null,
          max_parts: maxParts,
          range_start: creationMode === "split_parts" ? parsedRangeStart : null,
          range_end: creationMode === "split_parts" ? parsedRangeEnd : null,
          crop_mode: cropMode,
          enable_trend_mode: creationMode === "ai_moments" ? trendMode : false,
          target_trend_id: creationMode === "ai_moments" ? (targetTrendId || undefined) : undefined,
          enable_ai_upscale: enableAiUpscale,
          force_fresh: forceFresh,
        });
        router.push(`/processing/${job.job_id}`);
      } else {
        if (!uploadFile) {
          throw new Error("Please select a video file to upload (up to 2 GB).");
        }
        const uploaded = await uploadVideoFile(uploadFile);

        const formData = new FormData();
        formData.append("source_file", uploaded.source_file);
        formData.append("creation_mode", creationMode);
        formData.append("target_language", selectedLanguage);
        formData.append("subtitle_script", subtitleScript);
        formData.append("subtitle_position", subtitlePosition);
        if (spokenLanguage !== "auto") {
          formData.append("spoken_language", spokenLanguage);
        }
        formData.append("enable_subtitles", (subtitleScript !== "off" && (creationMode === "split_parts" ? enableSubtitles : true)).toString());
        formData.append("show_part_label", (creationMode === "split_parts" ? showPartLabel : false).toString());
        formData.append("resolution", resolution);
        formData.append("fps", "30");
        formData.append("min_clip_duration", minClipDuration.toString());
        formData.append("max_clip_duration", maxClipDuration.toString());
        formData.append("clip_count_mode", creationMode === "ai_moments" ? (clipCountMode === "auto" ? "auto" : "custom") : "auto");
        if (creationMode === "ai_moments" && effectiveNumClips !== null) {
          formData.append("num_clips", effectiveNumClips.toString());
        }
        formData.append("max_parts", maxParts.toString());
        if (creationMode === "split_parts" && parsedRangeStart !== null) {
          formData.append("range_start", parsedRangeStart.toString());
        }
        if (creationMode === "split_parts" && parsedRangeEnd !== null) {
          formData.append("range_end", parsedRangeEnd.toString());
        }
        formData.append("crop_mode", cropMode);
        formData.append("enable_trend_mode", (creationMode === "ai_moments" ? trendMode : false).toString());
        if (creationMode === "ai_moments" && targetTrendId) formData.append("target_trend_id", targetTrendId);
        formData.append("enable_ai_upscale", enableAiUpscale.toString());
        formData.append("force_fresh", forceFresh.toString());

        const job = await createJobFromUpload(formData);
        router.push(`/processing/${job.job_id}`);
      }
    } catch (err: any) {
      setError(err.message || "An unexpected error occurred.");
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-10 max-w-4xl mx-auto">
      {/* Hero Header */}
      <div className="text-center space-y-4 pt-4">
        <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#D4603A]/10 border border-[#D4603A]/20 text-[#D4603A] text-xs font-mono font-medium">
          <Sparkles className="w-3.5 h-3.5" />
          AI Vertical Video Studio
        </div>
        <h1 className="font-playfair text-4xl sm:text-5xl lg:text-6xl font-bold text-[#161616] tracking-tight">
          Turn Any Video into <span className="text-[#D4603A] italic">Viral Shorts</span>
        </h1>
        <p className="text-sm sm:text-base text-[#161616]/75 max-w-2xl mx-auto leading-relaxed">
          Extract high-retention moments, apply active face tracking, generate TikTok-style word captions in 50+ languages, and package with current viral trend signals.
        </p>
      </div>

      {/* Legal & Safety Notice */}
      <div className="p-4 bg-[#FAF7F2] border border-[#E2DCCE] rounded-xl flex items-start gap-3 shadow-sm">
        <ShieldCheck className="w-5 h-5 text-[#D4603A] shrink-0 mt-0.5" />
        <div className="text-xs text-[#161616]/80 leading-relaxed">
          <span className="font-semibold text-[#161616]">Creator Terms & Safety:</span> Only use videos you own or have permission to use. Always credit the original creator. DRM-protected content and private login walls are not bypassed.
        </div>
      </div>

      {/* Trend Mode Banner if triggered from Trending page */}
      {targetTrendTopic && (
        <div className="p-4 bg-amber-50 border border-amber-200 rounded-xl flex items-center justify-between shadow-sm">
          <div className="flex items-center gap-2.5 text-xs text-amber-900">
            <TrendingUp className="w-4 h-4 text-[#D4603A]" />
            <span>
              Targeting active trend: <strong className="font-semibold">{targetTrendTopic}</strong>
            </span>
          </div>
          <button
            onClick={() => router.push("/")}
            className="text-[11px] font-mono text-amber-800 hover:underline"
          >
            Clear Trend
          </button>
        </div>
      )}

      {/* Main Creation Card */}
      <div className="card-white p-6 sm:p-8 space-y-6">
        {/* Tab Switcher */}
        <div className="flex items-center gap-2 p-1.5 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] max-w-md mx-auto">
          <button
            type="button"
            onClick={() => setMode("link")}
            className={`flex-1 flex items-center justify-center gap-2 py-2 rounded-lg text-xs font-medium transition-all ${
              mode === "link"
                ? "bg-[#161616] text-white shadow-sm"
                : "text-[#161616]/70 hover:text-[#161616]"
            }`}
          >
            <LinkIcon className="w-3.5 h-3.5" />
            Paste Video URL
          </button>
          <button
            type="button"
            onClick={() => setMode("upload")}
            className={`flex-1 flex items-center justify-center gap-2 py-2 rounded-lg text-xs font-medium transition-all ${
              mode === "upload"
                ? "bg-[#161616] text-white shadow-sm"
                : "text-[#161616]/70 hover:text-[#161616]"
            }`}
          >
            <UploadCloud className="w-3.5 h-3.5" />
            Upload File (up to 2 GB)
          </button>
        </div>

        {/* Input Area */}
        {mode === "link" ? (
          <div className="space-y-2">
            <div className="relative">
              <input
                type="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="Paste YouTube, Instagram, X/Twitter, Vimeo, or MP4 link..."
                className="w-full px-4 py-3.5 pl-11 rounded-xl bg-[#FAF7F2] border border-[#E2DCCE] text-sm text-[#161616] placeholder:text-[#161616]/40 focus:ring-2 focus:ring-[#D4603A] focus:border-transparent outline-none transition-all shadow-inner"
              />
              <Video className="w-5 h-5 text-[#161616]/40 absolute left-3.5 top-1/2 -translate-y-1/2" />
            </div>
            <p className="text-[11px] font-mono text-[#737373] px-1">
              Supports: YouTube (regular & Shorts), Instagram Reels, X / Twitter videos, Vimeo, Direct MP4.
            </p>
          </div>
        ) : (
          <div
            onDragOver={handleDragOver}
            onDrop={handleDrop}
            className="border-2 border-dashed border-[#E2DCCE] hover:border-[#D4603A]/60 rounded-xl p-8 text-center bg-[#FAF7F2] transition-colors cursor-pointer"
            onClick={() => document.getElementById("file-input")?.click()}
          >
            <input
              id="file-input"
              type="file"
              accept="video/mp4,video/quicktime,video/webm,video/mkv"
              className="hidden"
              onChange={(e) => {
                if (e.target.files && e.target.files[0]) {
                  setUploadFile(e.target.files[0]);
                }
              }}
            />
            <div className="flex flex-col items-center gap-3">
              <div className="w-12 h-12 rounded-full bg-[#D4603A]/10 text-[#D4603A] flex items-center justify-center">
                <UploadCloud className="w-6 h-6" />
              </div>
              {uploadFile ? (
                <div className="space-y-1">
                  <p className="text-sm font-semibold text-[#161616]">{uploadFile.name}</p>
                  <p className="text-xs font-mono text-[#737373]">
                    {(uploadFile.size / (1024 * 1024)).toFixed(1)} MB
                  </p>
                </div>
              ) : (
                <>
                  <p className="text-sm font-semibold text-[#161616]">
                    Click or drag & drop video file here
                  </p>
                  <p className="text-xs text-[#737373]">
                    MP4, MOV, WEBM, MKV supported up to 2 GB
                  </p>
                </>
              )}
            </div>
          </div>
        )}

        {/* Studio Options Row */}
        <div className="pt-4 border-t border-[#E2DCCE] space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="flex items-center gap-2 text-xs font-mono uppercase tracking-wider text-[#161616] font-bold">
              <Sliders className="w-3.5 h-3.5 text-[#D4603A]" />
              Studio Export Configuration
            </span>

            {/* Trend Mode Toggle (AI Moments mode only) */}
            {creationMode === "ai_moments" && (
              <label className="flex items-center gap-2 cursor-pointer select-none">
                <span className="text-xs font-medium text-[#161616]">Trend Mode</span>
                <input
                  type="checkbox"
                  checked={trendMode}
                  onChange={(e) => setTrendMode(e.target.checked)}
                  className="w-4 h-4 accent-[#D4603A] rounded cursor-pointer"
                />
              </label>
            )}
          </div>

          {/* MODE SELECTOR: Split Whole Video (Default) vs AI Moments */}
          <div className="p-3.5 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] space-y-2.5">
            <span className="block text-xs font-mono uppercase tracking-wider text-[#161616] font-bold">
              Mode
            </span>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={() => handleCreationModeSwitch("split_parts")}
                className={`p-3 rounded-xl border text-left transition-all ${
                  creationMode === "split_parts"
                    ? "bg-[#161616] text-white border-[#161616] shadow-sm"
                    : "bg-white text-[#161616] border-[#E2DCCE] hover:border-[#D4603A]"
                }`}
              >
                <div className="text-xs font-semibold flex items-center justify-between">
                  <span>Split whole video into parts</span>
                  <span className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                    creationMode === "split_parts" ? "bg-[#D4603A] text-white" : "bg-[#FAF7F2] text-[#737373]"
                  }`}>
                    Default
                  </span>
                </div>
                <p className={`text-[11px] mt-1 ${
                  creationMode === "split_parts" ? "text-white/75" : "text-[#737373]"
                }`}>
                  Cuts consecutive Part 1, Part 2, Part 3... covering the full video with zero gaps.
                </p>
              </button>

              <button
                type="button"
                onClick={() => handleCreationModeSwitch("ai_moments")}
                className={`p-3 rounded-xl border text-left transition-all ${
                  creationMode === "ai_moments"
                    ? "bg-[#161616] text-white border-[#161616] shadow-sm"
                    : "bg-white text-[#161616] border-[#E2DCCE] hover:border-[#D4603A]"
                }`}
              >
                <div className="text-xs font-semibold flex items-center justify-between">
                  <span>Find best moments (AI)</span>
                  <Sparkles className="w-3.5 h-3.5 text-[#D4603A]" />
                </div>
                <p className={`text-[11px] mt-1 ${
                  creationMode === "ai_moments" ? "text-white/75" : "text-[#737373]"
                }`}>
                  Uses AI virality analysis & trend signals to pick standalone highlight hooks.
                </p>
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {/* Subtitle Script & Position */}
            <div>
              <label className="block text-xs font-mono text-[#737373] mb-1">
                Subtitle Script &amp; Position
              </label>
              <div className="flex gap-1.5">
                <select
                  value={subtitleScript}
                  onChange={(e) => {
                    const v = e.target.value as "auto" | "hinglish" | "english" | "original" | "off";
                    setSubtitleScript(v);
                    setEnableSubtitles(v !== "off");
                  }}
                  className="w-1/2 text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-2 py-2 text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
                >
                  <option value="auto">Auto (rec.)</option>
                  <option value="hinglish">Hinglish</option>
                  <option value="english">English</option>
                  <option value="original">Original script</option>
                  <option value="off">Off</option>
                </select>
                <select
                  value={subtitlePosition}
                  onChange={(e) => setSubtitlePosition(e.target.value as "bottom" | "below_video" | "middle" | "top")}
                  disabled={subtitleScript === "off"}
                  className="w-1/2 text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-2 py-2 text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none disabled:opacity-50"
                  title="Subtitle vertical position"
                >
                  <option value="bottom">Bottom (15% safe)</option>
                  <option value="below_video">Below video</option>
                  <option value="middle">Middle</option>
                  <option value="top">Top</option>
                </select>
              </div>
            </div>

            {/* Spoken Language (Optional Override) + Target Translation */}
            <div>
              <label className="block text-xs font-mono text-[#737373] mb-1">
                Spoken Audio / Target Language
              </label>
              <div className="flex gap-1.5">
                <select
                  value={spokenLanguage}
                  onChange={(e) => setSpokenLanguage(e.target.value)}
                  className="w-1/2 text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-2 py-2 text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
                  title="Audio language detection (default: multi-chunk auto-detect)"
                >
                  <option value="auto">Auto-detect</option>
                  <option value="en">English audio</option>
                  <option value="hi">Hindi audio</option>
                  <option value="es">Spanish audio</option>
                  <option value="fr">French audio</option>
                  <option value="de">German audio</option>
                </select>
                <select
                  value={selectedLanguage}
                  onChange={(e) => setSelectedLanguage(e.target.value)}
                  disabled={subtitleScript === "off"}
                  className="w-1/2 text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-2 py-2 text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none disabled:opacity-50"
                  title="Optional subtitle translation target"
                >
                  {languages.map((l) => (
                    <option key={l.code} value={l.code}>
                      {l.code === "original" ? "Auto / Keep" : l.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Export Resolution */}
            <div>
              <label className="block text-xs font-mono text-[#737373] mb-1">
                Resolution
              </label>
              <select
                value={resolution}
                onChange={(e) => setResolution(e.target.value)}
                className="w-full text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-3 py-2 text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
              >
                <option value="1080x1920">1080x1920 (Full HD Recommended)</option>
                <option value="720x1280">720x1280 (Fast 720p)</option>
                <option value="2160x3840">2160x3840 (Ultra HD 4K)</option>
              </select>
            </div>

            {/* Layout / Crop Mode */}
            <div>
              <label className="block text-xs font-mono text-[#737373] mb-1">
                Layout / Crop Mode
              </label>
              <select
                value={cropMode}
                onChange={(e) => setCropMode(e.target.value)}
                className="w-full text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-3 py-2 text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
              >
                <option value="auto_face">Auto (Face crop when 1 face, Blurred otherwise)</option>
                <option value="face_crop">Face crop (Speaker zoom &amp; crop)</option>
                <option value="blur_background">Blurred background</option>
                <option value="split">Split (Vertical top/bottom stacked)</option>
              </select>
            </div>
          </div>

          {/* PART LENGTH / CLIP LENGTH CONTROL */}
          <div className="p-4 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono uppercase tracking-wider text-[#161616] font-bold flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-[#D4603A]" />
                {creationMode === "split_parts" ? "Part Length" : "Clip Length"}: {minClipDuration} - {maxClipDuration}s
              </span>
              <span className="text-[11px] font-mono text-[#737373]">
                {creationMode === "split_parts" ? "Cut snapped to nearest pause/sentence (±5s)" : "Target range"}
              </span>
            </div>

            <div className="flex flex-wrap gap-2">
              {creationMode === "split_parts" ? (
                <button
                  type="button"
                  onClick={() => handleDurationPresetChange("30-50")}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                    clipDurationPreset === "30-50"
                      ? "bg-[#D4603A] text-white shadow-sm"
                      : "bg-white border border-[#E2DCCE] text-[#161616] hover:border-[#D4603A]"
                  }`}
                >
                  30-50 s (default)
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => handleDurationPresetChange("30-60")}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                    clipDurationPreset === "30-60"
                      ? "bg-[#D4603A] text-white shadow-sm"
                      : "bg-white border border-[#E2DCCE] text-[#161616] hover:border-[#D4603A]"
                  }`}
                >
                  30-60 s (default, recommended)
                </button>
              )}
              <button
                type="button"
                onClick={() => handleDurationPresetChange("15-30")}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                  clipDurationPreset === "15-30"
                    ? "bg-[#D4603A] text-white shadow-sm"
                    : "bg-white border border-[#E2DCCE] text-[#161616] hover:border-[#D4603A]"
                }`}
              >
                15-30 s
              </button>
              <button
                type="button"
                onClick={() => handleDurationPresetChange("60-90")}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                  clipDurationPreset === "60-90"
                    ? "bg-[#D4603A] text-white shadow-sm"
                    : "bg-white border border-[#E2DCCE] text-[#161616] hover:border-[#D4603A]"
                }`}
              >
                60-90 s
              </button>
              <button
                type="button"
                onClick={() => handleDurationPresetChange("custom")}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                  clipDurationPreset === "custom"
                    ? "bg-[#D4603A] text-white shadow-sm"
                    : "bg-white border border-[#E2DCCE] text-[#161616] hover:border-[#D4603A]"
                }`}
              >
                Custom Range
              </button>
            </div>

            {clipDurationPreset === "custom" && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
                <div>
                  <div className="flex justify-between text-xs font-mono text-[#737373] mb-1">
                    <span>Min Duration: {minClipDuration}s</span>
                  </div>
                  <input
                    type="range"
                    min="10"
                    max="90"
                    value={minClipDuration}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      setMinClipDuration(val);
                      if (val > maxClipDuration) setMaxClipDuration(val + 5);
                    }}
                    className="w-full accent-[#D4603A] cursor-pointer"
                  />
                </div>
                <div>
                  <div className="flex justify-between text-xs font-mono text-[#737373] mb-1">
                    <span>Max Duration: {maxClipDuration}s</span>
                  </div>
                  <input
                    type="range"
                    min="15"
                    max="180"
                    value={maxClipDuration}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      setMaxClipDuration(val);
                      if (val < minClipDuration) setMinClipDuration(val - 5);
                    }}
                    className="w-full accent-[#D4603A] cursor-pointer"
                  />
                </div>
              </div>
            )}
          </div>

          {/* SPLIT MODE CONTROLS: Analyze Range, Part 1/N Badge, Max Parts, & Live Estimate */}
          {creationMode === "split_parts" && (
            <div className="p-4 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] space-y-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-mono uppercase tracking-wider text-[#161616] font-bold flex items-center gap-1.5">
                  <Layers className="w-3.5 h-3.5 text-[#D4603A]" />
                  Analyze Range &amp; Part Labels
                </span>
                <label className="flex items-center gap-2 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={showPartLabel}
                    onChange={(e) => setShowPartLabel(e.target.checked)}
                    className="w-4 h-4 accent-[#D4603A] rounded cursor-pointer"
                  />
                  <span className="text-xs font-medium text-[#161616]">Show Part 1/N label</span>
                </label>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
                <div>
                  <label className="block text-[11px] font-mono text-[#737373] mb-1">
                    Analyze Range
                  </label>
                  <select
                    value={rangeMode}
                    onChange={(e) => setRangeMode(e.target.value as "whole" | "custom")}
                    className="w-full text-xs bg-white border border-[#E2DCCE] rounded-lg px-3 py-2 text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
                  >
                    <option value="whole">Whole video</option>
                    <option value="custom">Custom Start to End</option>
                  </select>
                </div>

                {rangeMode === "custom" && (
                  <>
                    <div>
                      <label className="block text-[11px] font-mono text-[#737373] mb-1">
                        Start (MM:SS or sec)
                      </label>
                      <input
                        type="text"
                        value={rangeStartStr}
                        onChange={(e) => setRangeStartStr(e.target.value)}
                        placeholder="0:00"
                        className="w-full text-xs bg-white border border-[#E2DCCE] rounded-lg px-3 py-2 font-mono text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-mono text-[#737373] mb-1">
                        End (MM:SS or blank=end)
                      </label>
                      <input
                        type="text"
                        value={rangeEndStr}
                        onChange={(e) => setRangeEndStr(e.target.value)}
                        placeholder={partsEstimate?.duration ? formatSecLabel(partsEstimate.duration) : "10:00"}
                        className="w-full text-xs bg-white border border-[#E2DCCE] rounded-lg px-3 py-2 font-mono text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
                      />
                    </div>
                  </>
                )}

                <div>
                  <label className="block text-[11px] font-mono text-[#737373] mb-1">
                    Max parts (safety limit)
                  </label>
                  <input
                    type="number"
                    min="1"
                    max="100"
                    value={maxParts}
                    onChange={(e) => setMaxParts(Math.max(1, Math.min(100, Number(e.target.value) || 30)))}
                    className="w-full text-xs bg-white border border-[#E2DCCE] rounded-lg px-3 py-2 font-mono text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
                  />
                </div>
              </div>

              {/* Pre-start Estimate Preview */}
              {isEstimating && (
                <div className="flex items-center gap-2 text-xs font-mono text-[#737373]">
                  <RefreshCw className="w-3.5 h-3.5 animate-spin text-[#D4603A]" />
                  Calculating part count from video duration...
                </div>
              )}

              {!isEstimating && partsEstimate && (
                <div className={`p-3 rounded-lg border text-xs space-y-2 ${
                  partsEstimate.num_parts > maxParts
                    ? "bg-amber-50 border-amber-300 text-amber-950"
                    : "bg-white border-[#E2DCCE] text-[#161616]"
                }`}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold">
                      This will create {partsEstimate.num_parts} {partsEstimate.num_parts === 1 ? "part" : "parts"}
                      {partsEstimate.duration ? ` (video length: ${formatSecLabel(partsEstimate.duration)})` : ""}
                    </span>
                    <span className="font-mono text-[11px] text-[#737373]">
                      Est. time: ~{partsEstimate.estimated_minutes} min
                    </span>
                  </div>
                  {partsEstimate.short_video && (
                    <p className="text-[11px] text-[#737373]">
                      Note: Selected duration ({Math.round(partsEstimate.span_seconds)}s) is shorter than {minClipDuration}s, so 1 single clip will be made.
                    </p>
                  )}
                  {partsEstimate.num_parts > maxParts && (
                    <div className="pt-1 space-y-1.5 border-t border-amber-200">
                      <p className="text-[11px] text-amber-900">
                        <strong>Safety notice:</strong> {partsEstimate.num_parts} parts exceeds your Max parts limit ({maxParts}). Pick a shorter Analyze Range above, raise Max parts, or confirm below:
                      </p>
                      <label className="flex items-center gap-2 cursor-pointer text-[11px] font-semibold text-amber-950">
                        <input
                          type="checkbox"
                          checked={confirmOverLimit}
                          onChange={(e) => setConfirmOverLimit(e.target.checked)}
                          className="w-3.5 h-3.5 accent-[#D4603A]"
                        />
                        Confirm splitting into up to {maxParts} parts (or adjust Max parts above)
                      </label>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* NUMBER OF CLIPS CONTROL (AI Moments mode only) */}
          {creationMode === "ai_moments" && (
          <div className="p-4 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono uppercase tracking-wider text-[#161616] font-bold flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-[#D4603A]" />
                Number of Clips
              </span>
              <span className="text-[11px] font-mono text-[#737373]">
                {clipCountMode === "auto" ? "Auto (Video Duration Driven)" : `${effectiveNumClips} clips target`}
              </span>
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => setClipCountMode("auto")}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                  clipCountMode === "auto"
                    ? "bg-[#161616] text-white shadow-sm"
                    : "bg-white border border-[#E2DCCE] text-[#161616] hover:border-[#D4603A]"
                }`}
              >
                Auto (Default)
              </button>
              {(["3", "5", "10", "15", "20"] as const).map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => setClipCountMode(preset)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                    clipCountMode === preset
                      ? "bg-[#161616] text-white shadow-sm"
                      : "bg-white border border-[#E2DCCE] text-[#161616] hover:border-[#D4603A]"
                  }`}
                >
                  {preset} Clips
                </button>
              ))}
              <button
                type="button"
                onClick={() => setClipCountMode("custom")}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                  clipCountMode === "custom"
                    ? "bg-[#161616] text-white shadow-sm"
                    : "bg-white border border-[#E2DCCE] text-[#161616] hover:border-[#D4603A]"
                }`}
              >
                Custom (1-50)
              </button>
            </div>

            {clipCountMode === "auto" && (
              <p className="text-[11px] text-[#737373] leading-relaxed">
                <strong>Auto Mode Rules:</strong> &lt;10 mins = 3 clips min • 10-60 mins = 5 clips min • 1+ hours = at least 5 clips + 1 per each 15 mins (e.g. 2 hrs = 9 clips, 10 hrs = up to 30 clips).
              </p>
            )}

            {clipCountMode === "custom" && (
              <div className="flex items-center gap-3 pt-1">
                <span className="text-xs font-mono text-[#161616]">Target Count:</span>
                <input
                  type="number"
                  min="1"
                  max="50"
                  value={customClipCount}
                  onChange={(e) => setCustomClipCount(Math.max(1, Math.min(50, Number(e.target.value) || 1)))}
                  className="w-24 text-xs bg-white border border-[#E2DCCE] rounded-lg px-3 py-1.5 font-mono text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
                />
                <span className="text-[11px] text-[#737373]">Enter between 1 and 50 clips</span>
              </div>
            )}

            {/* Estimated extra time notice for high clip count */}
            {effectiveNumClips !== null && effectiveNumClips >= 10 && (
              <div className="flex items-center gap-2 p-2.5 bg-amber-50 rounded-lg border border-amber-200 text-xs text-amber-900">
                <Clock className="w-4 h-4 text-amber-700 shrink-0" />
                <span>
                  <strong>High clip count:</strong> You asked for {effectiveNumClips} clips. Estimated processing time: ~{Math.round(effectiveNumClips * 0.7)} - {Math.round(effectiveNumClips * 1.2)} minutes.
                </span>
              </div>
            )}
          </div>
          )}

          {/* Force fresh analysis checkbox */}
          <div className="flex items-center justify-between p-3.5 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE]">
            <div className="space-y-0.5 pr-4">
              <label htmlFor="forceFresh" className="text-xs font-semibold text-[#161616] cursor-pointer flex items-center gap-1.5">
                <RefreshCw className="w-3.5 h-3.5 text-[#D4603A]" />
                Force fresh analysis (ignore cache)
              </label>
              <p className="text-[11px] text-[#737373]">
                Forces a completely fresh AI extraction pass and bypasses any previously cached results for this video link.
              </p>
            </div>
            <input
              id="forceFresh"
              type="checkbox"
              checked={forceFresh}
              onChange={(e) => setForceFresh(e.target.checked)}
              className="w-4 h-4 accent-[#D4603A] rounded cursor-pointer shrink-0"
            />
          </div>

          {/* 4K Resolution & AI Upscale Honest Notice */}
          {resolution === "2160x3840" && (
            <div className="p-3 bg-amber-50 rounded-xl border border-amber-200 text-xs text-amber-900 space-y-2">
              <div className="flex items-start gap-2">
                <AlertCircle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                <p>
                  <strong>Honest Notice on 4K Export:</strong> 4K output will only deliver authentic 4K sharpness if your source video was recorded in 4K or higher. Upscaling cannot add real camera detail.
                </p>
              </div>
              <label className="flex items-center gap-2 cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={enableAiUpscale}
                  onChange={(e) => setEnableAiUpscale(e.target.checked)}
                  className="w-4 h-4 accent-[#D4603A] rounded cursor-pointer"
                />
                <span className="text-[11px] font-medium text-amber-900">
                  Enable Lanczos AI Edge Enhancement (Sharpens upscaled edges)
                </span>
              </label>
            </div>
          )}
        </div>

        {/* Error message */}
        {error && (
          <div className="p-4 bg-red-50 border border-red-200 rounded-xl flex items-start gap-3 text-red-800 text-xs">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5 text-red-600" />
            <div>
              <strong className="font-semibold">Notice:</strong> {error}
            </div>
          </div>
        )}

        {/* Submit Button */}
        <button
          type="button"
          onClick={handleSubmit}
          disabled={isLoading}
          className="w-full py-4 rounded-xl bg-[#D4603A] hover:bg-[#C0522E] text-white font-medium text-sm sm:text-base flex items-center justify-center gap-2 shadow-lg hover:shadow-xl transition-all disabled:opacity-60 disabled:cursor-not-allowed group"
        >
          {isLoading ? (
            <>
              <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              Initializing Pipeline...
            </>
          ) : (
            <>
              <Sparkles className="w-5 h-5 group-hover:scale-110 transition-transform" />
              Generate Viral Shorts Now
            </>
          )}
        </button>
      </div>
    </div>
  );
}

export default function HomePage() {
  return (
    <Suspense fallback={<div className="text-center py-12 font-mono text-xs text-[#737373]">Loading studio...</div>}>
      <HomeContent />
    </Suspense>
  );
}
