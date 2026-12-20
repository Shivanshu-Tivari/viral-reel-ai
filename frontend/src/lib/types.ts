export interface SubtitleWord {
  word: string;
  start: number;
  end: number;
  highlighted?: boolean;
}

export interface SubtitleSegment {
  id: number;
  start: number;
  end: number;
  text: string;
  words: SubtitleWord[];
}

export interface TitleVariations {
  curiosity: string;
  shock: string;
  question: string;
}

export interface Clip {
  id: string;
  job_id: string;
  clip_index: number;
  start_time: number;
  end_time: number;
  duration: number;
  virality_score: number;
  trend_score: number;
  is_trending: boolean;
  matched_trend?: string;
  trend_reason?: string;
  hook_line: string;
  title_variations: TitleVariations;
  caption: string;
  hashtags: string[];
  suggested_format?: string;
  suggested_audio_category?: string;
  best_post_time?: Record<string, string>;
  subtitles: SubtitleSegment[];
  video_url?: string;
  thumbnail_url?: string;
  resolution: string;
  fps: number;
  format: string;
  crop_mode: string;
  status: string;
  subtitle_style?: Record<string, any>;
  enable_ai_upscale?: boolean;
  auto_adjusted?: boolean;
  adjustment_note?: string;
  is_lower_potential?: boolean;
}

export interface Job {
  id: string;
  status: "queued" | "downloading" | "transcribing" | "finding_moments" | "cropping" | "subtitling" | "rendering" | "completed" | "failed";
  stage: string;
  progress: number;
  current_step: string;
  error_message?: string;
  source_title?: string;
  source_duration?: number;
  creation_mode?: "split_parts" | "ai_moments";
  detected_language?: string | null;
  subtitle_script?: string;
  subtitle_position?: string;
  source_has_text?: boolean;
  is_music_video?: boolean;
  target_clip_count?: number;
  actual_clip_count?: number;
  notice_message?: string;
  created_at: string;
  updated_at: string;
  clips: Clip[];
  debug_report?: Record<string, any>;
}

export interface SplitPartsEstimate {
  num_parts: number;
  span_seconds: number;
  estimated_minutes: number;
  short_video: boolean;
  duration: number;
  title?: string;
}

export interface TrendItem {
  id: string;
  platform: "youtube" | "tiktok" | "google" | "instagram";
  topic: string;
  category: string;
  country: string;
  growth: "rising" | "peaking" | "fading";
  velocity_score: number;
  description: string;
  suggested_hashtags: string[];
  suggested_sound_genre?: string;
  is_inferred?: boolean;
  last_updated: string;
}

export interface TrendResponse {
  items: TrendItem[];
  last_updated: string;
  disclaimer: string;
  source_status: Record<string, string>;
}

export interface SettingsResponse {
  gemini_configured: boolean;
  claude_configured: boolean;
  youtube_configured: boolean;
  gemini_masked_key: string;
  claude_masked_key: string;
  youtube_masked_key: string;
  default_language: string;
  default_resolution: string;
  default_niche: string;
  default_country: string;
  app_version: string;
}

export interface LanguageOption {
  code: string;
  name: string;
}
