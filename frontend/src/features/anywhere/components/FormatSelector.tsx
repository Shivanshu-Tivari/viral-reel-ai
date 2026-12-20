"use client";

import React, { useState } from "react";
import {
  Download,
  Film,
  Music,
  FileText,
  Image as ImageIcon,
  Clock,
  User,
  Sliders,
  CheckCircle2,
  ExternalLink,
  Scissors
} from "lucide-react";
import { AnalyzeResponse, DownloadRequestPayload } from "../types";

interface FormatSelectorProps {
  data: AnalyzeResponse;
  onDownload: (payload: DownloadRequestPayload) => void;
  isSubmitting: boolean;
}

export default function FormatSelector({ data, onDownload, isSubmitting }: FormatSelectorProps) {
  const [downloadType, setDownloadType] = useState<
    "video_audio" | "video_only" | "audio_only" | "subtitles_only" | "thumbnail_only"
  >("video_audio");
  const [quality, setQuality] = useState<string>("best");
  const [container, setContainer] = useState<string>("mp4");
  const [audioFormat, setAudioFormat] = useState<string>("mp3");
  const [subtitleLang, setSubtitleLang] = useState<string>(
    data.available_subtitles?.[0]?.lang || "en"
  );
  const [enableTrim, setEnableTrim] = useState<boolean>(false);
  const [startTime, setStartTime] = useState<number>(0);
  const [endTime, setEndTime] = useState<number>(data.duration || 60);

  const handleSubmit = (overrideUrl?: string) => {
    onDownload({
      url: overrideUrl || data.url,
      title: data.title,
      download_type: downloadType,
      quality: quality,
      container: downloadType === "audio_only" ? audioFormat : container,
      audio_format: audioFormat,
      subtitle_lang: subtitleLang,
      start_time: enableTrim ? startTime : undefined,
      end_time: enableTrim ? endTime : undefined
    });
  };

  return (
    <div className="bg-white rounded-2xl border border-[#E2DCCE] p-6 shadow-sm mb-8 space-y-6">
      {/* Media Header Card */}
      <div className="flex flex-col sm:flex-row gap-5 pb-6 border-b border-[#E2DCCE]">
        {data.thumbnail ? (
          <div className="relative w-full sm:w-56 h-32 rounded-xl overflow-hidden bg-black/5 flex-shrink-0">
            <img
              src={data.thumbnail}
              alt={data.title}
              className="w-full h-full object-cover"
            />
            {data.duration_formatted && (
              <span className="absolute bottom-2 right-2 bg-black/80 text-white font-mono text-[11px] px-2 py-0.5 rounded">
                {data.duration_formatted}
              </span>
            )}
          </div>
        ) : (
          <div className="w-full sm:w-56 h-32 rounded-xl bg-[#FAF7F2] border border-[#E2DCCE] flex items-center justify-center text-[#161616]/30 flex-shrink-0">
            <Film className="w-10 h-10" />
          </div>
        )}

        <div className="flex-1 space-y-2">
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded text-[11px] font-mono uppercase bg-[#FAF7F2] border border-[#E2DCCE] text-[#161616]">
              {data.source_type}
            </span>
            <span className="text-xs text-[#161616]/50 flex items-center gap-1">
              <User className="w-3 h-3" />
              {data.uploader || "Creator"}
            </span>
            {data.duration_formatted && (
              <span className="text-xs text-[#161616]/50 flex items-center gap-1">
                <Clock className="w-3 h-3" />
                {data.duration_formatted}
              </span>
            )}
          </div>

          <h2 className="font-playfair text-xl sm:text-2xl font-bold text-[#161616] line-clamp-2 leading-snug">
            {data.title}
          </h2>

          {data.description && (
            <p className="text-xs text-[#161616]/60 line-clamp-2 leading-relaxed">
              {data.description}
            </p>
          )}
        </div>
      </div>

      {/* Discovered Webpage Media (If extracted from HTML) */}
      {data.discovered_media?.length > 0 && (
        <div className="p-4 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] space-y-3">
          <div className="text-xs font-semibold text-[#161616] flex items-center gap-2">
            <span>Discovered Embedded Video Sources ({data.discovered_media.length}):</span>
          </div>
          <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
            {data.discovered_media.map((med, idx) => (
              <div
                key={idx}
                className="flex items-center justify-between p-2.5 bg-white rounded-lg border border-[#E2DCCE] text-xs"
              >
                <div className="truncate mr-3">
                  <span className="font-mono uppercase font-bold text-[#D4603A] mr-2">[{med.type}]</span>
                  <span className="text-[#161616] font-medium">{med.note || med.url}</span>
                </div>
                <button
                  type="button"
                  onClick={() => handleSubmit(med.url)}
                  disabled={isSubmitting}
                  className="px-3 py-1 bg-[#161616] hover:bg-[#333] text-white rounded text-xs font-medium flex items-center gap-1 flex-shrink-0"
                >
                  <Download className="w-3 h-3" />
                  Download This
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 1. Media Type Selector */}
      <div className="space-y-2.5">
        <label className="text-xs font-semibold uppercase tracking-wider text-[#161616]/70">
          1. Select Media Type
        </label>
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
          {[
            { id: "video_audio", label: "Video + Audio", icon: Film },
            { id: "video_only", label: "Video Only", icon: Film },
            { id: "audio_only", label: "Audio Only", icon: Music },
            { id: "subtitles_only", label: "Subtitles", icon: FileText },
            { id: "thumbnail_only", label: "Thumbnail", icon: ImageIcon },
          ].map((item) => {
            const Icon = item.icon;
            const isSelected = downloadType === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setDownloadType(item.id as any)}
                className={`flex flex-col items-center justify-center p-3 rounded-xl border text-xs font-medium transition-all ${
                  isSelected
                    ? "bg-[#161616] text-white border-[#161616] shadow-sm"
                    : "bg-[#FAF7F2] text-[#161616]/80 border-[#E2DCCE] hover:bg-[#F2EDE4]"
                }`}
              >
                <Icon className={`w-4 h-4 mb-1.5 ${isSelected ? "text-[#D4603A]" : "text-[#161616]/60"}`} />
                {item.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* 2. Format / Quality Controls */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
        {/* Quality or Audio Format */}
        {downloadType !== "audio_only" && downloadType !== "subtitles_only" && downloadType !== "thumbnail_only" && (
          <div className="space-y-2">
            <label className="text-xs font-semibold uppercase tracking-wider text-[#161616]/70">
              Resolution / Quality
            </label>
            <select
              value={quality}
              onChange={(e) => setQuality(e.target.value)}
              className="w-full p-2.5 bg-[#FAF7F2] border border-[#E2DCCE] rounded-xl text-sm font-medium text-[#161616] focus:outline-none focus:ring-1 focus:ring-[#D4603A]"
            >
              {data.available_qualities?.length > 0 ? (
                data.available_qualities.map((q) => (
                  <option key={q} value={q.toLowerCase()}>
                    {q === "Best" ? "Best Available (Highest Quality)" : q}
                  </option>
                ))
              ) : (
                <>
                  <option value="best">Best Available Quality</option>
                  <option value="1080p">1080p Full HD</option>
                  <option value="720p">720p HD</option>
                  <option value="480p">480p SD</option>
                </>
              )}
            </select>
          </div>
        )}

        {downloadType === "audio_only" && (
          <div className="space-y-2">
            <label className="text-xs font-semibold uppercase tracking-wider text-[#161616]/70">
              Audio Codec / Format
            </label>
            <div className="grid grid-cols-4 gap-2">
              {["mp3", "m4a", "wav", "flac"].map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  onClick={() => setAudioFormat(fmt)}
                  className={`p-2.5 rounded-xl border text-xs font-mono uppercase font-medium transition-all ${
                    audioFormat === fmt
                      ? "bg-[#D4603A] text-white border-[#D4603A]"
                      : "bg-[#FAF7F2] border-[#E2DCCE] text-[#161616] hover:bg-[#F2EDE4]"
                  }`}
                >
                  {fmt}
                </button>
              ))}
            </div>
          </div>
        )}

        {downloadType === "subtitles_only" && (
          <div className="space-y-2">
            <label className="text-xs font-semibold uppercase tracking-wider text-[#161616]/70">
              Subtitle Language
            </label>
            <select
              value={subtitleLang}
              onChange={(e) => setSubtitleLang(e.target.value)}
              className="w-full p-2.5 bg-[#FAF7F2] border border-[#E2DCCE] rounded-xl text-sm font-medium text-[#161616] focus:outline-none focus:ring-1 focus:ring-[#D4603A]"
            >
              {data.available_subtitles?.length > 0 ? (
                data.available_subtitles.map((s) => (
                  <option key={s.lang} value={s.lang}>
                    {s.name}
                  </option>
                ))
              ) : (
                <option value="en">English (Default)</option>
              )}
            </select>
          </div>
        )}

        {/* Container format */}
        {downloadType !== "audio_only" && downloadType !== "thumbnail_only" && (
          <div className="space-y-2">
            <label className="text-xs font-semibold uppercase tracking-wider text-[#161616]/70">
              Container / Extension
            </label>
            <div className="grid grid-cols-3 gap-2">
              {downloadType === "subtitles_only" ? (
                ["vtt", "srt"].map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setContainer(c)}
                    className={`p-2.5 rounded-xl border text-xs font-mono uppercase font-medium transition-all ${
                      container === c
                        ? "bg-[#D4603A] text-white border-[#D4603A]"
                        : "bg-[#FAF7F2] border-[#E2DCCE] text-[#161616] hover:bg-[#F2EDE4]"
                    }`}
                  >
                    {c}
                  </button>
                ))
              ) : (
                ["mp4", "mkv", "webm"].map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setContainer(c)}
                    className={`p-2.5 rounded-xl border text-xs font-mono uppercase font-medium transition-all ${
                      container === c
                        ? "bg-[#D4603A] text-white border-[#D4603A]"
                        : "bg-[#FAF7F2] border-[#E2DCCE] text-[#161616] hover:bg-[#F2EDE4]"
                    }`}
                  >
                    {c}
                  </button>
                ))
              )}
            </div>
          </div>
        )}
      </div>

      {/* 3. Optional Time Range Trim (--download-sections) */}
      <div className="pt-2 border-t border-[#E2DCCE] space-y-3">
        <div className="flex items-center justify-between">
          <label className="flex items-center gap-2 cursor-pointer select-none text-xs font-semibold uppercase tracking-wider text-[#161616]/80">
            <input
              type="checkbox"
              checked={enableTrim}
              onChange={(e) => setEnableTrim(e.target.checked)}
              className="w-4 h-4 rounded border-[#E2DCCE] text-[#D4603A] focus:ring-[#D4603A]"
            />
            <Scissors className="w-3.5 h-3.5 text-[#D4603A]" />
            Download Custom Time Range Only
          </label>
          {enableTrim && (
            <span className="text-xs font-mono text-[#D4603A] font-medium">
              Duration: {Math.max(0, endTime - startTime)}s
            </span>
          )}
        </div>

        {enableTrim && (
          <div className="grid grid-cols-2 gap-4 p-3 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] animate-fadeIn">
            <div>
              <span className="text-xs text-[#161616]/60 block mb-1">Start Time (seconds):</span>
              <input
                type="number"
                min={0}
                max={endTime}
                value={startTime}
                onChange={(e) => setStartTime(Math.max(0, Number(e.target.value)))}
                className="w-full p-2 bg-white border border-[#E2DCCE] rounded-lg text-xs font-mono text-[#161616]"
              />
            </div>
            <div>
              <span className="text-xs text-[#161616]/60 block mb-1">End Time (seconds):</span>
              <input
                type="number"
                min={startTime + 1}
                value={endTime}
                onChange={(e) => setEndTime(Math.max(startTime + 1, Number(e.target.value)))}
                className="w-full p-2 bg-white border border-[#E2DCCE] rounded-lg text-xs font-mono text-[#161616]"
              />
            </div>
          </div>
        )}
      </div>

      {/* Download Action Button */}
      <div className="pt-4">
        <button
          type="button"
          onClick={() => handleSubmit()}
          disabled={isSubmitting}
          className="w-full py-4 bg-[#D4603A] hover:bg-[#bf5230] text-white rounded-xl font-medium text-base shadow-sm hover:shadow transition-all flex items-center justify-center gap-2.5 disabled:opacity-50"
        >
          <Download className="w-5 h-5" />
          {isSubmitting ? "Queueing Download..." : "Start Download"}
        </button>
      </div>
    </div>
  );
}
