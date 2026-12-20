"use client";

import React, { useState } from "react";
import { X, Layers, Download, AlertCircle } from "lucide-react";
import { DownloadRequestPayload } from "../types";

interface BatchQueueModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmitBatch: (urls: string[], options: Partial<DownloadRequestPayload>) => void;
  isSubmitting: boolean;
}

export default function BatchQueueModal({
  isOpen,
  onClose,
  onSubmitBatch,
  isSubmitting
}: BatchQueueModalProps) {
  const [urlsText, setUrlsText] = useState("");
  const [downloadType, setDownloadType] = useState<"video_audio" | "audio_only">("video_audio");
  const [quality, setQuality] = useState("best");

  if (!isOpen) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const urls = urlsText
      .split("\n")
      .map((u) => u.trim())
      .filter((u) => u.length > 0 && (u.startsWith("http://") || u.startsWith("https://")));

    if (urls.length === 0) return;

    onSubmitBatch(urls, {
      download_type: downloadType,
      quality: quality,
      container: downloadType === "audio_only" ? "mp3" : "mp4",
      audio_format: "mp3"
    });
    setUrlsText("");
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl border border-[#E2DCCE] max-w-lg w-full p-6 shadow-xl space-y-4 animate-scaleUp">
        <div className="flex items-center justify-between pb-3 border-b border-[#E2DCCE]">
          <div className="flex items-center gap-2">
            <Layers className="w-5 h-5 text-[#D4603A]" />
            <h3 className="font-playfair text-xl font-bold text-[#161616]">Batch Link Downloader</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-black/5 text-[#161616]/60 hover:text-[#161616]"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-[#161616]/70 mb-1.5">
              Paste Links (One URL per line):
            </label>
            <textarea
              value={urlsText}
              onChange={(e) => setUrlsText(e.target.value)}
              placeholder="https://youtube.com/watch?v=...&#10;https://vimeo.com/...&#10;https://example.com/video.mp4"
              rows={6}
              required
              className="w-full p-3 bg-[#FAF7F2] border border-[#E2DCCE] rounded-xl font-mono text-xs text-[#161616] focus:outline-none focus:ring-1 focus:ring-[#D4603A]"
            />
            <span className="text-[11px] text-[#161616]/50 block mt-1">
              Links will be enqueued in the Anywhere worker queue (processed 3 at a time).
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-semibold uppercase tracking-wider text-[#161616]/70 block mb-1">
                Type
              </label>
              <select
                value={downloadType}
                onChange={(e) => setDownloadType(e.target.value as any)}
                className="w-full p-2.5 bg-[#FAF7F2] border border-[#E2DCCE] rounded-xl text-xs text-[#161616]"
              >
                <option value="video_audio">Video + Audio (MP4)</option>
                <option value="audio_only">Audio Only (MP3)</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold uppercase tracking-wider text-[#161616]/70 block mb-1">
                Quality
              </label>
              <select
                value={quality}
                onChange={(e) => setQuality(e.target.value)}
                className="w-full p-2.5 bg-[#FAF7F2] border border-[#E2DCCE] rounded-xl text-xs text-[#161616]"
              >
                <option value="best">Best Available</option>
                <option value="1080p">1080p Full HD</option>
                <option value="720p">720p HD</option>
                <option value="480p">480p SD</option>
              </select>
            </div>
          </div>

          <div className="pt-2 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2.5 rounded-xl border border-[#E2DCCE] text-xs font-medium text-[#161616] hover:bg-[#FAF7F2]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting || !urlsText.trim()}
              className="px-5 py-2.5 bg-[#D4603A] hover:bg-[#bf5230] text-white rounded-xl text-xs font-medium shadow-sm transition-all flex items-center gap-1.5 disabled:opacity-50"
            >
              <Download className="w-3.5 h-3.5" />
              {isSubmitting ? "Queueing..." : "Enqueue All"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
