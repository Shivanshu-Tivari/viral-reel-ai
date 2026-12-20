import { Job, Clip, TrendResponse, SettingsResponse, LanguageOption, SplitPartsEstimate } from "./types";

const API_BASE = "";

export async function createJob(data: {
  url?: string;
  creation_mode?: "split_parts" | "ai_moments";
  target_language?: string;
  subtitle_script?: string;
  subtitle_position?: string;
  spoken_language?: string | null;
  enable_subtitles?: boolean;
  show_part_label?: boolean;
  resolution?: string;
  fps?: number;
  min_clip_duration?: number;
  max_clip_duration?: number;
  clip_count_mode?: string;
  num_clips?: number | null;
  max_parts?: number;
  range_start?: number | null;
  range_end?: number | null;
  crop_mode?: string;
  enable_trend_mode?: boolean;
  target_trend_id?: string;
  enable_ai_upscale?: boolean;
  force_fresh?: boolean;
}): Promise<{ job_id: string; status: string; cached?: boolean }> {
  const res = await fetch(`${API_BASE}/api/jobs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: jsonStringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to create job" }));
    throw new Error(err.detail || "Failed to create job");
  }
  return res.json();
}

export async function estimateSplitParts(data: {
  url?: string;
  duration?: number;
  min_clip_duration: number;
  max_clip_duration: number;
  range_start?: number | null;
  range_end?: number | null;
}): Promise<SplitPartsEstimate> {
  const res = await fetch(`${API_BASE}/api/jobs/estimate-parts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: jsonStringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to estimate parts" }));
    throw new Error(err.detail || "Failed to estimate parts");
  }
  return res.json();
}

export async function uploadVideoFile(file: File): Promise<{
  success: boolean;
  source_file: string;
  title: string;
  duration: number;
}> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch(`${API_BASE}/api/upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "File upload failed" }));
    throw new Error(err.detail || "File upload failed");
  }
  return res.json();
}

export async function createJobFromUpload(formData: FormData): Promise<{ job_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/api/jobs/from-upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to create job from upload" }));
    throw new Error(err.detail || "Failed to create job from upload");
  }
  return res.json();
}

export async function getJob(jobId: string): Promise<Job> {
  const res = await fetch(`${API_BASE}/api/jobs/${jobId}`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error("Job not found or server error");
  }
  return res.json();
}

export async function updateClip(
  clipId: string,
  updates: Partial<Clip> & { subtitle_script?: string; subtitle_position?: string; spoken_language?: string }
): Promise<Clip> {
  const res = await fetch(`${API_BASE}/api/clips/${clipId}/update`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: jsonStringify(updates),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to update clip" }));
    throw new Error(err.detail || "Failed to update clip");
  }
  return res.json();
}

export interface RerenderStatusResponse {
  clip_id: string;
  status: "idle" | "rendering" | "completed" | "failed" | "cancelled";
  progress: number;
  step: string;
  error?: string | null;
  clip?: Clip | null;
}

export async function startClipRerender(
  clipId: string,
  updates: Partial<Clip> & { subtitle_script?: string; subtitle_position?: string; spoken_language?: string }
): Promise<RerenderStatusResponse> {
  const res = await fetch(`${API_BASE}/api/clips/${clipId}/rerender`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: jsonStringify(updates),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to start re-render" }));
    throw new Error(err.detail || "Failed to start re-render");
  }
  return res.json();
}

export async function getClipRerenderStatus(clipId: string): Promise<RerenderStatusResponse> {
  const res = await fetch(`${API_BASE}/api/clips/${clipId}/rerender-status`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error("Failed to check re-render status");
  }
  return res.json();
}

export async function cancelClipRerender(clipId: string): Promise<{ clip_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/api/clips/${clipId}/rerender-cancel`, { method: "POST" });
  if (!res.ok) {
    throw new Error("Failed to cancel re-render");
  }
  return res.json();
}

export async function getTrends(params?: {
  country?: string;
  category?: string;
  platform?: string;
  refresh?: boolean;
}): Promise<TrendResponse> {
  const q = new URLSearchParams();
  if (params?.country) q.set("country", params.country);
  if (params?.category) q.set("category", params.category);
  if (params?.platform) q.set("platform", params.platform);
  if (params?.refresh) q.set("refresh", "true");

  const res = await fetch(`${API_BASE}/api/trends?${q.toString()}`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error("Failed to load trends");
  }
  return res.json();
}

export async function refreshTrends(country: string = "US"): Promise<void> {
  await fetch(`${API_BASE}/api/trends/refresh?country=${encodeURIComponent(country)}`, {
    method: "POST",
  });
}

export async function getSettings(): Promise<SettingsResponse> {
  const res = await fetch(`${API_BASE}/api/settings`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error("Failed to load settings");
  }
  return res.json();
}

export async function saveSettings(data: {
  gemini_api_key?: string;
  claude_api_key?: string;
  youtube_api_key?: string;
  default_language?: string;
  default_resolution?: string;
  default_niche?: string;
  default_country?: string;
}): Promise<void> {
  const res = await fetch(`${API_BASE}/api/settings`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: jsonStringify(data),
  });
  if (!res.ok) {
    throw new Error("Failed to save settings");
  }
}

export async function getSupportedLanguages(): Promise<LanguageOption[]> {
  const res = await fetch(`${API_BASE}/api/languages`);
  if (!res.ok) return [];
  return res.json();
}

export async function getHistory(): Promise<Job[]> {
  const res = await fetch(`${API_BASE}/api/history`, { cache: "no-store" });
  if (!res.ok) return [];
  return res.json();
}

export async function generateMoreClips(jobId: string, count: number = 3): Promise<{ status: string; message: string }> {
  const res = await fetch(`${API_BASE}/api/jobs/${jobId}/generate-more`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ count }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to request more clips" }));
    throw new Error(err.detail || "Failed to request more clips");
  }
  return res.json();
}

function jsonStringify(obj: any): string {
  return JSON.stringify(obj, (key, value) => {
    if (typeof value === "undefined") return null;
    return value;
  });
}
