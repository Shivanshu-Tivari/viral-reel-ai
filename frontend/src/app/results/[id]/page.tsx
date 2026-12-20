"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  Download,
  Share2,
  Copy,
  Check,
  Flame,
  TrendingUp,
  Clock,
  Sparkles,
  Scissors,
  Type,
  RefreshCw,
  Sliders,
  Calendar,
  ExternalLink,
  Archive,
  AlertCircle,
  PlusCircle,
  Filter,
} from "lucide-react";
import VideoPlayer from "@/components/VideoPlayer";
import SubtitleEditor from "@/components/SubtitleEditor";
import { DebugReportPanel } from "@/components/DebugReportPanel";
import {
  getJob,
  updateClip,
  startClipRerender,
  getClipRerenderStatus,
  cancelClipRerender,
  generateMoreClips,
} from "@/lib/api";
import { Job, Clip, SubtitleSegment } from "@/lib/types";

function formatDuration(sec: number): string {
  const s = Math.round(sec);
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${r.toString().padStart(2, "0")}`;
}

export default function ResultsPage() {
  const params = useParams();
  const router = useRouter();
  const jobId = params?.id as string;

  const [job, setJob] = useState<Job | null>(null);
  const [selectedClipId, setSelectedClipId] = useState<string | null>(null);
  const [activeTitleTab, setActiveTitleTab] = useState<"curiosity" | "shock" | "question">("curiosity");
  const [copiedType, setCopiedType] = useState<string | null>(null);
  const [isEditingSubtitles, setIsEditingSubtitles] = useState(false);
  const [isEditingTrim, setIsEditingTrim] = useState(false);
  const [isUpdating, setIsUpdating] = useState(false);
  const [isGeneratingMore, setIsGeneratingMore] = useState(false);
  const [generateError, setGenerateError] = useState<string | null>(null);

  // Filter state: all, top5, trending
  const [filterMode, setFilterMode] = useState<"all" | "top5" | "trending">("all");

  // Trim & Subtitle Script override state
  const [trimStart, setTrimStart] = useState(0);
  const [trimEnd, setTrimEnd] = useState(0);
  const [overrideLang, setOverrideLang] = useState<string>("");
  const [overrideScript, setOverrideScript] = useState<string>("auto");
  const [overridePosition, setOverridePosition] = useState<string>("bottom");
  const [rerenderProgress, setRerenderProgress] = useState<number>(0);
  const [rerenderStep, setRerenderStep] = useState<string>("");
  const [rerenderError, setRerenderError] = useState<string | null>(null);
  const [videoVersion, setVideoVersion] = useState<number>(0);
  const rerenderPollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const normalizeLang = (raw?: string | null): string => {
    const val = (raw || "").trim().toLowerCase();
    if (!val) return "";
    return val.replace(/[-_]orig$/, "").split(/[-_]/)[0];
  };

  // Initial fetch and real-time partial results polling
  useEffect(() => {
    if (!jobId) return;

    const loadData = async () => {
      try {
        const data = await getJob(jobId);
        setJob(data);
        if (data.status === "completed" || data.status === "failed") {
          setIsGeneratingMore(false);
        }
      } catch (err) {
        console.error("Failed to load results:", err);
      }
    };

    loadData();
    // Poll every 2.5s for partial results while job is active or generating more
    const interval = setInterval(async () => {
      try {
        const data = await getJob(jobId);
        setJob(data);
        if (data.status === "completed" || data.status === "failed") {
          setIsGeneratingMore(false);
        }
      } catch (e) {
        // ignore network hiccup
      }
    }, 2500);

    return () => {
      clearInterval(interval);
      if (rerenderPollRef.current) {
        clearInterval(rerenderPollRef.current);
      }
    };
  }, [jobId]);

  const allClips = job?.clips || [];
  const isSplitMode = job?.creation_mode === "split_parts";

  // Sequential order for split parts; virality score descending for AI moments
  const sortedClips = isSplitMode
    ? [...allClips].sort((a, b) => (a.clip_index || 0) - (b.clip_index || 0))
    : [...allClips].sort((a, b) => (b.virality_score || 0) - (a.virality_score || 0));

  // Apply filter (AI mode only)
  const filteredClips = isSplitMode
    ? sortedClips
    : sortedClips.filter((c, idx) => {
        if (filterMode === "top5") return idx < 5;
        if (filterMode === "trending") return Boolean(c.is_trending);
        return true;
      });

  // Keep active clip selected
  const activeClip: Clip | undefined =
    filteredClips.find((c) => c.id === selectedClipId) || filteredClips[0] || sortedClips[0];

  useEffect(() => {
    if (activeClip) {
      setTrimStart(activeClip.start_time);
      setTrimEnd(activeClip.end_time);
    }
  }, [activeClip?.id]);

  const copyToClipboard = (text: string, type: string) => {
    navigator.clipboard.writeText(text);
    setCopiedType(type);
    setTimeout(() => setCopiedType(null), 2000);
  };

  const runAsyncRerender = async (updates: Parameters<typeof updateClip>[1]) => {
    if (!activeClip) return;
    if (rerenderPollRef.current) {
      clearInterval(rerenderPollRef.current);
      rerenderPollRef.current = null;
    }
    setIsUpdating(true);
    setRerenderError(null);
    setRerenderProgress(5);
    setRerenderStep("Starting part re-render...");
    const targetClipId = activeClip.id;
    try {
      await startClipRerender(targetClipId, updates);
      await new Promise<void>((resolve, reject) => {
        rerenderPollRef.current = setInterval(async () => {
          try {
            const st = await getClipRerenderStatus(targetClipId);
            setRerenderProgress(st.progress || 0);
            setRerenderStep(st.step || "Re-rendering...");
            if (st.status === "completed") {
              if (rerenderPollRef.current) clearInterval(rerenderPollRef.current);
              rerenderPollRef.current = null;
              resolve();
            } else if (st.status === "failed") {
              if (rerenderPollRef.current) clearInterval(rerenderPollRef.current);
              rerenderPollRef.current = null;
              reject(new Error(st.error || "Clip re-render failed."));
            } else if (st.status === "cancelled") {
              if (rerenderPollRef.current) clearInterval(rerenderPollRef.current);
              rerenderPollRef.current = null;
              resolve();
            }
          } catch (pollErr: any) {
            if (rerenderPollRef.current) clearInterval(rerenderPollRef.current);
            rerenderPollRef.current = null;
            reject(pollErr);
          }
        }, 700);
      });
      const refreshedJob = await getJob(jobId);
      setJob(refreshedJob);
      setVideoVersion((v) => v + 1);
    } catch (e: any) {
      setRerenderError(e?.message || "Re-render failed. Please try again.");
    } finally {
      setIsUpdating(false);
    }
  };

  const handleCancelRerender = async () => {
    if (!activeClip) return;
    if (rerenderPollRef.current) {
      clearInterval(rerenderPollRef.current);
      rerenderPollRef.current = null;
    }
    try {
      await cancelClipRerender(activeClip.id);
    } catch {
      // ignore cancel network error
    }
    setIsUpdating(false);
    setRerenderProgress(0);
    setRerenderStep("Cancelled");
  };

  const handleTrimApply = async () => {
    await runAsyncRerender({
      start_time: Number(trimStart),
      end_time: Number(trimEnd),
    });
  };

  useEffect(() => {
    const norm = normalizeLang(job?.detected_language);
    if (norm && !overrideLang) {
      setOverrideLang(norm);
    }
    if (job?.subtitle_script) {
      setOverrideScript(job.subtitle_script);
    }
    if (job?.subtitle_position) {
      setOverridePosition(job.subtitle_position);
    }
  }, [job?.detected_language, job?.subtitle_script, job?.subtitle_position]);

  const handleScriptOverrideApply = async () => {
    const effLang = overrideLang || normalizeLang(job?.detected_language) || "en";
    await runAsyncRerender({
      subtitle_script: overrideScript,
      subtitle_position: overridePosition,
      spoken_language: effLang,
    });
  };

  const handleSubtitlesSave = async (updatedSubs: SubtitleSegment[], style: any) => {
    await runAsyncRerender({
      subtitles: updatedSubs,
      subtitle_position: overridePosition,
      subtitle_style: style,
    });
  };

  const handleGenerateMore = async () => {
    setIsGeneratingMore(true);
    setGenerateError(null);
    try {
      await generateMoreClips(jobId, 3);
    } catch (err: any) {
      setGenerateError(err.message || "Failed to trigger additional clips");
      setIsGeneratingMore(false);
    }
  };

  if (!job) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[50vh] space-y-3">
        <RefreshCw className="w-8 h-8 animate-spin text-[#D4603A]" />
        <p className="text-sm font-mono text-[#737373]">Loading your viral clips...</p>
      </div>
    );
  }

  const trimDuration = Math.max(0, trimEnd - trimStart);
  const isTrimOutOfRange = trimDuration < 30 || trimDuration > 60;
  const targetCount = job.target_clip_count || allClips.length;
  const actualCount = job.actual_clip_count || allClips.length;

  return (
    <div className="space-y-8 max-w-6xl mx-auto pb-12">
      {/* Header Bar */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-[#E2DCCE] pb-6">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="badge-tag px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-700 font-semibold">
              Ready to Post
            </span>
            <span className="text-xs font-mono font-bold text-[#D4603A] bg-[#D4603A]/10 px-2.5 py-0.5 rounded-full">
              {actualCount} of {targetCount} clips generated
            </span>
            {job.detected_language && (
              <span className="text-xs font-mono text-[#161616] bg-[#FAF7F2] border border-[#E2DCCE] px-2.5 py-0.5 rounded-full">
                Detected audio: {normalizeLang(job.detected_language).toUpperCase()}
              </span>
            )}
            {(job.status as string) === "processing" && (
              <span className="flex items-center gap-1.5 text-xs font-mono text-amber-700 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded-full">
                <RefreshCw className="w-3 h-3 animate-spin text-amber-600" />
                Rendering more in background...
              </span>
            )}
          </div>
          <h1 className="font-playfair text-2xl sm:text-3xl font-bold text-[#161616] mt-1">
            {job.source_title || "Processed Video Shorts"}
          </h1>
        </div>

        <div className="flex items-center gap-3 flex-wrap">
          {/* Generate More Clips Button (AI Moments mode only) */}
          {!isSplitMode && (
            <button
              type="button"
              onClick={handleGenerateMore}
              disabled={isGeneratingMore || (job.status as string) === "processing"}
              className="flex items-center gap-2 px-3.5 py-2.5 rounded-xl border border-[#D4603A] text-[#D4603A] hover:bg-[#D4603A] hover:text-white text-xs font-medium transition-all shadow-sm disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {isGeneratingMore ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin" />
                  Finding More Clips...
                </>
              ) : (
                <>
                  <PlusCircle className="w-4 h-4" />
                  Generate More Clips
                </>
              )}
            </button>
          )}

          {/* Bulk Download ZIP button */}
          <a
            href={`/api/jobs/${job.id}/download-zip`}
            download
            className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#161616] hover:bg-[#D4603A] text-white text-xs font-medium transition-all shadow-sm"
          >
            <Archive className="w-4 h-4 text-[#D4603A] group-hover:text-white" />
            {isSplitMode ? "Download All Parts (ZIP)" : "Download All Clips (ZIP)"}
          </a>
        </div>
      </div>

      {/* Fallback Notice Banner (e.g. if fewer clips could fit the duration rules) */}
      {job.notice_message && (
        <div className="p-3.5 bg-amber-50 rounded-xl border border-amber-200 text-xs text-amber-900 flex items-start gap-2.5">
          <AlertCircle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
          <div>
            <strong>Notice:</strong> {job.notice_message}
          </div>
        </div>
      )}

      {generateError && (
        <div className="p-3 bg-red-50 rounded-xl border border-red-200 text-xs text-red-800 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
          <span>{generateError}</span>
        </div>
      )}

      {/* Filter Bar (AI Moments mode only) */}
      {!isSplitMode && (
      <div className="flex items-center justify-between flex-wrap gap-3 p-3 bg-white rounded-xl border border-[#E2DCCE]">
        <div className="flex items-center gap-2">
          <Filter className="w-3.5 h-3.5 text-[#D4603A]" />
          <span className="text-xs font-mono uppercase tracking-wider text-[#737373] font-bold">
            Filter Clips:
          </span>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setFilterMode("all")}
            className={`px-3 py-1 rounded-lg text-xs font-medium transition-all ${
              filterMode === "all"
                ? "bg-[#161616] text-white shadow-sm"
                : "bg-[#FAF7F2] text-[#161616] hover:border-[#D4603A] border border-[#E2DCCE]"
            }`}
          >
            All Clips ({sortedClips.length})
          </button>
          <button
            type="button"
            onClick={() => setFilterMode("top5")}
            className={`px-3 py-1 rounded-lg text-xs font-medium transition-all ${
              filterMode === "top5"
                ? "bg-[#161616] text-white shadow-sm"
                : "bg-[#FAF7F2] text-[#161616] hover:border-[#D4603A] border border-[#E2DCCE]"
            }`}
          >
            Top 5 Only
          </button>
          <button
            type="button"
            onClick={() => setFilterMode("trending")}
            className={`px-3 py-1 rounded-lg text-xs font-medium transition-all ${
              filterMode === "trending"
                ? "bg-[#161616] text-white shadow-sm"
                : "bg-[#FAF7F2] text-[#161616] hover:border-[#D4603A] border border-[#E2DCCE]"
            }`}
          >
            Trending Only ({sortedClips.filter((c) => c.is_trending).length})
          </button>
        </div>
      </div>
      )}

      {allClips.length === 0 ? (
        <div className="card-white p-12 text-center space-y-4">
          <RefreshCw className="w-8 h-8 animate-spin text-[#D4603A] mx-auto" />
          <p className="text-sm text-[#737373]">
            {(job.status as string) === "processing"
              ? "Rendering your first vertical clip right now. It will appear here immediately once ready!"
              : "No clips were generated for this project."}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
          {/* Left Column: 9:16 Preview Player & Selector (5 Cols) */}
          <div className="lg:col-span-5 space-y-5">
            {activeClip && (
              <VideoPlayer
                key={`${activeClip.id}_${videoVersion}`}
                src={`${activeClip.video_url || `/api/clips/${activeClip.id}/stream`}${videoVersion ? `?v=${videoVersion}` : ""}`}
                poster={activeClip.thumbnail_url ? `${activeClip.thumbnail_url}${videoVersion ? `?v=${videoVersion}` : ""}` : undefined}
                className="w-full max-w-[340px] mx-auto"
              />
            )}

            {/* Horizontal Clip Thumbnails Selector */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-[11px] font-mono text-[#737373] px-1">
                <span>{isSplitMode ? "Sequential Parts" : "Ranked by Virality Score"}</span>
                <span>{filteredClips.length} shown</span>
              </div>
              <div className="flex items-center gap-2.5 overflow-x-auto pb-2">
                {filteredClips.map((clip, idx) => (
                  <button
                    key={clip.id}
                    onClick={() => setSelectedClipId(clip.id)}
                    className={`relative shrink-0 w-24 rounded-xl overflow-hidden border-2 text-left transition-all ${
                      activeClip?.id === clip.id
                        ? "border-[#D4603A] shadow-md scale-105"
                        : "border-[#E2DCCE] opacity-70 hover:opacity-100"
                    }`}
                  >
                    <div className="relative aspect-[9/16] bg-[#161616] overflow-hidden">
                      {clip.thumbnail_url && (
                        <img
                          src={clip.thumbnail_url}
                          alt={isSplitMode ? `Part ${clip.clip_index || idx + 1}` : `Clip #${idx + 1}`}
                          className="absolute inset-0 w-full h-full object-cover"
                        />
                      )}
                      <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/10 to-black/60 flex flex-col justify-between p-1.5 text-white">
                        <div className="flex items-center justify-between">
                          <span className="text-[10px] font-mono font-bold drop-shadow">
                            {isSplitMode ? `Part ${clip.clip_index || idx + 1}` : `#${idx + 1}`}
                          </span>
                          {!isSplitMode && (
                            <span className="px-1 py-0.5 rounded bg-[#D4603A] text-[9px] font-mono font-bold shadow">
                              {clip.virality_score}
                            </span>
                          )}
                        </div>
                        <div className="space-y-0.5">
                          <div className="text-[10px] font-mono font-semibold bg-black/75 px-1 py-0.5 rounded text-center backdrop-blur-xs">
                            {formatDuration(clip.duration)}
                          </div>
                          {!isSplitMode && clip.is_lower_potential && (
                            <div className="text-[8px] font-mono text-amber-300 bg-amber-950/80 px-0.5 rounded text-center truncate">
                              Moderate
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            </div>

            {/* Single Clip Download Action */}
            {activeClip && (
              <a
                href={`/api/clips/${activeClip.id}/download`}
                download
                className="w-full py-3 rounded-xl bg-[#D4603A] hover:bg-[#C0522E] text-white font-medium text-xs flex items-center justify-center gap-2 shadow-md transition-all"
              >
                <Download className="w-4 h-4" />
                {isSplitMode
                  ? `Download Part-${String(activeClip.clip_index || 1).padStart(2, "0")}.mp4 (${activeClip.resolution})`
                  : `Download This Clip (MP4 ${activeClip.resolution})`}
              </a>
            )}
          </div>

          {/* Right Column: Packaging, Scores, Hooks & Subtitle Editor (7 Cols) */}
          <div className="lg:col-span-7 space-y-6">
            {activeClip && (
              <>
                {/* Part Timing Header (Split Mode) OR Virality & Trend Summary (AI Mode) */}
                {isSplitMode ? (
                  <div className="card-white p-5 space-y-2">
                    <div className="flex items-center justify-between flex-wrap gap-2">
                      <span className="px-3 py-1 rounded-full bg-[#161616] text-white text-xs font-mono font-bold">
                        Part {activeClip.clip_index} of {targetCount}
                      </span>
                      <span className="text-xs font-mono font-bold text-[#161616] bg-[#FAF7F2] border border-[#E2DCCE] px-2.5 py-1 rounded-lg">
                        {formatDuration(activeClip.start_time)} – {formatDuration(activeClip.end_time)} ({activeClip.duration.toFixed(1)}s)
                      </span>
                    </div>
                    <div className="text-xs text-[#737373] font-mono">
                      Output: {activeClip.resolution} • Layout: {activeClip.crop_mode}
                    </div>
                  </div>
                ) : (
                <div className="card-white p-5 space-y-3">
                  <div className="flex items-center justify-between flex-wrap gap-2">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#D4603A]/10 text-[#D4603A] text-xs font-mono font-bold">
                        <Flame className="w-4 h-4 fill-current" />
                        Score: {activeClip.virality_score}/100
                      </span>
                      {activeClip.is_trending && (
                        <span className="badge-tag px-2.5 py-1 rounded-full bg-amber-500/10 text-amber-800 font-bold border border-amber-200">
                          🔥 Trending Match ({activeClip.trend_score}/100)
                        </span>
                      )}
                      {activeClip.is_lower_potential && (
                        <span className="px-2 py-0.5 rounded-full bg-stone-100 text-stone-700 text-xs font-mono border border-stone-300">
                          Lower Potential
                        </span>
                      )}
                    </div>
                    <span className="text-xs font-mono font-bold text-[#161616] bg-[#FAF7F2] border border-[#E2DCCE] px-2.5 py-1 rounded-lg">
                      Duration: {formatDuration(activeClip.duration)} ({activeClip.duration.toFixed(1)}s)
                    </span>
                  </div>

                  {/* Auto-adjustment note */}
                  {activeClip.auto_adjusted && (
                    <div className="p-2.5 bg-blue-50/70 rounded-lg border border-blue-200 text-xs text-blue-900 flex items-start gap-2">
                      <Clock className="w-3.5 h-3.5 text-blue-700 shrink-0 mt-0.5" />
                      <span>
                        <strong>Auto-Adjusted:</strong> {activeClip.adjustment_note || "Clip start and end boundaries were automatically extended to complete sentence punctuation."}
                      </span>
                    </div>
                  )}

                  {activeClip.matched_trend && (
                    <div className="p-3 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] text-xs space-y-1">
                      <p className="font-semibold text-[#161616] flex items-center gap-1.5">
                        <TrendingUp className="w-3.5 h-3.5 text-[#D4603A]" />
                        Matched Trend: {activeClip.matched_trend}
                      </p>
                      <p className="text-[#161616]/75">{activeClip.trend_reason}</p>
                    </div>
                  )}

                  <div className="text-xs text-[#737373] italic">
                    Format: {activeClip.suggested_format || "9:16 Vertical Tracked"}
                    {activeClip.suggested_audio_category ? ` • Audio: ${activeClip.suggested_audio_category}` : ""}
                  </div>
                </div>
                )}

                {/* Title / Opening Hook Line Box */}
                <div className="card-white p-5 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono uppercase tracking-wider text-[#737373] font-semibold">
                      {isSplitMode ? "Part Title" : "0-2s Opening Hook Line"}
                    </span>
                    <button
                      onClick={() => copyToClipboard(activeClip.hook_line, "hook")}
                      className="text-xs text-[#D4603A] hover:underline flex items-center gap-1"
                    >
                      {copiedType === "hook" ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                      {copiedType === "hook" ? "Copied!" : isSplitMode ? "Copy Title" : "Copy Hook"}
                    </button>
                  </div>
                  <p className="font-playfair text-base font-bold text-[#161616] p-3 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE]">
                    {isSplitMode ? activeClip.hook_line : `"${activeClip.hook_line}"`}
                  </p>
                </div>

                {/* 3 Title Variations for A/B Testing (AI Moments mode only) */}
                {!isSplitMode && (
                <div className="card-white p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono uppercase tracking-wider text-[#737373] font-semibold">
                      A/B Title Variations
                    </span>
                    <button
                      onClick={() => {
                        const t = activeClip.title_variations[activeTitleTab] || activeClip.hook_line;
                        copyToClipboard(t, "title");
                      }}
                      className="text-xs text-[#D4603A] hover:underline flex items-center gap-1"
                    >
                      {copiedType === "title" ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                      {copiedType === "title" ? "Copied!" : "Copy Title"}
                    </button>
                  </div>

                  {/* Variation Tabs */}
                  <div className="flex items-center gap-2 p-1 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE]">
                    {(["curiosity", "shock", "question"] as const).map((tab) => (
                      <button
                        key={tab}
                        onClick={() => setActiveTitleTab(tab)}
                        className={`flex-1 py-1.5 rounded-lg text-xs font-medium capitalize transition-all ${
                          activeTitleTab === tab
                            ? "bg-[#161616] text-white shadow-sm"
                            : "text-[#161616]/70 hover:text-[#161616]"
                        }`}
                      >
                        {tab} Style
                      </button>
                    ))}
                  </div>

                  <p className="text-sm font-semibold text-[#161616] p-3 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE]">
                    {activeClip.title_variations[activeTitleTab] || "Default Viral Title"}
                  </p>
                </div>
                )}

                {/* Caption & Hashtags Card */}
                <div className="card-white p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono uppercase tracking-wider text-[#737373] font-semibold">
                      {isSplitMode ? "Caption & Hashtags" : "Optimized Caption & Hashtags"}
                    </span>
                    <button
                      onClick={() => {
                        const full = `${activeClip.caption}\n\n${activeClip.hashtags?.join(" ") || ""}`;
                        copyToClipboard(full, "caption");
                      }}
                      className="text-xs text-[#D4603A] hover:underline flex items-center gap-1"
                    >
                      {copiedType === "caption" ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                      {copiedType === "caption" ? "Copied!" : "Copy Caption & Tags"}
                    </button>
                  </div>

                  <p className="text-xs text-[#161616] leading-relaxed p-3 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE]">
                    {activeClip.caption}
                  </p>

                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {activeClip.hashtags?.map((tag, idx) => (
                      <span
                        key={idx}
                        className="badge-tag px-2.5 py-1 rounded-md bg-[#FAF7F2] border border-[#E2DCCE] text-xs font-mono text-[#D4603A]"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>

                {/* Best Posting Times Suggestion (AI Moments mode only) */}
                {!isSplitMode && (
                <div className="p-4 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] space-y-2 text-xs">
                  <span className="font-mono uppercase tracking-wider text-[#737373] font-semibold flex items-center gap-1.5">
                    <Calendar className="w-3.5 h-3.5 text-[#D4603A]" />
                    Best Posting Times For Maximum Reach
                  </span>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1 font-mono text-[11px]">
                    <div className="p-2 bg-white rounded-lg border border-[#E2DCCE]">
                      <strong className="block text-[#161616]">Instagram:</strong>
                      <span className="text-[#737373]">11:00 AM &amp; 8:00 PM</span>
                    </div>
                    <div className="p-2 bg-white rounded-lg border border-[#E2DCCE]">
                      <strong className="block text-[#161616]">TikTok:</strong>
                      <span className="text-[#737373]">5:30 PM - 9:00 PM</span>
                    </div>
                    <div className="p-2 bg-white rounded-lg border border-[#E2DCCE]">
                      <strong className="block text-[#161616]">YouTube Shorts:</strong>
                      <span className="text-[#737373]">4:00 PM - 7:00 PM</span>
                    </div>
                  </div>
                </div>
                )}

                {/* Tool Toggles: Trim Tool & Subtitle Editor */}
                <div className="pt-2 space-y-3">
                  <div className="flex items-center gap-3">
                    <button
                      onClick={() => setIsEditingTrim(!isEditingTrim)}
                      className={`flex-1 py-2.5 px-4 rounded-xl border text-xs font-medium flex items-center justify-center gap-2 transition-colors shadow-sm ${
                        isEditingTrim
                          ? "bg-[#161616] text-white border-[#161616]"
                          : "bg-white border-[#E2DCCE] text-[#161616] hover:border-[#D4603A]"
                      }`}
                    >
                      <Scissors className="w-4 h-4 text-[#D4603A]" />
                      {isEditingTrim ? "Hide Duration Trim Tool" : "Trim Clip Duration"}
                    </button>
                    <button
                      onClick={() => setIsEditingSubtitles(!isEditingSubtitles)}
                      className={`flex-1 py-2.5 px-4 rounded-xl border text-xs font-medium flex items-center justify-center gap-2 transition-colors shadow-sm ${
                        isEditingSubtitles
                          ? "bg-[#161616] text-white border-[#161616]"
                          : "bg-white border-[#E2DCCE] text-[#161616] hover:border-[#D4603A]"
                      }`}
                    >
                      <Type className="w-4 h-4 text-[#D4603A]" />
                      {isEditingSubtitles ? "Hide Subtitle Editor" : "Edit Subtitles & Styles"}
                    </button>
                  </div>

                  {/* TRIM TOOL DRAWER */}
                  {isEditingTrim && (
                    <div className="card-white p-5 space-y-4">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-mono uppercase tracking-wider text-[#161616] font-bold flex items-center gap-2">
                          <Scissors className="w-4 h-4 text-[#D4603A]" />
                          Trim Handles ({trimDuration.toFixed(1)}s)
                        </span>
                        <span className="text-xs font-mono text-[#737373]">
                          Target range: 30 to 60 seconds
                        </span>
                      </div>

                      {/* Out of range warning */}
                      {isTrimOutOfRange && (
                        <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-xs text-amber-900 flex items-center gap-2">
                          <AlertCircle className="w-4 h-4 text-amber-700 shrink-0" />
                          <span>
                            <strong>Warning:</strong> Selected duration ({trimDuration.toFixed(1)}s) is outside recommended 30-60s range.
                          </span>
                        </div>
                      )}

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <div>
                          <label className="block text-xs font-mono text-[#737373] mb-1">
                            Start Time: {trimStart.toFixed(1)}s
                          </label>
                          <input
                            type="number"
                            step="0.5"
                            value={trimStart}
                            onChange={(e) => setTrimStart(Number(e.target.value))}
                            className="w-full text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-3 py-2 text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-mono text-[#737373] mb-1">
                            End Time: {trimEnd.toFixed(1)}s
                          </label>
                          <input
                            type="number"
                            step="0.5"
                            value={trimEnd}
                            onChange={(e) => setTrimEnd(Number(e.target.value))}
                            className="w-full text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-3 py-2 text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
                          />
                        </div>
                      </div>

                      <button
                        type="button"
                        onClick={handleTrimApply}
                        disabled={isUpdating}
                        className="w-full py-2.5 rounded-xl bg-[#161616] hover:bg-[#D4603A] text-white text-xs font-medium transition-all shadow-sm disabled:opacity-60"
                      >
                        {isUpdating ? "Applying Trim..." : "Apply New Trim Range"}
                      </button>
                    </div>
                  )}

                  {isEditingSubtitles && (
                    <div className="space-y-4">
                      {/* Language & Subtitle Script Override */}
                      <div className="p-4 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] space-y-2.5">
                        <div className="flex items-center justify-between flex-wrap gap-2">
                          <span className="text-xs font-mono uppercase tracking-wider text-[#161616] font-bold">
                            Language, Script &amp; Position
                          </span>
                          {job.detected_language && (
                            <span className="text-[11px] font-mono text-[#737373]">
                              Auto-detected: {normalizeLang(job.detected_language).toUpperCase()}
                            </span>
                          )}
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
                          <select
                            value={overrideLang || normalizeLang(job.detected_language) || "en"}
                            onChange={(e) => setOverrideLang(e.target.value)}
                            disabled={isUpdating}
                            className="text-xs bg-white border border-[#E2DCCE] rounded-lg px-2.5 py-1.5 text-[#161616] outline-none disabled:opacity-60"
                          >
                            {(() => {
                              const dl = normalizeLang(job.detected_language);
                              const known = ["en", "hi", "es", "fr", "de"];
                              return dl && !known.includes(dl) ? (
                                <option value={dl}>Detected ({dl})</option>
                              ) : null;
                            })()}
                            <option value="en">English audio (en)</option>
                            <option value="hi">Hindi audio (hi)</option>
                            <option value="es">Spanish audio (es)</option>
                            <option value="fr">French audio (fr)</option>
                            <option value="de">German audio (de)</option>
                          </select>
                          <select
                            value={overrideScript}
                            onChange={(e) => setOverrideScript(e.target.value)}
                            disabled={isUpdating}
                            className="text-xs bg-white border border-[#E2DCCE] rounded-lg px-2.5 py-1.5 text-[#161616] outline-none disabled:opacity-60"
                          >
                            <option value="auto">Auto (recommended)</option>
                            <option value="hinglish">Hinglish (Roman script)</option>
                            <option value="english">English</option>
                            <option value="original">Original script (Devanagari etc.)</option>
                            <option value="off">Off</option>
                          </select>
                          <select
                            value={overridePosition}
                            onChange={(e) => setOverridePosition(e.target.value)}
                            disabled={isUpdating || overrideScript === "off"}
                            className="text-xs bg-white border border-[#E2DCCE] rounded-lg px-2.5 py-1.5 text-[#161616] outline-none disabled:opacity-60"
                            title="Subtitle vertical placement"
                          >
                            <option value="bottom">Bottom (15% safe)</option>
                            <option value="below_video">Below video</option>
                            <option value="middle">Middle</option>
                            <option value="top">Top</option>
                          </select>
                          <div className="flex gap-1.5">
                            <button
                              type="button"
                              onClick={handleScriptOverrideApply}
                              disabled={isUpdating}
                              className="flex-1 px-3 py-1.5 rounded-lg bg-[#161616] hover:bg-[#D4603A] text-white text-xs font-medium transition-all disabled:opacity-50"
                            >
                              {isUpdating ? `${rerenderProgress}%` : "Apply"}
                            </button>
                            {isUpdating && (
                              <button
                                type="button"
                                onClick={handleCancelRerender}
                                className="px-2.5 py-1.5 rounded-lg border border-red-300 bg-red-50 text-red-700 hover:bg-red-100 text-xs font-medium transition-all"
                              >
                                Cancel
                              </button>
                            )}
                          </div>
                        </div>
                        {isUpdating && (
                          <div className="space-y-1 pt-1">
                            <div className="flex items-center justify-between text-[11px] font-mono text-[#737373]">
                              <span>{rerenderStep || "Re-rendering part..."}</span>
                              <span>{rerenderProgress}%</span>
                            </div>
                            <div className="w-full h-1.5 bg-[#E2DCCE] rounded-full overflow-hidden">
                              <div
                                className="h-full bg-[#D4603A] transition-all duration-300"
                                style={{ width: `${Math.max(5, rerenderProgress)}%` }}
                              />
                            </div>
                          </div>
                        )}
                        {rerenderError && (
                          <div className="p-2.5 bg-red-50 rounded-lg border border-red-200 text-xs text-red-800 flex items-center justify-between gap-2">
                            <span>{rerenderError}</span>
                            <button
                              type="button"
                              onClick={() => setRerenderError(null)}
                              className="text-[11px] underline text-red-700 shrink-0"
                            >
                              Dismiss
                            </button>
                          </div>
                        )}
                      </div>

                      <SubtitleEditor
                        initialSubtitles={activeClip.subtitles}
                        onSave={handleSubtitlesSave}
                        isLoading={isUpdating}
                      />
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Real Data Diagnostic & Pipeline Debug Report Panel */}
      <DebugReportPanel debugReport={job?.debug_report} />
    </div>
  );
}