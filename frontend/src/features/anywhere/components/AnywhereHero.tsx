import React from "react";
import { ShieldCheck, Link2, AlertTriangle } from "lucide-react";

export default function AnywhereHero() {
  return (
    <div className="text-center max-w-3xl mx-auto mb-8">
      <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#D4603A]/10 text-[#D4603A] text-xs font-mono font-medium mb-3">
        <Link2 className="w-3.5 h-3.5" />
        Universal Web Video & Audio Grabber
      </div>
      <h1 className="font-playfair text-4xl sm:text-5xl font-bold text-[#161616] tracking-tight mb-4">
        Anywhere Link <span className="text-[#D4603A]">Download</span>
      </h1>
      <p className="text-[#161616]/70 text-base sm:text-lg mb-6 leading-relaxed">
        Paste a video or stream link from YouTube, Vimeo, Reddit, Twitter, TikTok, direct MP4/HLS streams, or browser websites to download high-speed media, audio, or subtitles.
      </p>

      {/* Prominent Legal Disclaimer Banner */}
      <div className="bg-[#FAF7F2] border border-[#E2DCCE] rounded-xl p-3.5 sm:p-4 text-xs sm:text-sm text-[#161616]/80 flex items-start sm:items-center gap-3 text-left shadow-sm">
        <AlertTriangle className="w-5 h-5 text-[#D4603A] flex-shrink-0 mt-0.5 sm:mt-0" />
        <div>
          <span className="font-semibold text-[#161616]">Responsible Use Notice: </span>
          Download only videos you own, that are in the public domain, or that you have permission to use. You are responsible for how you use downloaded content.
        </div>
      </div>
    </div>
  );
}
