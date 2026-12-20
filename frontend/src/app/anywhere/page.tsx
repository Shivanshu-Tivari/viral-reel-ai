"use client";

import React, { useState, useEffect } from "react";
import AnywhereHero from "@/features/anywhere/components/AnywhereHero";
import AnalyzeInput from "@/features/anywhere/components/AnalyzeInput";
import FormatSelector from "@/features/anywhere/components/FormatSelector";
import PlaylistPicker from "@/features/anywhere/components/PlaylistPicker";
import BatchQueueModal from "@/features/anywhere/components/BatchQueueModal";
import DownloadManager from "@/features/anywhere/components/DownloadManager";
import MyDownloadsTab from "@/features/anywhere/components/MyDownloadsTab";
import AnywhereSettingsModal from "@/features/anywhere/components/AnywhereSettingsModal";
import VideoSearchModal from "@/features/anywhere/components/VideoSearchModal";
import {
  AnalyzeResponse,
  DownloadRequestPayload,
  AnywhereJob,
  AnywhereFile,
  AnywhereSettings
} from "@/features/anywhere/types";
import { Download, ListOrdered, FolderDown, Settings, CheckCircle2 } from "lucide-react";

export default function AnywherePage() {
  const [activeTab, setActiveTab] = useState<"downloader" | "queue" | "files">("downloader");
  const [url, setUrl] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [analyzeData, setAnalyzeData] = useState<AnalyzeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Queue & Files State
  const [jobs, setJobs] = useState<AnywhereJob[]>([]);
  const [files, setFiles] = useState<AnywhereFile[]>([]);
  const [settingsData, setSettingsData] = useState<AnywhereSettings | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Modals
  const [isBatchOpen, setIsBatchOpen] = useState(false);
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);

  // Fetch Jobs & Files periodically
  const fetchJobsAndFiles = async () => {
    try {
      const [jobsRes, filesRes] = await Promise.all([
        fetch("/api/anywhere/jobs"),
        fetch("/api/anywhere/files")
      ]);
      if (jobsRes.ok) {
        const jData = await jobsRes.json();
        setJobs(jData);
      }
      if (filesRes.ok) {
        const fData = await filesRes.json();
        setFiles(fData);
      }
    } catch {
      // transient network error
    }
  };

  const fetchSettings = async () => {
    try {
      const res = await fetch("/api/anywhere/settings");
      if (res.ok) {
        const sData = await res.json();
        setSettingsData(sData);
      }
    } catch {
      // transient
    }
  };

  useEffect(() => {
    fetchJobsAndFiles();
    fetchSettings();
    const timer = setInterval(fetchJobsAndFiles, 2000);
    return () => clearInterval(timer);
  }, []);

  // Handle URL Analyze
  const handleAnalyze = async (cookies?: string, deepDetect?: boolean) => {
    if (!url.trim()) return;
    setIsLoading(true);
    setError(null);
    setAnalyzeData(null);

    try {
      const res = await fetch("/api/anywhere/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: url.trim(),
          cookies: cookies || undefined,
          deep_detect: deepDetect || false
        })
      });

      if (!res.ok) {
        const errJson = await res.json().catch(() => ({ detail: "Analysis failed" }));
        throw new Error(errJson.detail || "Failed to analyze link.");
      }

      const data: AnalyzeResponse = await res.json();
      setAnalyzeData(data);
    } catch (err: any) {
      setError(err.message || "Failed to inspect this video link.");
    } finally {
      setIsLoading(false);
    }
  };

  // Handle Single Download
  const handleDownload = async (payload: DownloadRequestPayload) => {
    setIsSubmitting(true);
    try {
      const res = await fetch("/api/anywhere/download", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        const errJson = await res.json().catch(() => ({ detail: "Download queue failed" }));
        throw new Error(errJson.detail || "Could not start download.");
      }
      // Switch tab to active queue to see progress
      setActiveTab("queue");
      fetchJobsAndFiles();
    } catch (err: any) {
      alert(err.message || "Could not enqueue download.");
    } finally {
      setIsSubmitting(false);
    }
  };

  // Handle Batch Download
  const handleBatchDownload = async (urls: string[], options: Partial<DownloadRequestPayload> = {}) => {
    setIsSubmitting(true);
    try {
      const res = await fetch("/api/anywhere/batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          urls,
          options
        })
      });
      if (!res.ok) {
        const errJson = await res.json().catch(() => ({ detail: "Batch failed" }));
        throw new Error(errJson.detail || "Batch request failed.");
      }
      setIsBatchOpen(false);
      setActiveTab("queue");
      fetchJobsAndFiles();
    } catch (err: any) {
      alert(err.message || "Batch submission error.");
    } finally {
      setIsSubmitting(false);
    }
  };

  // Job Controls
  const handlePauseJob = async (id: string) => {
    await fetch(`/api/anywhere/jobs/${id}/pause`, { method: "POST" });
    fetchJobsAndFiles();
  };

  const handleResumeJob = async (id: string) => {
    await fetch(`/api/anywhere/jobs/${id}/resume`, { method: "POST" });
    fetchJobsAndFiles();
  };

  const handleCancelJob = async (id: string) => {
    await fetch(`/api/anywhere/jobs/${id}/cancel`, { method: "POST" });
    fetchJobsAndFiles();
  };

  const handleRetryJob = async (id: string) => {
    await fetch(`/api/anywhere/jobs/${id}/retry`, { method: "POST" });
    fetchJobsAndFiles();
  };

  const handleDeleteJob = async (id: string) => {
    await fetch(`/api/anywhere/jobs/${id}`, { method: "DELETE" });
    fetchJobsAndFiles();
  };

  const handleCleanupQueue = async () => {
    await fetch(`/api/anywhere/queue/cleanup`, { method: "POST" });
    fetchJobsAndFiles();
  };

  const handleSaveRaw = async (id: string) => {
    try {
      const res = await fetch(`/api/anywhere/jobs/${id}/save-raw`, { method: "POST" });
      if (res.ok) {
        fetchJobsAndFiles();
        setActiveTab("files");
      } else {
        const err = await res.json();
        alert(err.detail || "Failed to save raw file.");
      }
    } catch (e: any) {
      alert("Error saving raw file: " + e.message);
    }
  };

  // File Deletion
  const handleDeleteFile = async (id: string) => {
    if (confirm("Are you sure you want to remove this downloaded file?")) {
      await fetch(`/api/anywhere/files/${id}`, { method: "DELETE" });
      fetchJobsAndFiles();
    }
  };

  // Settings Save
  const handleSaveSettings = async (blocklist: string[], ytKey?: string) => {
    const res = await fetch("/api/anywhere/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ blocklist, youtube_api_key: ytKey })
    });
    if (!res.ok) throw new Error("Failed to save settings.");
    fetchSettings();
  };

  // Engine Update
  const handleUpdateEngine = async (): Promise<string> => {
    const res = await fetch("/api/anywhere/engine/update", { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Update failed.");
    fetchSettings();
    return data.message || "Updated successfully.";
  };

  const activeDownloadsCount = jobs.filter(
    (j) => j.status === "downloading" || j.status === "analyzing" || j.status === "queued"
  ).length;

  return (
    <div className="min-h-screen bg-[#FAF7F2] pb-16">
      <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 pt-8 sm:pt-12">
        {/* Hero Section */}
        <AnywhereHero />

        {/* Tab Controls Bar */}
        <div className="flex items-center justify-between border-b border-[#E2DCCE] pb-3 mb-8">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setActiveTab("downloader")}
              className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs sm:text-sm font-medium transition-all ${
                activeTab === "downloader"
                  ? "bg-[#161616] text-white shadow-sm"
                  : "text-[#161616]/70 hover:bg-[#F2EDE4]"
              }`}
            >
              <Download className="w-4 h-4 text-[#D4603A]" />
              Downloader
            </button>

            <button
              type="button"
              onClick={() => setActiveTab("queue")}
              className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs sm:text-sm font-medium transition-all ${
                activeTab === "queue"
                  ? "bg-[#161616] text-white shadow-sm"
                  : "text-[#161616]/70 hover:bg-[#F2EDE4]"
              }`}
            >
              <ListOrdered className="w-4 h-4 text-[#D4603A]" />
              Active Queue
              {activeDownloadsCount > 0 && (
                <span className="ml-1 px-1.5 py-0.2 rounded-full text-[10px] font-mono bg-[#D4603A] text-white">
                  {activeDownloadsCount}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => setActiveTab("files")}
              className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs sm:text-sm font-medium transition-all ${
                activeTab === "files"
                  ? "bg-[#161616] text-white shadow-sm"
                  : "text-[#161616]/70 hover:bg-[#F2EDE4]"
              }`}
            >
              <FolderDown className="w-4 h-4 text-[#D4603A]" />
              My Downloads
              {files.length > 0 && (
                <span className="ml-1 px-1.5 py-0.2 rounded-full text-[10px] font-mono bg-[#161616] text-white">
                  {files.length}
                </span>
              )}
            </button>
          </div>

          <button
            type="button"
            onClick={() => setIsSettingsOpen(true)}
            className="p-2.5 rounded-xl border border-[#E2DCCE] bg-white hover:bg-[#FAF7F2] text-[#161616] transition-all flex items-center gap-1.5 text-xs font-medium"
            title="Anywhere Settings"
          >
            <Settings className="w-4 h-4 text-[#D4603A]" />
            <span className="hidden sm:inline">Settings</span>
          </button>
        </div>

        {/* Tab 1: Downloader */}
        {activeTab === "downloader" && (
          <div className="space-y-6">
            <AnalyzeInput
              url={url}
              setUrl={setUrl}
              onAnalyze={handleAnalyze}
              isLoading={isLoading}
              error={error}
              onOpenBatch={() => setIsBatchOpen(true)}
              onOpenSearch={() => setIsSearchOpen(true)}
            />

            {analyzeData && (
              <>
                {analyzeData.is_playlist ? (
                  <PlaylistPicker
                    title={analyzeData.title}
                    items={analyzeData.playlist_items}
                    onDownloadBatch={(urls) => handleBatchDownload(urls)}
                    isSubmitting={isSubmitting}
                  />
                ) : (
                  <FormatSelector
                    data={analyzeData}
                    onDownload={handleDownload}
                    isSubmitting={isSubmitting}
                  />
                )}
              </>
            )}
          </div>
        )}

        {/* Tab 2: Active Queue */}
        {activeTab === "queue" && (
          <DownloadManager
            jobs={jobs}
            onPause={handlePauseJob}
            onResume={handleResumeJob}
            onCancel={handleCancelJob}
            onRetry={handleRetryJob}
            onDeleteJob={handleDeleteJob}
            onCleanupQueue={handleCleanupQueue}
            onSaveRaw={handleSaveRaw}
          />
        )}

        {/* Tab 3: My Downloads */}
        {activeTab === "files" && (
          <MyDownloadsTab files={files} onDelete={handleDeleteFile} />
        )}

        {/* Modals */}
        <BatchQueueModal
          isOpen={isBatchOpen}
          onClose={() => setIsBatchOpen(false)}
          onSubmitBatch={handleBatchDownload}
          isSubmitting={isSubmitting}
        />

        <VideoSearchModal
          isOpen={isSearchOpen}
          onClose={() => setIsSearchOpen(false)}
          onSelectUrl={(selectedUrl) => {
            setUrl(selectedUrl);
            setActiveTab("downloader");
          }}
        />

        <AnywhereSettingsModal
          isOpen={isSettingsOpen}
          onClose={() => setIsSettingsOpen(false)}
          settings={settingsData}
          onSaveSettings={handleSaveSettings}
          onUpdateEngine={handleUpdateEngine}
        />
      </div>
    </div>
  );
}
