"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  Download,
  FileAudio,
  Sparkles,
  Crop,
  Type,
  Film,
  CheckCircle2,
  AlertCircle,
  ArrowRight,
  RefreshCw,
} from "lucide-react";
import Link from "next/link";

interface JobStatusData {
  job_id?: string;
  stage: string;
  progress: number;
  current_step: string;
  status: string;
  error_message?: string;
}

const PIPELINE_STEPS = [
  { key: "downloading", label: "Downloading", icon: Download, description: "Securing highest-quality source video" },
  { key: "transcribing", label: "Transcribing", icon: FileAudio, description: "Word-level timestamping via faster-whisper" },
  { key: "finding_moments", label: "Finding Moments", icon: Sparkles, description: "AI viral hook & trend score extraction" },
  { key: "cropping", label: "Face Tracking", icon: Crop, description: "MediaPipe 9:16 vertical subject framing" },
  { key: "subtitling", label: "Subtitling", icon: Type, description: "TikTok-style kinetic word highlighting" },
  { key: "rendering", label: "Rendering", icon: Film, description: "Multi-resolution FFmpeg export & ZIP packaging" },
];

export default function ProcessingPage() {
  const params = useParams();
  const router = useRouter();
  const jobId = params?.id as string;

  const [jobData, setJobData] = useState<JobStatusData>({
    stage: "downloading",
    progress: 10,
    current_step: "Connecting to server and initializing job...",
    status: "processing",
  });
  const [error, setError] = useState<string | null>(null);
  const [isRetrying, setIsRetrying] = useState(false);

  const handleRetry = async () => {
    setIsRetrying(true);
    setError(null);
    try {
      const res = await fetch(`/api/jobs/${jobId}/retry`, { method: "POST" });
      if (res.ok) {
        setJobData({
          stage: "downloading",
          progress: 10,
          current_step: "Retrying job from start...",
          status: "processing",
        });
      }
    } catch (e) {
      console.error("Retry failed:", e);
    } finally {
      setIsRetrying(false);
    }
  };

  useEffect(() => {
    if (!jobId) return;

    let isSubscribed = true;

    // 1. Immediate fetch on mount so UI reflects real status instantly
    const fetchStatus = async () => {
      try {
        const res = await fetch(`/api/jobs/${jobId}`);
        if (res.ok && isSubscribed) {
          const data: JobStatusData = await res.json();
          if (data.error_message) {
            setError(data.error_message);
          }
          setJobData(data);

          if (data.status === "completed") {
            setTimeout(() => {
              router.push(`/results/${jobId}`);
            }, 800);
            return true;
          } else if (data.status === "failed") {
            setError(data.error_message || "Processing failed.");
            return true;
          }
        }
      } catch (e) {
        console.error("Status fetch error:", e);
      }
      return false;
    };

    fetchStatus();

    // 2. Reliable 1.5s polling loop (bulletproof fallback against buffered SSE)
    const pollInterval = setInterval(async () => {
      const isDone = await fetchStatus();
      if (isDone) {
        clearInterval(pollInterval);
      }
    }, 1500);

    // 3. Server-Sent Events (SSE) for instant sub-second push updates
    let eventSource: EventSource | null = null;
    try {
      eventSource = new EventSource(`/api/jobs/${jobId}/events`);
      eventSource.onmessage = (event) => {
        try {
          if (!isSubscribed) return;
          const data: JobStatusData = JSON.parse(event.data);
          if (data.error_message) {
            setError(data.error_message);
          }
          setJobData(data);

          if (data.status === "completed") {
            clearInterval(pollInterval);
            eventSource?.close();
            setTimeout(() => {
              router.push(`/results/${jobId}`);
            }, 800);
          } else if (data.status === "failed") {
            clearInterval(pollInterval);
            eventSource?.close();
            setError(data.error_message || "Processing failed.");
          }
        } catch (e) {
          console.error("Error parsing SSE event:", e);
        }
      };

      eventSource.onerror = () => {
        // SSE error or reconnecting; interval polling ensures continuity
      };
    } catch (sseErr) {
      console.warn("SSE not available, falling back strictly to polling:", sseErr);
    }

    return () => {
      isSubscribed = false;
      clearInterval(pollInterval);
      if (eventSource) {
        eventSource.close();
      }
    };
  }, [jobId, router]);

  // Determine active step index
  const getStepStatus = (stepKey: string, stepIndex: number) => {
    const stageOrder = ["downloading", "transcribing", "finding_moments", "cropping", "subtitling", "rendering", "completed"];
    const currentStageIndex = stageOrder.indexOf(jobData.stage);
    
    if (jobData.status === "completed" || currentStageIndex > stepIndex) {
      return "completed";
    }
    if (jobData.stage === stepKey || currentStageIndex === stepIndex) {
      return "active";
    }
    return "upcoming";
  };

  return (
    <div className="max-w-3xl mx-auto space-y-8 py-6">
      {/* Top Title */}
      <div className="text-center space-y-3">
        <h1 className="font-playfair text-3xl sm:text-4xl font-bold text-[#161616]">
          Crafting Your <span className="text-[#D4603A]">Viral Shorts</span>
        </h1>
        <p className="text-sm text-[#161616]/70">
          Job ID: <span className="font-mono text-xs">{jobId}</span>
        </p>
      </div>

      {/* Main Progress Card */}
      <div className="card-white p-6 sm:p-8 space-y-8 shadow-md">
        {/* Progress Bar & Percentage */}
        <div className="space-y-3">
          <div className="flex items-center justify-between text-sm">
            <span className="font-mono font-bold text-[#161616] text-xs uppercase tracking-wider flex items-center gap-2">
              <RefreshCw className="w-3.5 h-3.5 animate-spin text-[#D4603A]" />
              {jobData.status === "completed" ? "Finished!" : "Pipeline Running"}
            </span>
            <span className="font-mono font-bold text-lg text-[#D4603A]">
              {jobData.progress}%
            </span>
          </div>

          <div className="w-full h-3 bg-[#FAF7F2] border border-[#E2DCCE] rounded-full overflow-hidden p-0.5">
            <div
              className="h-full bg-gradient-to-r from-[#D4603A] to-[#E8734E] rounded-full transition-all duration-500 ease-out"
              style={{ width: `${Math.max(5, jobData.progress)}%` }}
            />
          </div>

          <p className="text-xs font-mono text-[#737373] text-center pt-1 animate-pulse">
            {jobData.current_step}
          </p>
        </div>

        {/* Step-by-Step Status Flow */}
        <div className="space-y-4 pt-4 border-t border-[#E2DCCE]">
          <h2 className="text-xs font-mono uppercase tracking-wider text-[#161616] font-semibold">
            Execution Steps
          </h2>

          <div className="grid grid-cols-1 gap-3">
            {PIPELINE_STEPS.map((step, idx) => {
              const status = getStepStatus(step.key, idx);
              const Icon = step.icon;

              return (
                <div
                  key={step.key}
                  className={`flex items-center justify-between p-3.5 rounded-xl border transition-all ${
                    status === "completed"
                      ? "bg-emerald-500/5 border-emerald-200 text-[#161616]"
                      : status === "active"
                      ? "bg-[#D4603A]/10 border-[#D4603A]/40 text-[#161616] shadow-sm"
                      : "bg-[#FAF7F2] border-[#E2DCCE]/60 text-[#161616]/40"
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <div
                      className={`w-9 h-9 rounded-lg flex items-center justify-center shrink-0 ${
                        status === "completed"
                          ? "bg-emerald-600 text-white"
                          : status === "active"
                          ? "bg-[#D4603A] text-white shadow"
                          : "bg-black/5 text-[#161616]/40"
                      }`}
                    >
                      <Icon className="w-4 h-4" />
                    </div>
                    <div>
                      <p className="text-xs sm:text-sm font-semibold text-[#161616]">
                        {step.label}
                      </p>
                      <p className="text-[11px] text-[#737373] hidden sm:block">
                        {step.description}
                      </p>
                    </div>
                  </div>

                  <div>
                    {status === "completed" && (
                      <CheckCircle2 className="w-5 h-5 text-emerald-600" />
                    )}
                    {status === "active" && (
                      <div className="w-4 h-4 border-2 border-[#D4603A]/30 border-t-[#D4603A] rounded-full animate-spin" />
                    )}
                    {status === "upcoming" && (
                      <div className="w-2.5 h-2.5 rounded-full bg-black/10 mr-1" />
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Error Notification */}
        {error && (
          <div className="p-4 bg-red-50 border border-red-200 rounded-xl space-y-3">
            <div className="flex items-start gap-2.5 text-red-900 text-xs">
              <AlertCircle className="w-4 h-4 text-red-600 shrink-0 mt-0.5" />
              <div>
                <strong className="font-semibold">Processing Stopped:</strong> {error}
              </div>
            </div>
            <div className="flex items-center gap-3 pt-2">
              <button
                type="button"
                onClick={handleRetry}
                disabled={isRetrying}
                className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#D4603A] hover:bg-[#C0522E] text-white text-xs font-medium transition-colors shadow-sm disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isRetrying ? "animate-spin" : ""}`} />
                {isRetrying ? "Retrying..." : "Retry Processing"}
              </button>
              <Link
                href="/"
                className="px-4 py-2 rounded-lg bg-[#161616] text-white text-xs font-medium hover:bg-black transition-colors"
              >
                Back to Home
              </Link>
            </div>
          </div>
        )}

        {/* Completed Manual Button */}
        {jobData.status === "completed" && (
          <div className="text-center pt-2">
            <Link
              href={`/results/${jobId}`}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-[#D4603A] hover:bg-[#C0522E] text-white font-medium text-sm shadow-lg hover:shadow-xl transition-all"
            >
              View Generated Shorts & Reels
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}
