"use client";

import React, { useState } from "react";
import { Link2, Search, Sparkles, Layers, Cookie, AlertCircle, RefreshCw, Upload, Eye } from "lucide-react";

interface AnalyzeInputProps {
  url: string;
  setUrl: (url: string) => void;
  onAnalyze: (cookies?: string, deepDetect?: boolean) => void;
  isLoading: boolean;
  error: string | null;
  onOpenBatch: () => void;
  onOpenSearch: () => void;
}

export default function AnalyzeInput({
  url,
  setUrl,
  onAnalyze,
  isLoading,
  error,
  onOpenBatch,
  onOpenSearch
}: AnalyzeInputProps) {
  const [deepDetect, setDeepDetect] = useState(false);
  const [showCookies, setShowCookies] = useState(false);
  const [cookies, setCookies] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim()) return;
    onAnalyze(showCookies ? cookies : undefined, deepDetect);
  };

  const handlePaste = async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) setUrl(text.trim());
    } catch {
      // Fallback
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-[#E2DCCE] p-5 sm:p-6 shadow-sm mb-8">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-[#161616]/40">
              <Link2 className="w-5 h-5" />
            </div>
            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="Paste any video, stream, or webpage URL (e.g. YouTube, Vimeo, direct .mp4/.m3u8)..."
              disabled={isLoading}
              className="w-full pl-11 pr-20 py-3.5 bg-[#FAF7F2] border border-[#E2DCCE] rounded-xl text-sm text-[#161616] placeholder-[#161616]/40 focus:outline-none focus:ring-2 focus:ring-[#D4603A]/20 focus:border-[#D4603A] transition-all"
            />
            <button
              type="button"
              onClick={handlePaste}
              className="absolute inset-y-1.5 right-2 px-2.5 py-1 text-xs font-mono uppercase bg-white border border-[#E2DCCE] text-[#161616]/70 hover:text-[#161616] rounded-lg transition-all"
            >
              Paste
            </button>
          </div>

          <button
            type="submit"
            disabled={isLoading || !url.trim()}
            className="px-6 py-3.5 bg-[#D4603A] hover:bg-[#bf5230] text-white rounded-xl text-sm font-medium shadow-sm hover:shadow transition-all flex items-center justify-center gap-2 flex-shrink-0 disabled:opacity-50"
          >
            {isLoading ? (
              <>
                <RefreshCw className="w-4 h-4 animate-spin" />
                <span>Analyzing...</span>
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                <span>Analyze Link</span>
              </>
            )}
          </button>
        </div>

        {/* Options Row */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-1 text-xs text-[#161616]/75">
          <div className="flex items-center gap-4">
            <label className="flex items-center gap-1.5 cursor-pointer select-none hover:text-[#161616]">
              <input
                type="checkbox"
                checked={deepDetect}
                onChange={(e) => setDeepDetect(e.target.checked)}
                className="w-3.5 h-3.5 rounded border-[#E2DCCE] text-[#D4603A] focus:ring-[#D4603A]"
              />
              <span className="flex items-center gap-1">
                <Eye className="w-3.5 h-3.5 text-[#D4603A]" />
                Deep Detect (Headless HTML Sniff)
              </span>
            </label>

            <button
              type="button"
              onClick={() => setShowCookies(!showCookies)}
              className="flex items-center gap-1 hover:text-[#161616] font-medium"
            >
              <Cookie className="w-3.5 h-3.5 text-[#D4603A]" />
              {showCookies ? "Hide Cookies" : "Add Custom Cookies"}
            </button>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onOpenBatch}
              className="px-3 py-1.5 bg-[#FAF7F2] hover:bg-[#F2EDE4] border border-[#E2DCCE] rounded-lg text-xs font-medium text-[#161616] transition-all flex items-center gap-1.5"
            >
              <Layers className="w-3.5 h-3.5 text-[#D4603A]" />
              Batch Download
            </button>
            <button
              type="button"
              onClick={onOpenSearch}
              className="px-3 py-1.5 bg-[#FAF7F2] hover:bg-[#F2EDE4] border border-[#E2DCCE] rounded-lg text-xs font-medium text-[#161616] transition-all flex items-center gap-1.5"
            >
              <Search className="w-3.5 h-3.5 text-[#D4603A]" />
              Search Web
            </button>
          </div>
        </div>

        {/* Custom Cookies Area */}
        {showCookies && (
          <div className="p-3.5 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] space-y-2 animate-fadeIn">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-[#161616]">Netscape Cookies / Header:</span>
              <span className="text-[#161616]/60">Used once for this download, never saved to disk permanently.</span>
            </div>
            <textarea
              value={cookies}
              onChange={(e) => setCookies(e.target.value)}
              placeholder="Paste cookies.txt contents or session header if this video requires authentication..."
              rows={3}
              className="w-full p-2.5 bg-white border border-[#E2DCCE] rounded-lg font-mono text-xs text-[#161616] focus:outline-none focus:ring-1 focus:ring-[#D4603A]"
            />
          </div>
        )}

        {/* Friendly Error Display */}
        {error && (
          <div className="p-4 bg-red-50 border border-red-200 rounded-xl text-red-700 text-sm flex items-start gap-3 animate-fadeIn">
            <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5 text-red-500" />
            <div className="space-y-1.5 flex-1">
              <p className="font-medium">{error}</p>
              <div className="flex flex-wrap items-center gap-2 pt-1">
                <a
                  href="/"
                  className="inline-flex items-center gap-1 px-2.5 py-1 bg-white border border-red-300 rounded text-xs font-medium text-red-700 hover:bg-red-100 transition-all"
                >
                  <Upload className="w-3 h-3" />
                  Upload file instead
                </a>
                {!deepDetect && (
                  <button
                    type="button"
                    onClick={() => {
                      setDeepDetect(true);
                      onAnalyze(showCookies ? cookies : undefined, true);
                    }}
                    className="inline-flex items-center gap-1 px-2.5 py-1 bg-white border border-red-300 rounded text-xs font-medium text-red-700 hover:bg-red-100 transition-all"
                  >
                    <Eye className="w-3 h-3" />
                    Try Deep detect mode
                  </button>
                )}
              </div>
            </div>
          </div>
        )}
      </form>
    </div>
  );
}
