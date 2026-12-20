export interface FormatOption {
  format_id: string;
  ext: string;
  resolution?: string;
  height?: number | null;
  filesize?: number | null;
  filesize_formatted?: string;
  vcodec?: string | null;
  acodec?: string | null;
  fps?: number | null;
  note?: string | null;
  is_video_only: boolean;
  is_audio_only: boolean;
}

export interface PlaylistItem {
  id: string;
  url: string;
  title: string;
  duration?: number;
  thumbnail?: string;
}

export interface DiscoveredMedia {
  url: string;
  type: string;
  note?: string;
}

export interface AnalyzeResponse {
  url: string;
  title: string;
  uploader?: string;
  duration?: number;
  duration_formatted?: string;
  thumbnail?: string;
  description?: string;
  formats: FormatOption[];
  is_playlist: boolean;
  playlist_count?: number;
  playlist_items: PlaylistItem[];
  discovered_media: DiscoveredMedia[];
  source_type: "yt-dlp" | "direct" | "html_extracted" | "deep_detect";
  available_qualities: string[];
  available_subtitles: { lang: string; name: string }[];
}

export interface DownloadRequestPayload {
  url: string;
  title?: string;
  download_type: "video_audio" | "video_only" | "audio_only" | "subtitles_only" | "thumbnail_only";
  quality: string;
  container: string;
  format_id?: string;
  start_time?: number;
  end_time?: number;
  audio_format?: string;
  subtitle_lang?: string;
  cookies?: string;
}

export interface AnywhereJob {
  id: string;
  url: string;
  title: string;
  status: "queued" | "analyzing" | "downloading" | "processing" | "completed" | "paused" | "cancelled" | "failed";
  progress: number;
  speed: string;
  eta: string;
  download_type: string;
  quality: string;
  container: string;
  error_message?: string | null;
  technical_details?: string | null;
  raw_file_path?: string | null;
  file_id?: string | null;
  file_path?: string | null;
  file_size?: number | null;
  created_at: string;
  updated_at: string;
}

export interface AnywhereFile {
  id: string;
  job_id: string;
  title: string;
  filename: string;
  file_size: number;
  file_size_formatted: string;
  media_type: string;
  download_url: string;
  stream_url: string;
  created_at: string;
  expires_at: string;
  hours_remaining: number;
}

export interface AnywhereSettings {
  blocklist: string[];
  ytdlp_version: string;
  youtube_api_configured: boolean;
  youtube_api_key?: string | null;
  max_concurrent_jobs: number;
  retention_hours: number;
}
