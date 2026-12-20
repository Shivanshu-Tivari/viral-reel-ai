"use client";

import React, { useState } from "react";
import {
  Download,
  Trash2,
  Play,
  Film,
  Music,
  Clock,
  Sparkles,
  Scissors,
  CheckCircle2,
  ExternalLink,
  Volume2
} from "lucide-react";
import { AnywhereFile } from "../types";

interface MyDownloadsTabProps {
  files: AnywhereFile[];
  onDelete: (id: string) => void;
}

export default function MyDownloadsTab({ files, onDelete }: MyDownloadsTabProps) {
  const [activePreview, setActivePreview] = useState<AnywhereFile | null>(null);

  if (files.length === 0) {
    return (
      <div className="bg-white rounded-2xl border border-[#E2DCCE] p-12 text-center shadow-sm">
        <Film className="w-10 h-10 text-[#161616]/30 mx-auto mb-3" />
        <h4 className="font-playfair text-lg font-bold text-[#161616]">No downloaded files yet</h4>
        <p className="text-xs text-[#161616]/60 mt-1">
          Downloaded files will be stored safely here for 24 hours with in-browser previews and direct laptop saving.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6 mb-8">
      {/* Active In-Browser Preview Player */}
      {activePreview && (
        <div className="bg-black/95 rounded-2xl p-4 sm:p-6 shadow-xl border border-black text-white space-y-3 animate-fadeIn">
          <div className="flex items-center justify-between pb-2 border-b border-white/10">
            <span className="font-medium text-sm truncate flex items-center gap-2">
              <Film className="w-4 h-4 text-[#D4603A]" />
              {activePreview.title}
            </span>
            <button
              type="button"
              onClick={() => setActivePreview(null)}
              className="text-xs text-white/60 hover:text-white px-2 py-1 rounded bg-white/10"
            >
              Close Player
            </button>
          </div>

          <div className="flex justify-center bg-black/60 rounded-xl overflow-hidden max-h-[420px]">
            {activePreview.media_type.startsWith("video") ? (
              <video
                src={activePreview.stream_url}
                controls
                autoPlay
                className="max-h-[420px] w-auto max-w-full"
              />
            ) : activePreview.media_type.startsWith("audio") ? (
              <div className="p-8 w-full flex flex-col items-center justify-center space-y-4">
                <Music className="w-12 h-12 text-[#D4603A] animate-pulse" />
                <audio src={activePreview.stream_url} controls autoPlay className="w-full max-w-md" />
              </div>
            ) : (
              <div className="p-8 text-center text-xs text-white/70">
                Preview not available for this file format. Use download button below.
              </div>
            )}
          </div>
        </div>
      )}

      {/* Files Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {files.map((file) => {
          const isVideo = file.media_type.startsWith("video");
          const isAudio = file.media_type.startsWith("audio");

          return (
            <div
              key={file.id}
              className="bg-white rounded-2xl border border-[#E2DCCE] p-5 shadow-sm space-y-4 flex flex-col justify-between transition-all hover:shadow-md"
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="p-1.5 rounded-lg bg-[#FAF7F2] border border-[#E2DCCE] text-[#D4603A]">
                      {isVideo ? <Film className="w-4 h-4" /> : isAudio ? <Music className="w-4 h-4" /> : <Clock className="w-4 h-4" />}
                    </span>
                    <span className="font-mono text-[11px] text-[#161616]/60">
                      {file.file_size_formatted}
                    </span>
                  </div>

                  {/* 24-Hour Countdown */}
                  <div className="flex items-center gap-1 text-[11px] font-mono text-[#D4603A] bg-[#D4603A]/10 px-2 py-0.5 rounded-full">
                    <Clock className="w-3 h-3" />
                    <span>Expires in {file.hours_remaining}h</span>
                  </div>
                </div>

                <h4 className="font-playfair font-bold text-base text-[#161616] line-clamp-2 leading-snug">
                  {file.title}
                </h4>
                <p className="text-[11px] font-mono text-[#161616]/50 truncate">{file.filename}</p>
              </div>

              {/* Action Buttons */}
              <div className="space-y-2 pt-3 border-t border-[#E2DCCE]">
                <div className="flex items-center gap-2">
                  {(isVideo || isAudio) && (
                    <button
                      type="button"
                      onClick={() => setActivePreview(file)}
                      className="px-3 py-2 bg-[#FAF7F2] hover:bg-[#F2EDE4] border border-[#E2DCCE] rounded-xl text-xs font-medium text-[#161616] flex items-center gap-1.5 transition-all"
                    >
                      <Play className="w-3.5 h-3.5 text-[#D4603A]" />
                      Preview
                    </button>
                  )}

                  <a
                    href={
                      typeof window !== "undefined" && window.location.port === "3000"
                        ? `${window.location.protocol}//${window.location.hostname}:8001${file.download_url}`
                        : file.download_url
                    }
                    download={file.filename}
                    className="flex-1 px-3 py-2 bg-[#161616] hover:bg-[#333] text-white rounded-xl text-xs font-medium shadow-sm transition-all flex items-center justify-center gap-1.5"
                  >
                    <Download className="w-3.5 h-3.5 text-[#D4603A]" />
                    Save to Device
                  </a>

                  <button
                    type="button"
                    onClick={() => onDelete(file.id)}
                    className="p-2 bg-white border border-[#E2DCCE] hover:bg-red-50 hover:text-red-600 rounded-xl text-[#161616]/60 transition-all"
                    title="Delete"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>

                {/* One-Way Integration Buttons */}
                <div className="flex items-center gap-2 pt-1">
                  <a
                    href={`/?source_file=${encodeURIComponent(file.download_url)}`}
                    className="flex-1 py-1.5 px-2 bg-[#FAF7F2] hover:bg-[#F2EDE4] border border-[#E2DCCE] rounded-lg text-[11px] font-medium text-[#161616]/80 hover:text-[#161616] flex items-center justify-center gap-1 transition-all"
                  >
                    <Sparkles className="w-3 h-3 text-[#D4603A]" />
                    Send to Shorts Maker
                  </a>
                  <a
                    href={`/downloader?file_id=${file.id}`}
                    className="flex-1 py-1.5 px-2 bg-[#FAF7F2] hover:bg-[#F2EDE4] border border-[#E2DCCE] rounded-lg text-[11px] font-medium text-[#161616]/80 hover:text-[#161616] flex items-center justify-center gap-1 transition-all"
                  >
                    <Scissors className="w-3 h-3 text-[#D4603A]" />
                    Open in Downloader & Editor
                  </a>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
