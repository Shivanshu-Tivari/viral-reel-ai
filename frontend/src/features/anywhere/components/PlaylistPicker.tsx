"use client";

import React, { useState } from "react";
import { ListVideo, CheckSquare, Square, Download, Clock, Check } from "lucide-react";
import { PlaylistItem } from "../types";

interface PlaylistPickerProps {
  title: string;
  items: PlaylistItem[];
  onDownloadBatch: (urls: string[]) => void;
  isSubmitting: boolean;
}

export default function PlaylistPicker({ title, items, onDownloadBatch, isSubmitting }: PlaylistPickerProps) {
  const [selectedIds, setSelectedIds] = useState<Set<string>>(
    new Set(items.map((it) => it.id))
  );

  const toggleSelectAll = () => {
    if (selectedIds.size === items.length) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(items.map((it) => it.id)));
    }
  };

  const toggleItem = (id: string) => {
    const next = new Set(selectedIds);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelectedIds(next);
  };

  const handleDownload = () => {
    const chosenUrls = items
      .filter((it) => selectedIds.has(it.id))
      .map((it) => it.url);
    if (chosenUrls.length > 0) {
      onDownloadBatch(chosenUrls);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-[#E2DCCE] p-6 shadow-sm mb-8 space-y-4">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 pb-4 border-b border-[#E2DCCE]">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[#FAF7F2] border border-[#E2DCCE] flex items-center justify-center text-[#D4603A]">
            <ListVideo className="w-5 h-5" />
          </div>
          <div>
            <h3 className="font-playfair text-xl font-bold text-[#161616]">{title}</h3>
            <span className="text-xs text-[#161616]/60">
              {items.length} videos detected • {selectedIds.size} selected
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2 w-full sm:w-auto">
          <button
            type="button"
            onClick={toggleSelectAll}
            className="px-3 py-2 bg-[#FAF7F2] border border-[#E2DCCE] hover:bg-[#F2EDE4] rounded-xl text-xs font-medium text-[#161616] flex items-center gap-1.5 transition-all"
          >
            {selectedIds.size === items.length ? (
              <>
                <Square className="w-3.5 h-3.5 text-[#D4603A]" />
                Deselect All
              </>
            ) : (
              <>
                <CheckSquare className="w-3.5 h-3.5 text-[#D4603A]" />
                Select All
              </>
            )}
          </button>

          <button
            type="button"
            onClick={handleDownload}
            disabled={selectedIds.size === 0 || isSubmitting}
            className="flex-1 sm:flex-initial px-4 py-2 bg-[#D4603A] hover:bg-[#bf5230] text-white rounded-xl text-xs font-medium shadow-sm transition-all flex items-center justify-center gap-1.5 disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" />
            Download Selected ({selectedIds.size})
          </button>
        </div>
      </div>

      {/* Playlist Items List */}
      <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
        {items.map((item, idx) => {
          const isChecked = selectedIds.has(item.id);
          return (
            <div
              key={item.id}
              onClick={() => toggleItem(item.id)}
              className={`flex items-center justify-between p-3 rounded-xl border text-xs cursor-pointer transition-all ${
                isChecked
                  ? "bg-[#FAF7F2] border-[#D4603A]/40 shadow-xs"
                  : "bg-white border-[#E2DCCE] hover:bg-[#FAF7F2]/60"
              }`}
            >
              <div className="flex items-center gap-3 truncate mr-3">
                <input
                  type="checkbox"
                  checked={isChecked}
                  onChange={() => {}} // handled by div click
                  className="w-4 h-4 rounded border-[#E2DCCE] text-[#D4603A] focus:ring-[#D4603A]"
                />
                <span className="font-mono text-[#161616]/40 w-5">#{idx + 1}</span>
                {item.thumbnail && (
                  <img
                    src={item.thumbnail}
                    alt={item.title}
                    className="w-12 h-8 rounded object-cover flex-shrink-0"
                  />
                )}
                <span className="font-medium text-[#161616] truncate">{item.title}</span>
              </div>

              {item.duration && item.duration > 0 && (
                <span className="font-mono text-[11px] text-[#161616]/50 flex items-center gap-1 flex-shrink-0">
                  <Clock className="w-3 h-3" />
                  {Math.round(item.duration)}s
                </span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
