"use client";

import React, { useState } from "react";
import { X, Search, Film, Check, RefreshCw } from "lucide-react";

interface SearchResultItem {
  url: string;
  title: string;
  uploader: string;
  thumbnail: string;
}

interface VideoSearchModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSelectUrl: (url: string) => void;
}

export default function VideoSearchModal({
  isOpen,
  onClose,
  onSelectUrl
}: VideoSearchModalProps) {
  const [query, setQuery] = useState("");
  const [isSearching, setIsSearching] = useState(false);
  const [results, setResults] = useState<SearchResultItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setIsSearching(true);
    setError(null);

    try {
      const res = await fetch(`/api/anywhere/search?q=${encodeURIComponent(query.trim())}`);
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Search failed" }));
        throw new Error(err.detail || "Search failed.");
      }
      const data = await res.json();
      setResults(data.results || []);
    } catch (err: any) {
      setError(err.message || "Failed to search videos.");
    } finally {
      setIsSearching(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl border border-[#E2DCCE] max-w-xl w-full p-6 shadow-xl space-y-4 animate-scaleUp max-h-[85vh] flex flex-col">
        <div className="flex items-center justify-between pb-3 border-b border-[#E2DCCE]">
          <div className="flex items-center gap-2">
            <Search className="w-5 h-5 text-[#D4603A]" />
            <h3 className="font-playfair text-xl font-bold text-[#161616]">Search Video</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-black/5 text-[#161616]/60 hover:text-[#161616]"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSearch} className="flex gap-2">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search keywords (e.g. funny moments, tech news)..."
            className="flex-1 p-3 bg-[#FAF7F2] border border-[#E2DCCE] rounded-xl text-xs text-[#161616] focus:outline-none focus:ring-1 focus:ring-[#D4603A]"
          />
          <button
            type="submit"
            disabled={isSearching || !query.trim()}
            className="px-5 py-3 bg-[#D4603A] hover:bg-[#bf5230] text-white rounded-xl text-xs font-medium shadow-sm transition-all flex items-center gap-1.5 disabled:opacity-50"
          >
            {isSearching ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Search className="w-3.5 h-3.5" />}
            Search
          </button>
        </form>

        {error && (
          <p className="text-xs text-red-600 bg-red-50 p-2.5 rounded-lg border border-red-200">
            {error}
          </p>
        )}

        <div className="flex-1 overflow-y-auto space-y-2 pr-1">
          {results.length === 0 && !isSearching && !error && (
            <div className="text-center py-8 text-xs text-[#161616]/40">
              Enter keywords above to find and download video clips directly.
            </div>
          )}

          {results.map((item, idx) => (
            <div
              key={idx}
              className="flex items-center justify-between p-2.5 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE] text-xs gap-3 hover:bg-[#F2EDE4] transition-all"
            >
              <div className="flex items-center gap-3 truncate flex-1">
                {item.thumbnail ? (
                  <img
                    src={item.thumbnail}
                    alt={item.title}
                    className="w-16 h-10 rounded-lg object-cover flex-shrink-0"
                  />
                ) : (
                  <div className="w-16 h-10 rounded-lg bg-black/10 flex items-center justify-center flex-shrink-0">
                    <Film className="w-4 h-4 text-[#161616]/40" />
                  </div>
                )}
                <div className="truncate">
                  <h5 className="font-medium text-[#161616] truncate">{item.title}</h5>
                  <span className="text-[11px] text-[#161616]/50">{item.uploader}</span>
                </div>
              </div>

              <button
                type="button"
                onClick={() => {
                  onSelectUrl(item.url);
                  onClose();
                }}
                className="px-3 py-1.5 bg-[#161616] hover:bg-[#333] text-white rounded-lg text-xs font-medium flex items-center gap-1 flex-shrink-0"
              >
                <Check className="w-3 h-3 text-[#D4603A]" />
                Select
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
