// Thin client for the ArchiveTV /api/v1 REST API. Auth is the admin session
// cookie (same origin), so no tokens are handled in the browser.

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

type Json = Record<string, unknown> | unknown[] | null;

async function request<T>(method: string, path: string, body?: Json | FormData): Promise<T> {
  const init: RequestInit = { method, credentials: "same-origin", headers: {} };
  if (body instanceof FormData) {
    init.body = body;
  } else if (body !== undefined) {
    init.body = JSON.stringify(body);
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
  }
  const res = await fetch(`/api/v1${path}`, init);
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const detail = data?.detail;
    const msg = typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map((d) => d.msg).join("; ") : res.statusText;
    if (res.status === 401 && path !== "/auth/login") window.dispatchEvent(new Event("atv:unauthorised"));
    throw new ApiError(res.status, msg);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: Json | FormData) => request<T>("POST", path, body ?? {}),
  patch: <T>(path: string, body: Json) => request<T>("PATCH", path, body),
  put: <T>(path: string, body: Json) => request<T>("PUT", path, body),
  del: <T>(path: string) => request<T>("DELETE", path),
};

export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
}

/** Source types that can feed IPTV (and so carry rights and validation). */
export const IPTV_SOURCE_TYPES = ["direct_url", "local_file", "youtube_stream"];

// ---------------------------------------------------------------- shapes

export interface Meta {
  review_statuses: string[];
  eligibility: string[];
  rights: string[];
  playback_types: string[];
  roles: string[];
  modes: string[];
  formats: string[];
  rule_kinds: string[];
  providers: Record<string, string>;
  retention_choices: number[];
  timezone: string;
  schedule_days: number;
  feed_token: boolean;
  feed_query: string;
  minimal_disk: boolean;
  looks: { key: string; label: string }[];
}

export interface MediaSummary {
  id: number;
  provider: string;
  external_id: string;
  url: string | null;
  title: string;
  creator: string | null;
  duration: number | null;
  publication_date: string | null;
  thumbnail_url: string | null;
  review_status: string;
  eligibility: string;
  schedulable: boolean;
  iptv_status: string;
  duplicate_of_id: number | null;
  flags: string[];
  updated_at: string | null;
}

export interface Source {
  id: number;
  type: string;
  url: string | null;
  local_path: string | null;
  label: string | null;
  eligibility: string;
  rights_status: string;
  rights_note?: string | null;
  license_url?: string | null;
  health_ok: boolean;
  seekable: boolean | null;
  live?: boolean;
  video_codec: string | null;
  audio_codec: string | null;
  width: number | null;
  height: number | null;
  duration: number | null;
  size_bytes?: number | null;
  bitrate_kbps?: number | null;
  throughput_kbps?: number | null;
  speed_ratio?: number | null;
  slow?: boolean;
  last_validated_at: string | null;
  last_error: string | null;
  priority?: number;
  allow_cache?: boolean | null;
  media_item_id?: number;
  item_title?: string | null;
  checksum?: string | null;
}

export interface MediaDetail extends MediaSummary {
  description: string | null;
  tags: string[];
  categories: string[];
  series: string | null;
  season: number | null;
  episode: number | null;
  restrictions: Record<string, unknown>;
  review_note: string | null;
  reviewed_at: string | null;
  channels: { channel_id: number; role: string }[];
  playback_sources: Source[];
}

export interface Entry {
  id: number;
  start: string;
  end: string;
  start_local: string;
  kind: string;
  title: string;
  media_item_id: number | null;
  playback_source_id: number | null;
  block: string | null;
  overridden: boolean;
}

export interface Channel {
  id: number;
  slug: string;
  name: string;
  tvg_id: string;
  number: number | null;
  description: string | null;
  logo_url: string | null;
  group_title: string;
  enabled: boolean;
  mode: string;
  seed: string;
  repeat_avoid_count: number;
  playback_format: string;
  fallback_item_id: number | null;
  catchup_enabled: boolean;
  catchup_days: number;
  items: number;
  now_playing: string | null;
  breaks_enabled: boolean;
  break_seconds: number;
  card_theme: string;
  break_style: "auto" | "lineup" | "bumper";
  bump_every_minutes: number;
  bumps: Bump[];
  voice: string | null;
  series_run: number | null;
  ads_channel_id: number | null;
  ad_seconds: number;
  on_screen: "off" | "bug" | "bug_next";
  signoff: { start: string; end: string } | null;
  live_windows: LiveWindow[];
  pack_id: number | null;
}

