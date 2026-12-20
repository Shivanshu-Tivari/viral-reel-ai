"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Sparkles, TrendingUp, History, Settings, PlaySquare, Download, Link2 } from "lucide-react";

export default function Navbar() {
  const pathname = usePathname();

  const navItems = [
    { label: "Create Shorts", href: "/", icon: PlaySquare },
    { label: "Downloader & Editor", href: "/downloader", icon: Download },
    { label: "Anywhere Link Download", href: "/anywhere", icon: Link2 },
    { label: "Trending Now", href: "/trending", icon: TrendingUp },
    { label: "History", href: "/history", icon: History },
    { label: "Settings", href: "/settings", icon: Settings },
  ];

  return (
    <header className="sticky top-0 z-50 bg-[#F2EDE4]/90 backdrop-blur-md border-b border-[#E2DCCE]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        <Link href="/" className="flex items-center gap-3 group">
          <div className="w-10 h-10 rounded-[12px] bg-[#D4603A] flex items-center justify-center text-white shadow-md group-hover:scale-105 transition-transform">
            <Sparkles className="w-5 h-5" />
          </div>
          <div>
            <span className="font-playfair text-xl font-bold tracking-tight text-[#161616]">
              ViralReel <span className="text-[#D4603A]">AI</span>
            </span>
            <span className="hidden sm:inline-block ml-2 px-1.5 py-0.5 text-[10px] font-mono uppercase bg-[#161616] text-[#FAF7F2] rounded">
              v1.0
            </span>
          </div>
        </Link>

        <nav className="flex items-center gap-1 sm:gap-2">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = pathname === item.href || (item.href !== "/" && pathname?.startsWith(item.href));
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-sm font-medium transition-all ${
                  isActive
                    ? "bg-[#161616] text-white shadow-sm"
                    : "text-[#161616]/75 hover:text-[#161616] hover:bg-black/5"
                }`}
              >
                <Icon className={`w-4 h-4 ${isActive ? "text-[#D4603A]" : ""}`} />
                <span className="hidden sm:inline">{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
