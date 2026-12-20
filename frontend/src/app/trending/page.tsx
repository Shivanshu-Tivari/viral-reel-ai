"use client";

import { useState, useEffect } from "react";
import {
  TrendingUp,
  RefreshCw,
  Filter,
  Globe,
  Sparkles,
  Info,
  Flame,
} from "lucide-react";
import TrendCard from "@/components/TrendCard";
import { getTrends, refreshTrends } from "@/lib/api";
import { TrendResponse, TrendItem } from "@/lib/types";

export default function TrendingPage() {
  const [trendsData, setTrendsData] = useState<TrendResponse | null>(null);
  const [platform, setPlatform] = useState<string>("all");
  const [category, setCategory] = useState<string>("all");
  const [country, setCountry] = useState<string>("US");
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);

  const loadData = async (refresh = false) => {
    try {
      setIsLoading(true);
      const data = await getTrends({
        country,
        category: category !== "all" ? category : undefined,
        platform: platform !== "all" ? platform : undefined,
        refresh,
      });
      setTrendsData(data);
    } catch (e) {
      console.error("Failed to load trends:", e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [platform, category, country]);

  const handleManualRefresh = async () => {
    setIsRefreshing(true);
    try {
      await refreshTrends(country);
      await loadData(true);
    } catch (e) {
      console.error(e);
    } finally {
      setIsRefreshing(false);
    }
  };

  const platforms = [
    { id: "all", label: "All Platforms" },
    { id: "youtube", label: "YouTube Shorts" },
    { id: "tiktok", label: "TikTok FYP" },
    { id: "google", label: "Google Trends" },
    { id: "instagram", label: "Instagram Reels (Inferred)" },
  ];

  const categories = [
    { id: "all", label: "All Categories" },
    { id: "tech", label: "Tech & AI" },
    { id: "business", label: "Business & Finance" },
    { id: "gaming", label: "Gaming" },
    { id: "lifestyle", label: "Lifestyle & Hacks" },
    { id: "entertainment", label: "Entertainment" },
  ];

  return (
    <div className="space-y-8 max-w-6xl mx-auto pb-12">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-[#E2DCCE] pb-6">
        <div>
          <div className="flex items-center gap-2">
            <span className="badge-tag px-2.5 py-0.5 rounded-full bg-[#D4603A]/10 text-[#D4603A] font-bold">
              Live Trend Engine
            </span>
            {trendsData?.last_updated && (
              <span className="text-[11px] font-mono text-[#737373]">
                Updated {new Date(trendsData.last_updated).toLocaleTimeString()}
              </span>
            )}
          </div>
          <h1 className="font-playfair text-3xl font-bold text-[#161616] mt-1 flex items-center gap-2.5">
            Trending Now Across Short-Form <TrendingUp className="w-7 h-7 text-[#D4603A]" />
          </h1>
          <p className="text-xs sm:text-sm text-[#161616]/75 mt-1">
            Discover what algorithms are currently boosting on YouTube Shorts, TikTok, Google, and Instagram Reels.
          </p>
        </div>

        {/* Refresh button */}
        <button
          onClick={handleManualRefresh}
          disabled={isRefreshing}
          className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white border border-[#E2DCCE] hover:border-[#D4603A] text-xs font-medium text-[#161616] shadow-sm transition-all disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 text-[#D4603A] ${isRefreshing ? "animate-spin" : ""}`} />
          {isRefreshing ? "Refreshing Signals..." : "Sync Fresh Trends"}
        </button>
      </div>

      {/* Honesty & Disclaimer Banner */}
      <div className="p-4 bg-[#FAF7F2] border border-[#E2DCCE] rounded-xl flex items-start gap-3 text-xs text-[#161616]/80">
        <Info className="w-4 h-4 text-[#D4603A] shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p>
            <strong>Transparent Trend Intelligence:</strong> Data is synchronized directly with official YouTube Data API v3 and Google Trends endpoints, combined with public TikTok Creative Center momentum. Instagram Reels trends are inferred from verified cross-platform search and audio signals.
          </p>
          <p className="text-[11px] font-mono text-[#737373]">
            Scores denote viral algorithmic potential, never a guarantee of view count.
          </p>
        </div>
      </div>

      {/* Filter Controls Row */}
      <div className="card-white p-4 space-y-4">
        {/* Platforms Bar */}
        <div className="flex items-center gap-2 overflow-x-auto pb-1">
          {platforms.map((p) => (
            <button
              key={p.id}
              onClick={() => setPlatform(p.id)}
              className={`shrink-0 px-3.5 py-1.5 rounded-lg text-xs font-medium transition-all ${
                platform === p.id
                  ? "bg-[#161616] text-white shadow-sm"
                  : "bg-[#FAF7F2] border border-[#E2DCCE] text-[#161616]/70 hover:text-[#161616]"
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>

        {/* Secondary Category & Country Selectors */}
        <div className="flex flex-wrap items-center justify-between gap-4 pt-2 border-t border-[#E2DCCE]/60">
          <div className="flex items-center gap-2">
            <Filter className="w-3.5 h-3.5 text-[#737373]" />
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-2.5 py-1.5 font-medium text-[#161616] outline-none"
            >
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2">
            <Globe className="w-3.5 h-3.5 text-[#737373]" />
            <select
              value={country}
              onChange={(e) => setCountry(e.target.value)}
              className="text-xs bg-[#FAF7F2] border border-[#E2DCCE] rounded-lg px-2.5 py-1.5 font-medium text-[#161616] outline-none font-mono"
            >
              <option value="US">United States (US)</option>
              <option value="GB">United Kingdom (UK)</option>
              <option value="IN">India (IN)</option>
              <option value="CA">Canada (CA)</option>
              <option value="AU">Australia (AU)</option>
            </select>
          </div>
        </div>
      </div>

      {/* Grid of Trending Cards */}
      {isLoading ? (
        <div className="flex flex-col items-center justify-center min-h-[30vh] space-y-3">
          <RefreshCw className="w-6 h-6 animate-spin text-[#D4603A]" />
          <p className="text-xs font-mono text-[#737373]">Aggregating platform trend signals...</p>
        </div>
      ) : trendsData?.items && trendsData.items.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {trendsData.items.map((trend) => (
            <TrendCard key={trend.id} trend={trend} />
          ))}
        </div>
      ) : (
        <div className="card-white p-12 text-center space-y-3">
          <p className="text-sm text-[#737373]">No trending items match the selected filters.</p>
        </div>
      )}
    </div>
  );
}