export interface Bump { id?: string; slides: { text: string }[]; date_range?: [string, string]; active?: boolean }

export interface LineupInfo {
  mode: string;
  versions: { v: number; manifest: string; epochMs: number; effectiveAtMs: number; startIndex: number; items: number;
    videoSeconds: number; reason: string; actor: string; createdAt: string | null }[];
  block: { length_ms: number; card_ms: number } | null;
  bump_every_minutes: number;
  channel_bumps: Bump[];
  default_bumps: boolean;
  station_bumps: number;
  segments: { kind: "video" | "up-next" | "bump" | "bump-open" | "ad" | "bump-close"; v: number; cycle: number; start: string; seconds: number; item: number | null;
    title: string | null; bump: [string, string] | null }[];
}

export interface ChannelDetail extends Omit<Channel, "items"> {
  idents_between: boolean;
  filler_pad: boolean;
  logo_file: string | null;
  logo: string | null;
  logo_generated: boolean;
  look: string;
  break_style_resolved: "lineup" | "bumper";
  rule_ids: number[];
  items: { id: number; media_item_id: number; title: string | null; role: string; position: number; duration: number | null;
    review_status: string | null; schedulable: boolean; in_s: number | null; out_s: number | null }[];
  blocks: { id: number; name: string; days: string; start_time: string; end_time: string; tag_filter: string | null; mode: string }[];
}

export interface Rule {
  id: number;
  name: string;
  provider: string;
  kind: string;
  query: string | null;
  params: Record<string, unknown>;
  scan_interval_minutes: number;
  max_results: number;
  enabled: boolean;
  last_run_at: string | null;
  last_status: string | null;
  last_error: string | null;
  last_new_count: number;
  channel_ids: number[];
}

export interface Paged<T> {
  total: number;
  page: number;
  pages: number;
  items: T[];
}

// ---------------------------------------------------------------- channel packs

export interface PackSummary {
  id: string;
  name: string;
  description: string | null;
  number: number | null;
  policy: "auto_air" | "inbox";
  target_hours: number;
  providers: string[];
  blocks: string[];
  theme: string | null;
  installed: boolean;
  installed_version: number | null;
  version: number;
}

export interface InstalledPack {
  id: number;
  key: string;
  name: string;
  version: number;
  policy: "auto_air" | "inbox";
  target_hours: number;
  playable_hours: number;
  enabled: boolean;
  theme_check: boolean;
  theme: string | null;
  theme_check_available: boolean;
  description: string | null;
  channel: { id: number; slug: string; name: string; number: number | null; enabled: boolean } | null;
  rules: { id: number; name: string; provider: string; page: number | null; last_run_at: string | null; last_status: string | null;
    last_new_count: number }[];
  waiting_review: number;
  aired_count: number;
  inbox_count: number;
  installed_at: string;
  last_fill_at: string | null;
  last_fill_status: string | null;
  last_error: string | null;
  refresh_days: number;
  rotate_percent: number;
  last_refresh_at: string | null;
  next_refresh_at: string;
  last_refresh: { checked?: number; gone?: number; back_to_review?: number; waiting_aired?: number; new?: number;
    rotated_out?: number; rotated_back?: number; errors?: string[] };
  resting: number;
  youtube_channels: Partial<Record<"suggested" | "followed" | "dismissed", number>>;
}

export interface FollowedChannel {
  id: number;
  channel_id: string;
  title: string | null;
  status: "suggested" | "followed" | "dismissed";
  hits: number;
  samples: string[];
  ai_verdict: { fits?: boolean | null; reason?: string };
  added_by: string;
  url: string;
  harvested: number;
  followed_at: string | null;
}

export interface ChannelsSummary {
  channels: FollowedChannel[];
  searches_left_today: number;
  search_budget: number;
}

export interface PacksResponse {
  installed: InstalledPack[];
  starters: PackSummary[];
  theme_check_available: boolean;
  theme_check_model: string;
  lab_mode: boolean;
  youtube_available: boolean;
  ai: { backend: string; model: string | null };
}

export interface LiveWindow { days: string[]; start: string; end: string; item_id: number; title?: string }
