"use client";

import React, { useState } from "react";
import {
  Play,
  Pause,
  XCircle,
  RotateCcw,
  CheckCircle2,
  Clock,
  AlertCircle,
  Film,
  Music,
  FileText,
  ChevronDown,
  ChevronUp,
  Save,
  Trash2
} from "lucide-react";
import { AnywhereJob } from "../types";

interface DownloadManagerProps {
  jobs: AnywhereJob[];
  onPause: (id: string) => void;
  onResume: (id: string) => void;
  onCancel: (id: string) => void;
  onRetry: (id: string) => void;
  onDeleteJob?: (id: string) => void;
  onCleanupQueue?: () => void;
  onSaveRaw?: (id: string) => void;
}

export default function DownloadManager({
  jobs,
  onPause,
  onResume,
  onCancel,
  onRetry,
  onDeleteJob,
  onCleanupQueue,
  onSaveRaw
}: DownloadManagerProps) {
  const [expandedDetails, setExpandedDetails] = useState<Record<string, boolean>>({});

  const toggleDetails = (id: string) => {
    setExpandedDetails((prev) => ({
      ...prev,
      [id]: !prev[id]
    }));
  };

  if (jobs.length === 0) {
    return (
      <div className="bg-white rounded-2xl border border-[#E2DCCE] p-12 text-center shadow-sm">
        <Clock className="w-10 h-10 text-[#161616]/30 mx-auto mb-3" />
        <h4 className="font-playfair text-lg font-bold text-[#161616]">Queue is empty</h4>
        <p className="text-xs text-[#161616]/60 mt-1">
          Paste any link above and start a download to track real-time speed and progress here.
        </p>
      </div>
    );
  }

  const inactiveCount = jobs.filter(
    (j) => j.status === "failed" || j.status === "cancelled" || j.status === "completed"
  ).length;

  return (
    <div className="bg-white rounded-2xl border border-[#E2DCCE] p-6 shadow-sm mb-8 space-y-4">
      <div className="flex items-center justify-between pb-3 border-b border-[#E2DCCE]">
        <div className="flex items-center gap-3">
          <h3 className="font-playfair text-lg font-bold text-[#161616] flex items-center gap-2">
            <span>Active Downloads & Queue</span>
            <span className="px-2 py-0.5 rounded-full text-xs font-mono bg-[#D4603A]/10 text-[#D4603A]">
              {jobs.length} items
            </span>
          </h3>
          {inactiveCount > 0 && onCleanupQueue && (
            <button
              type="button"
              onClick={onCleanupQueue}
              className="text-xs text-[#161616]/60 hover:text-red-600 underline font-mono ml-2 transition-all"
              title="Clean up completed, failed, and cancelled queue items"
            >
              Clear Inactive ({inactiveCount})
            </button>
          )}
        </div>
        <span className="text-xs text-[#161616]/60 hidden sm:inline">Max 3 concurrent threads (-N 8 fragments)</span>
      </div>

      <div className="space-y-3">
        {jobs.map((job) => {
          const isDownloading = job.status === "downloading" || job.status === "analyzing" || job.status === "processing";
          const isCompleted = job.status === "completed";
          const isFailed = job.status === "failed";
          const isPaused = job.status === "paused";
          const isCancelled = job.status === "cancelled";
          const isExpanded = !!expandedDetails[job.id];
          const hasRaw = !!job.raw_file_path;

          return (
            <div
              key={job.id}
              className="p-4 rounded-xl border border-[#E2DCCE] bg-[#FAF7F2] space-y-3 transition-all"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="space-y-1 truncate flex-1">
                  <div className="flex items-center gap-2">
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase font-semibold ${
                        isCompleted
                          ? "bg-green-100 text-green-700"
                          : isFailed
                          ? "bg-red-100 text-red-700"
                          : isPaused
                          ? "bg-yellow-100 text-yellow-800"
                          : isCancelled
                          ? "bg-gray-100 text-gray-700"
                          : "bg-[#161616] text-white animate-pulse"
                      }`}
                    >
                      {job.status}
                    </span>
                    <span className="text-[11px] font-mono text-[#161616]/50">
                      [{job.download_type.replace("_", " ").toUpperCase()}]
                    </span>
                  </div>
                  <h4 className="font-medium text-sm text-[#161616] truncate">
                    {job.title}
                  </h4>
                  <p className="text-[11px] text-[#161616]/50 truncate">{job.url}</p>
                </div>

                {/* Controls */}
                <div className="flex items-center gap-1.5 flex-shrink-0">
                  {isDownloading && (
                    <button
                      type="button"
                      onClick={() => onPause(job.id)}
                      title="Pause"
                      className="p-2 bg-white border border-[#E2DCCE] hover:bg-[#F2EDE4] rounded-lg text-xs text-[#161616] transition-all"
                    >
                      <Pause className="w-3.5 h-3.5" />
                    </button>
                  )}

                  {isPaused && (
                    <button
                      type="button"
                      onClick={() => onResume(job.id)}
                      title="Resume"
                      className="p-2 bg-[#D4603A] text-white hover:bg-[#bf5230] rounded-lg text-xs transition-all"
                    >
                      <Play className="w-3.5 h-3.5" />
                    </button>
                  )}

                  {/* Save Raw File Option if conversion failed but file downloaded */}
                  {isFailed && (hasRaw || onSaveRaw) && (
                    <button
                      type="button"
                      onClick={() => onSaveRaw && onSaveRaw(job.id)}
                      title="Save downloaded raw file"
                      className="p-2 bg-amber-600 text-white hover:bg-amber-700 rounded-lg text-xs flex items-center gap-1 transition-all"
                    >
                      <Save className="w-3.5 h-3.5" />
                      <span className="text-[11px] font-medium hidden sm:inline">Save Raw</span>
                    </button>
                  )}

                  {(isFailed || isCancelled) && (
                    <button
                      type="button"
                      onClick={() => onRetry(job.id)}
                      title="Retry"
                      className="p-2 bg-white border border-[#E2DCCE] hover:bg-[#F2EDE4] rounded-lg text-xs text-[#161616] transition-all"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                    </button>
                  )}

                  {!isCompleted && !isCancelled && (
                    <button
                      type="button"
                      onClick={() => onCancel(job.id)}
                      title="Cancel"
                      className="p-2 bg-white border border-[#E2DCCE] hover:bg-red-50 hover:text-red-600 rounded-lg text-xs text-[#161616]/70 transition-all"
                    >
                      <XCircle className="w-3.5 h-3.5" />
                    </button>
                  )}

                  {(isCompleted || isFailed || isCancelled) && onDeleteJob && (
                    <button
                      type="button"
                      onClick={() => onDeleteJob(job.id)}
                      title="Remove from queue"
                      className="p-2 bg-white border border-[#E2DCCE] hover:bg-red-50 hover:text-red-600 rounded-lg text-xs text-[#161616]/50 transition-all"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>

              {/* Progress Bar & Stats */}
              <div>
                <div className="w-full bg-[#E2DCCE] rounded-full h-2 overflow-hidden mb-1.5">
                  <div
                    className={`h-full transition-all duration-300 ${
                      isCompleted
                        ? "bg-green-600"
                        : isFailed
                        ? "bg-red-600"
                        : "bg-[#D4603A]"
                    }`}
                    style={{ width: `${Math.max(3, Math.min(100, job.progress))}%` }}
                  />
                </div>

                <div className="flex items-center justify-between text-[11px] font-mono text-[#161616]/60">
                  <span>Progress: {Math.round(job.progress)}%</span>
                  {isDownloading && (
                    <div className="flex items-center gap-3">
                      <span>Speed: {job.speed}</span>
                      <span>ETA: {job.eta}</span>
                    </div>
                  )}
                  {isFailed && job.error_message && (
                    <div className="flex items-center gap-2 text-red-600 max-w-md truncate">
                      <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" />
                      <span className="truncate">{job.error_message}</span>
                    </div>
                  )}
                </div>
              </div>

              {/* Technical Details Expandable Box */}
              {isFailed && (job.technical_details || job.error_message) && (
                <div className="pt-1 border-t border-[#E2DCCE]/60">
                  <button
                    type="button"
                    onClick={() => toggleDetails(job.id)}
                    className="flex items-center gap-1 text-[11px] text-[#161616]/70 hover:text-[#161616] font-mono font-medium py-1 transition-all"
                  >
                    {isExpanded ? (
                      <>
                        <ChevronUp className="w-3 h-3 text-[#D4603A]" />
                        Hide technical details
                      </>
                    ) : (
                      <>
                        <ChevronDown className="w-3 h-3 text-[#D4603A]" />
                        Show technical details (FFmpeg stderr)
                      </>
                    )}
                  </button>

                  {isExpanded && (
                    <div className="mt-2 p-3 bg-[#161616] text-[#E2DCCE] rounded-lg text-[11px] font-mono leading-relaxed overflow-x-auto max-h-48 border border-neutral-700 whitespace-pre-wrap selection:bg-[#D4603A]">
                      {job.technical_details || job.error_message}
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
