import Link from "next/link";
import { ShieldCheck, Info } from "lucide-react";

export default function Footer() {
  return (
    <footer className="mt-auto border-t border-[#E2DCCE] bg-[#FAF7F2] py-8 text-xs text-[#737373]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-4">
        {/* Mandatory Legal & Safety Banner */}
        <div className="p-3.5 bg-[#F2EDE4] border border-[#E2DCCE] rounded-xl flex items-start gap-3 text-[#161616]">
          <ShieldCheck className="w-5 h-5 text-[#D4603A] shrink-0 mt-0.5" />
          <div className="text-xs leading-relaxed">
            <span className="font-semibold text-[#161616]">Legal & Copyright Notice:</span> Only use videos you own or have permission to use. Always credit the original creator. This application does not bypass DRM, login walls, or age restrictions.
          </div>
        </div>

        <div className="flex flex-col sm:flex-row items-center justify-between gap-4 pt-2">
          <p>© {new Date().getFullYear()} ViralReel AI. Built for YouTube Shorts, Instagram Reels, and TikTok creators.</p>
          <div className="flex items-center gap-6">
            <span className="flex items-center gap-1.5 text-[11px] font-mono text-[#737373]">
              <Info className="w-3.5 h-3.5 text-[#D4603A]" />
              Scores represent viral potential, not guaranteed view counts.
            </span>
          </div>
        </div>
      </div>
    </footer>
  );
}
