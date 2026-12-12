/** Synchronized TypeScript contracts aligned with backend/schemas & engine/contracts. */

export type AvailabilityStatus = "available" | "partial" | "unavailable";
export type EnergyDirection = "low_to_high" | "high_to_low" | "stable";
export type BridgeStyle = "ambient" | "piano" | "electronic" | "cinematic";
export type GeneratorSource = "hosted_ai" | "fluidsynth_fallback";

export type BridgeJobStatus =
  | "queued"
  | "processing"
  | "completed"
  | "failed"
  | "cancelled"
  | "expired";

export type PlaybackState =
  | "IDLE"
  | "LOADING"
  | "PLAYING_SONG"
  | "PAUSED"
  | "SEEKING"
  | "NATURAL_END"
  | "PLAY_BRIDGE"
  | "FALLBACK_OR_SKIP";

export type RepeatMode = "off" | "one" | "all";

export interface AudioSegmentMetadata {
  segment_type: string;
  start_ms: number;
  end_ms: number;
  duration_ms: number;
  silence_trimmed: boolean;
  storage_ref: string | null;
}

export interface AudioAnalysisResult {
  track_id: string;
  asset_version: string;
  analyzer_version: string;
  availability: AvailabilityStatus;
  bpm: number | null;
  bpm_confidence: number | null;
  key: string | null;
  scale: string | null;
  key_confidence: number | null;
  energy_profile: {
    mean_energy: number;
    intro_energy: number | null;
    outro_energy: number | null;
    curve: number[];
  } | null;
  intro_segment?: AudioSegmentMetadata | null;
  outro_segment?: AudioSegmentMetadata | null;
}

export interface TrackAsset {
  id: string;
  track_id: string;
  mime_type: string;
  file_size: number;
  checksum: string;
  sample_rate: number | null;
  channels: number | null;
  stream_url: string;
  created_at: string;
}

export interface Track {
  id: string;
  title: string;
  artist: string;
  album: string;
  duration_ms: number;
  artwork_url: string | null;
  source_type: string;
  stream_url?: string;
  asset?: TrackAsset | null;
  analysis?: AudioAnalysisResult | null;
  is_favorite?: boolean;
  play_count?: number;
  created_at: string;
  updated_at: string;
}

export interface PlaylistTrackItem extends Track {
  position: number;
  is_favorite: boolean;
  play_count: number;
}

export interface Playlist {
  id: string;
  name: string;
  description: string;
  is_demo: boolean;
  tracks: PlaylistTrackItem[];
}

export interface GuestDemoResponse {
  playlist_id: string;
  name: string;
  tracks: Track[];
  prewarmed_pairs: number;
}

export interface AnalysisResponse {
  id: string;
  track_id: string;
  result: AudioAnalysisResult;
  created_at: string;
}

export interface TransitionPlanPayload {
  source_track_id: string;
  target_track_id: string;
  source_asset_version: string;
  target_asset_version: string;
  source_segment_ref?: string | null;
  target_segment_ref?: string | null;
  source_bpm: number | null;
  target_bpm: number | null;
  bridge_bpm: number;
  source_key: string | null;
  target_key: string | null;
  bridge_key: string;
  bridge_scale: string;
  energy_direction: EnergyDirection;
  duration_seconds: number;
  style: BridgeStyle;
  instruments: string[];
  prompt: string;
  generation_parameters: Record<string, unknown>;
  planner_version: string;
}

export interface BridgeAsset {
  id: string;
  source_track_id: string;
  target_track_id: string;
  job_id: string;
  duration_seconds: number;
  mime_type: string;
  generator_source: GeneratorSource;
  generation_parameters_hash: string;
  audio_url: string;
  cached: boolean;
  blob_url?: string;
  created_at: string;
}

export interface BridgeJob {
  id: string;
  transition_plan_id: string;
  source_track_id: string;
  target_track_id: string;
  status: BridgeJobStatus;
  progress: number;
  provider: string;
  generator_source: GeneratorSource | null;
  cached: boolean;
  error_code: string | null;
  error_message: string | null;
  plan: TransitionPlanPayload | null;
  result_asset: BridgeAsset | null;
  created_at: string;
  updated_at: string;
}

/**
 * Compile-time guard: the backend always returns these fields, so they must never
 * become optional in TypeScript. Fails `npm run build` if the contract drifts.
 */
type OptionalKeys<T> = {
  [K in keyof T]-?: object extends Pick<T, K> ? K : never;
}[keyof T];

type Assert<T extends true> = T;

export type TrackCreatedAtIsRequired = Assert<
  "created_at" extends OptionalKeys<Track> ? false : true
>;
export type TrackUpdatedAtIsRequired = Assert<
  "updated_at" extends OptionalKeys<Track> ? false : true
>;
export type PlanSourceAssetVersionIsRequired = Assert<
  "source_asset_version" extends OptionalKeys<TransitionPlanPayload> ? false : true
>;
export type PlanTargetAssetVersionIsRequired = Assert<
  "target_asset_version" extends OptionalKeys<TransitionPlanPayload> ? false : true
>;
export type PlanGenerationParametersIsRequired = Assert<
  "generation_parameters" extends OptionalKeys<TransitionPlanPayload> ? false : true
>;
