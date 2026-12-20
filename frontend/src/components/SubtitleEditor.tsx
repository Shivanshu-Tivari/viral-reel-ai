"use client";

import { useState } from "react";
import { SubtitleSegment } from "@/lib/types";
import { Type, Palette, AlignCenter, RefreshCw, Check, Sparkles } from "lucide-react";

interface SubtitleEditorProps {
  initialSubtitles: SubtitleSegment[];
  onSave: (updatedSubtitles: SubtitleSegment[], style: any) => Promise<void>;
  isLoading?: boolean;
}

export default function SubtitleEditor({
  initialSubtitles,
  onSave,
  isLoading = false,
}: SubtitleEditorProps) {
  const [subtitles, setSubtitles] = useState<SubtitleSegment[]>(initialSubtitles || []);
  const [fontFamily, setFontFamily] = useState("Montserrat");
  const [fontSize, setFontSize] = useState(24);
  const [highlightColor, setHighlightColor] = useState("#FFE600"); // TikTok gold/yellow
  const [primaryColor, setPrimaryColor] = useState("#FFFFFF");
  const [position, setPosition] = useState<"middle" | "bottom">("bottom");
  const [savedSuccess, setSavedSuccess] = useState(false);

  const handleTextChange = (index: number, newText: string) => {
    const updated = [...subtitles];
    updated[index].text = newText;
    
    // Also update words evenly
    const words = newText.split(" ");
    const seg = updated[index];
    const dur = seg.end - seg.start;
    const wDur = dur / Math.max(1, words.length);
    seg.words = words.map((w, wIdx) => ({
      word: w,
      start: Number((seg.start + wIdx * wDur).toFixed(2)),
      end: Number((seg.start + (wIdx + 1) * wDur).toFixed(2)),
    }));

    setSubtitles(updated);
  };

  const handleApply = async () => {
    // Convert hex to ASS color (&HAABBGGRR)
    // #FFE600 -> &H0000E6FF
    const hexToAss = (hex: string) => {
      const clean = hex.replace("#", "");
      if (clean.length === 6) {
        const r = clean.substring(0, 2);
        const g = clean.substring(2, 4);
        const b = clean.substring(4, 6);
        return `&H00${b}${g}${r}`.toUpperCase();
      }
      return "&H00FFFFFF";
    };

    const stylePayload = {
      font_name: fontFamily,
      font_size: fontSize,
      primary_color: hexToAss(primaryColor),
      highlight_color: hexToAss(highlightColor),
      alignment: position === "middle" ? 5 : 2,
      margin_v: position === "middle" ? 0 : 80,
    };

    await onSave(subtitles, stylePayload);
    setSavedSuccess(true);
    setTimeout(() => setSavedSuccess(false), 3000);
  };

  return (
    <div className="card-white p-5 space-y-6">
      <div className="flex items-center justify-between border-b border-[#E2DCCE] pb-3">
        <div className="flex items-center gap-2">
          <Type className="w-5 h-5 text-[#D4603A]" />
          <h3 className="font-playfair text-lg font-bold text-[#161616]">
            Subtitle & Caption Editor
          </h3>
        </div>
        <span className="badge-tag px-2.5 py-0.5 rounded-full bg-[#D4603A]/10 text-[#D4603A] font-semibold">
          TikTok Style Highlight
        </span>
      </div>

      {/* Style Controls Row */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 p-4 bg-[#FAF7F2] rounded-xl border border-[#E2DCCE]">
        {/* Font Family */}
        <div>
          <label className="block text-xs font-mono uppercase tracking-wider text-[#737373] mb-1.5">
            Font
          </label>
          <select
            value={fontFamily}
            onChange={(e) => setFontFamily(e.target.value)}
            className="w-full text-xs bg-white border border-[#E2DCCE] rounded-lg px-2.5 py-2 font-medium text-[#161616] focus:ring-1 focus:ring-[#D4603A] outline-none"
          >
            <option value="Montserrat">Montserrat (Bold Punchy)</option>
            <option value="Inter">Inter (Clean Modern)</option>
            <option value="Anton">Anton (Heavy Impact)</option>
            <option value="Arial">Arial Black (Classic)</option>
          </select>
        </div>

        {/* Font Size */}
        <div>
          <label className="block text-xs font-mono uppercase tracking-wider text-[#737373] mb-1.5">
            Size ({fontSize}pt)
          </label>
          <input
            type="range"
            min="18"
            max="32"
            value={fontSize}
            onChange={(e) => setFontSize(Number(e.target.value))}
            className="w-full accent-[#D4603A] cursor-pointer mt-2"
          />
        </div>

        {/* Highlight Color */}
        <div>
          <label className="block text-xs font-mono uppercase tracking-wider text-[#737373] mb-1.5 flex items-center gap-1.5">
            <Palette className="w-3.5 h-3.5 text-[#D4603A]" /> Word Highlight
          </label>
          <div className="flex items-center gap-2">
            <input
              type="color"
              value={highlightColor}
              onChange={(e) => setHighlightColor(e.target.value)}
              className="w-8 h-8 rounded border border-[#E2DCCE] cursor-pointer"
            />
            <span className="text-xs font-mono">{highlightColor}</span>
          </div>
        </div>

        {/* Position */}
        <div>
          <label className="block text-xs font-mono uppercase tracking-wider text-[#737373] mb-1.5 flex items-center gap-1.5">
            <AlignCenter className="w-3.5 h-3.5" /> Position
          </label>
          <div className="grid grid-cols-2 gap-1.5">
            <button
              type="button"
              onClick={() => setPosition("bottom")}
              className={`text-xs py-1.5 rounded-lg border text-center transition-all ${
                position === "bottom"
                  ? "bg-[#161616] text-white border-[#161616]"
                  : "bg-white border-[#E2DCCE] text-[#161616]"
              }`}
            >
              Bottom
            </button>
            <button
              type="button"
              onClick={() => setPosition("middle")}
              className={`text-xs py-1.5 rounded-lg border text-center transition-all ${
                position === "middle"
                  ? "bg-[#161616] text-white border-[#161616]"
                  : "bg-white border-[#E2DCCE] text-[#161616]"
              }`}
            >
              Center
            </button>
          </div>
        </div>
      </div>

      {/* Editable Sentence Segments */}
      <div className="space-y-3 max-h-72 overflow-y-auto pr-1">
        <label className="block text-xs font-mono uppercase tracking-wider text-[#737373]">
          Editable Captions Timeline
        </label>
        {subtitles.map((seg, idx) => (
          <div
            key={seg.id || idx}
            className="flex items-center gap-3 p-2.5 bg-white border border-[#E2DCCE] rounded-xl hover:border-[#D4603A]/50 transition-colors"
          >
            <span className="font-mono text-[11px] text-[#737373] shrink-0 w-20">
              {seg.start.toFixed(1)}s - {seg.end.toFixed(1)}s
            </span>
            <input
              type="text"
              value={seg.text}
              onChange={(e) => handleTextChange(idx, e.target.value)}
              className="flex-1 text-sm bg-transparent border-none focus:outline-none focus:bg-[#FAF7F2] px-2 py-1 rounded text-[#161616]"
            />
          </div>
        ))}
      </div>

      {/* Actions */}
      <div className="flex items-center justify-between pt-2">
        <span className="text-xs text-[#737373] italic">
          Edits will be burned into the final export with animated word highlights.
        </span>
        <button
          onClick={handleApply}
          disabled={isLoading}
          className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#D4603A] hover:bg-[#C0522E] text-white font-medium text-xs shadow-md transition-all disabled:opacity-50"
        >
          {isLoading ? (
            <>
              <RefreshCw className="w-4 h-4 animate-spin" />
              Re-rendering Clip...
            </>
          ) : savedSuccess ? (
            <>
              <Check className="w-4 h-4 text-emerald-300" />
              Changes Saved & Re-rendered!
            </>
          ) : (
            <>
              <Sparkles className="w-4 h-4" />
              Apply Subtitle Edits
            </>
          )}
        </button>
      </div>
    </div>
  );
}
