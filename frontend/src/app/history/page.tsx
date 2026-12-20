"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { History, Play, Archive, ArrowRight, Clock, Video } from "lucide-react";
import { getHistory } from "@/lib/api";
import { Job } from "@/lib/types";

export default function HistoryPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    getHistory()
      .then(setJobs)
      .catch(console.error)
      .finally(() => setIsLoading(false));
  }, []);

  return (
    <div className="max-w-4xl mx-auto space-y-8 pb-12">
      <div className="border-b border-[#E2DCCE] pb-4">
        <h1 className="font-playfair text-3xl font-bold text-[#161616] flex items-center gap-2.5">
          <History className="w-7 h-7 text-[#D4603A]" /> Past Projects
        </h1>
        <p className="text-xs sm:text-sm text-[#161616]/75 mt-1">
          Review previous generation runs, preview clips, and download ZIP packages.
        </p>
      </div>

      {isLoading ? (
        <div className="text-center py-12 font-mono text-xs text-[#737373]">
          Loading history...
        </div>
      ) : jobs.length === 0 ? (
        <div className="card-white p-12 text-center space-y-4">
          <div className="w-12 h-12 rounded-full bg-[#FAF7F2] border border-[#E2DCCE] flex items-center justify-center mx-auto text-[#737373]">
            <Video className="w-6 h-6" />
          </div>
          <p className="text-sm text-[#737373]">No past projects found yet.</p>
          <Link
            href="/"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#D4603A] text-white text-xs font-medium"
          >
            Create Your First Shorts
          </Link>
        </div>
      ) : (
        <div className="space-y-4">
          {jobs.map((job) => (
            <div
              key={job.id}
              className="card-white p-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 hover:border-[#D4603A]/40 transition-colors"
            >
              <div className="space-y-1.5">
                <div className="flex items-center gap-2">
                  <span
                    className={`badge-tag px-2 py-0.5 rounded text-[10px] font-mono uppercase ${
                      job.status === "completed"
                        ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                        : job.status === "failed"
                        ? "bg-red-50 text-red-700 border border-red-200"
                        : "bg-amber-50 text-amber-700 border border-amber-200"
                    }`}
                  >
                    {job.status}
                  </span>
                  <span className="text-xs font-mono text-[#737373]">
                    {new Date(job.created_at).toLocaleDateString()} at{" "}
                    {new Date(job.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </span>
                </div>

                <h3 className="font-playfair text-base font-bold text-[#161616]">
                  {job.source_title || "Processed Video Run"}
                </h3>

                <p className="text-xs text-[#737373]">
                  Job: <span className="font-mono text-[11px]">{job.id}</span>
                </p>
              </div>

              <div className="flex items-center gap-2.5 w-full sm:w-auto">
                {job.status === "completed" && (
                  <>
                    <a
                      href={`/api/jobs/${job.id}/download-zip`}
                      download
                      className="flex-1 sm:flex-none px-3.5 py-2 rounded-xl border border-[#E2DCCE] bg-white hover:border-[#D4603A] text-xs font-medium text-[#161616] flex items-center justify-center gap-1.5 transition-colors"
                    >
                      <Archive className="w-3.5 h-3.5 text-[#D4603A]" />
                      ZIP
                    </a>
                    <Link
                      href={`/results/${job.id}`}
                      className="flex-1 sm:flex-none px-4 py-2 rounded-xl bg-[#161616] hover:bg-[#D4603A] text-white text-xs font-medium flex items-center justify-center gap-1.5 transition-colors shadow-sm"
                    >
                      View Clips
                      <ArrowRight className="w-3.5 h-3.5" />
                    </Link>
                  </>
                )}
                {job.status === "failed" && (
                  <span className="text-xs text-red-600 font-medium">Failed</span>
                )}
                {job.status !== "completed" && job.status !== "failed" && (
                  <Link
                    href={`/processing/${job.id}`}
                    className="flex-1 sm:flex-none px-4 py-2 rounded-xl bg-[#D4603A] text-white text-xs font-medium flex items-center justify-center gap-1.5"
                  >
                    View Progress
                    <ArrowRight className="w-3.5 h-3.5" />
                  </Link>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
