"use client";

import { TrendItem } from "@/lib/types";
import { ArrowUpRight, Flame, TrendingUp, Music, Tag, Sparkles } from "lucide-react";
import Link from "next/link";

interface TrendCardProps {
  trend: TrendItem;
}

export default function TrendCard({ trend }: TrendCardProps) {
  const platformColors: Record<string, { bg: string; text: string; border: string }> = {
    youtube: { bg: "bg-red-50", text: "text-red-700", border: "border-red-200" },
    tiktok: { bg: "bg-zinc-100", text: "text-zinc-900", border: "border-zinc-300" },
    google: { bg: "bg-blue-50", text: "text-blue-700", border: "border-blue-200" },
    instagram: { bg: "bg-fuchsia-50", text: "text-fuchsia-700", border: "border-fuchsia-200" },
  };

  const pConfig = platformColors[trend.platform] || {
    bg: "bg-amber-50",
    text: "text-amber-800",
    border: "border-amber-200",
  };

  const growthBadge = {
    rising: { text: "Rising", color: "bg-emerald-500/10 text-emerald-700 border-emerald-200" },
    peaking: { text: "Peaking", color: "bg-amber-500/10 text-amber-700 border-amber-200" },
    fading: { text: "Fading", color: "bg-zinc-500/10 text-zinc-600 border-zinc-200" },
  }[trend.growth] || { text: "Active", color: "bg-emerald-500/10 text-emerald-700 border-emerald-200" };

  return (
    <div className="card-white p-5 flex flex-col justify-between hover:shadow-lg transition-all border hover:border-[#D4603A]/40 group">
      <div className="space-y-3">
        {/* Header tags */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span
              className={`badge-tag px-2.5 py-0.5 rounded-md font-semibold uppercase text-[10px] border ${pConfig.bg} ${pConfig.text} ${pConfig.border}`}
            >
              {trend.platform === "instagram" ? "Reels (Inferred)" : trend.platform}
            </span>
            <span className="text-[11px] font-mono text-[#737373]">{trend.category}</span>
          </div>

          <div className="flex items-center gap-2">
            <span className={`badge-tag px-2 py-0.5 rounded text-[10px] border ${growthBadge.color}`}>
              {growthBadge.text}
            </span>
            <span className="flex items-center gap-1 text-[11px] font-mono font-bold text-[#D4603A]">
              <Flame className="w-3.5 h-3.5 fill-current" />
              {trend.velocity_score}
            </span>
          </div>
        </div>

        {/* Topic Title */}
        <h3 className="font-playfair text-base font-bold text-[#161616] group-hover:text-[#D4603A] transition-colors leading-snug">
          {trend.topic}
        </h3>

        {/* Description / Pattern */}
        <p className="text-xs text-[#161616]/75 leading-relaxed">{trend.description}</p>

        {/* Inferred Notice */}
        {trend.is_inferred && (
          <div className="p-2 bg-fuchsia-50/50 rounded-lg border border-fuchsia-100 text-[11px] text-fuchsia-900">
            Signal derived by cross-referencing YouTube, Google Trends & TikTok velocity.
          </div>
        )}

        {/* Audio genre recommendation */}
        {trend.suggested_sound_genre && (
          <div className="flex items-center gap-1.5 text-xs text-[#737373]">
            <Music className="w-3.5 h-3.5 text-[#D4603A]" />
            <span className="font-medium text-[#161616] text-[11px]">{trend.suggested_sound_genre}</span>
          </div>
        )}

        {/* Hashtags */}
        {trend.suggested_hashtags?.length > 0 && (
          <div className="flex flex-wrap gap-1.5 pt-1">
            {trend.suggested_hashtags.slice(0, 4).map((tag, idx) => (
              <span
                key={idx}
                className="badge-tag px-2 py-0.5 rounded bg-[#FAF7F2] border border-[#E2DCCE] text-[10px] text-[#161616]/80 font-mono"
              >
                {tag}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Action Button */}
      <div className="pt-4 mt-4 border-t border-[#E2DCCE]">
        <Link
          href={`/?trend=${encodeURIComponent(trend.id)}&topic=${encodeURIComponent(trend.topic)}`}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-[#161616] hover:bg-[#D4603A] text-white text-xs font-medium transition-all group-hover:shadow"
        >
          <Sparkles className="w-3.5 h-3.5 text-[#D4603A] group-hover:text-white" />
          Make a Short from this trend
          <ArrowUpRight className="w-3.5 h-3.5 opacity-60" />
        </Link>
      </div>
    </div>
  );
}
