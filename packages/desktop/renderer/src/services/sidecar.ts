import type { ImageRecord, ScoreResult } from '../types/photo';

export async function getBaseUrl(): Promise<string> {
  const sidecarPort = await window.electron.sidecar.getPort();
  if (sidecarPort === null) {
    throw new Error('Sidecar not running');
  }
  return `http://127.0.0.1:${sidecarPort}`;
}

export async function checkHealth() {
  try {
    const baseUrl = await getBaseUrl();
    const response = await fetch(`${baseUrl}/health`);
    if (response.ok) {
      const { apple_vision } = await response.json();
      return { ready: true, appleVision: apple_vision === true };
    }
  } catch {
    // App startup and restarts briefly leave the renderer without a sidecar.
  }
  return { ready: false, appleVision: false };
}

export async function discoverPhotos(directory: string): Promise<ImageRecord[]> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(
    `${baseUrl}/api/photos/discover?directory=${encodeURIComponent(directory)}`,
  );

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to discover photos');
  }

  const data = await response.json();
  return data.images;
}

export function previewUrl(
  base: string,
  image: Pick<ImageRecord, 'file_path' | 'image_id'>,
  size = 480,
  verify = false,
) {
  const query = new URLSearchParams({ path: image.file_path, size: String(size) });
  if (verify) query.set('image_id', image.image_id);
  return `${base}/api/photos/preview?${query}`;
}

export function detailUrl(
  base: string,
  photo: Pick<ImageRecord, 'file_path' | 'image_id'>,
  point: { x: number; y: number },
  viewport: HTMLElement,
) {
  const query = new URLSearchParams({
    path: photo.file_path,
    image_id: photo.image_id,
    x: String(point.x),
    y: String(point.y),
    width: String(Math.min(viewport.clientWidth, 2400)),
    height: String(Math.min(viewport.clientHeight, 2400)),
  });
  return `${base}/api/photos/detail?${query}`;
}

export async function copyPhotos(
  directory: string,
  destination: string,
  photos: ImageRecord[],
  review?: { jobId: string; keeperFolder?: string },
): Promise<number> {
  const base = await getBaseUrl();
  const selected = Object.fromEntries(photos.map((p) => [p.relative_path, p.image_id]));
  const path = review
    ? `/api/triage/${encodeURIComponent(review.jobId)}/copy-reviewed`
    : '/api/photos/copy';
  const response = await fetch(base + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ directory, destination, selected, keeper_folder: review?.keeperFolder }),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || 'Failed to copy photos.');
  return result.copied;
}

const scoreRoutes = {
  quick: 'quick-score',
  local: 'local-score',
  openrouter: 'openrouter-score',
  cloud: 'score',
};
export type Backend = keyof typeof scoreRoutes;

export type LocalModelId = 'qwen' | 'curator' | 'siglip' | 'qwen-vision' | 'scene-models';
export type LocalAction = 'status' | 'install' | 'cancel' | 'remove';

export interface LocalStatus {
  state: 'missing' | 'installing' | 'ready' | 'error';
  stage: 'runtime' | 'model' | 'checking' | 'stopping' | null;
  device: 'cpu' | 'cuda' | 'mps' | null;
  error: string | null;
  unsupported_reason: string | null;
  repair_required: boolean;
  downloaded: number;
  total: number;
  can_remove: boolean;
  in_use: boolean;
}

export async function localAI(
  action: LocalAction,
  model: LocalModelId = 'qwen',
): Promise<LocalStatus> {
  const [method, suffix] = {
    status: ['GET', ''],
    install: ['POST', '/install'],
    cancel: ['POST', '/cancel'],
    remove: ['DELETE', '?confirm=true'],
  }[action];
  const endpoint = model === 'qwen' ? '/api/local-ai' : `/api/${model}`;
  const response = await fetch((await getBaseUrl()) + endpoint + suffix, { method });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || 'Local AI is unavailable.');
  return data;
}

export class UnreadablePhotoError extends Error {}

export async function scorePhoto(
  imagePath: string,
  backend: Backend,
  configPath?: string,
  imageId?: string,
): Promise<ScoreResult> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/inference/${scoreRoutes[backend]}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      image_path: imagePath,
      config_path: configPath,
      image_id: imageId,
    }),
  });

  if (!response.ok) {
    const error = await response.json();
    if (response.status === 422 && (backend === 'quick' || backend === 'local')) {
      throw new UnreadablePhotoError(error.detail || 'Unable to read or review this photo.');
    }
    throw new Error(error.detail || 'Failed to score photo');
  }

  return response.json();
}

export async function rescorePhoto(imagePath: string, configPath?: string): Promise<ScoreResult> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/inference/rescore`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      image_path: imagePath,
      config_path: configPath,
    }),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to rescore photo');
  }

  return response.json();
}

export async function getAttributes(imagePath: string): Promise<ScoreResult['attributes'] | null> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(
    `${baseUrl}/api/inference/attributes?path=${encodeURIComponent(imagePath)}`,
  );

  if (!response.ok) {
    if (response.status === 404) {
      return null;
    }
    const error = await response.json();
    throw new Error(error.detail || 'Failed to get attributes');
  }

  return response.json();
}

export async function getCacheStats(): Promise<{
  total_entries: number;
  cache_size_bytes: number;
}> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/inference/cache/stats`);

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to get cache stats');
  }

  return response.json();
}

export async function getCachedScores(
  images: ImageRecord[],
  backend: Backend,
): Promise<Record<string, ScoreResult | null>> {
  const baseUrl = await getBaseUrl();
  const ids = Object.fromEntries(images.map((image) => [image.file_path, image.image_id]));
  const response = await fetch(`${baseUrl}/api/inference/cached-scores`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ image_paths: Object.keys(ids), image_ids: ids, backend }),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to get cached scores');
  }

  const data = await response.json();
  return data.scores;
}

// Auth API

export interface AuthStatus {
  authenticated: boolean;
  user_email: string | null;
  credits: number | null;
}

export interface AuthResponse {
  authenticated: boolean;
  user_email: string;
  credits: number;
  message: string;
}

export async function getAuthStatus(): Promise<AuthStatus> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/auth/status`);

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to get auth status');
  }

  return response.json();
}

export async function login(email: string, password: string): Promise<AuthResponse> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Login failed');
  }

  return response.json();
}

export async function signup(email: string, password: string): Promise<AuthResponse> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/auth/signup`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Signup failed');
  }

  return response.json();
}

export async function logout(): Promise<{ message: string }> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/auth/logout`, {
    method: 'POST',
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Logout failed');
  }
  return response.json();
}

// Triage API

export interface LibraryScores {
  backend: Backend;
  weight: number;
  scores: Record<string, number>;
}

export interface TriageConfig {
  mode:
    | 'library'
    | 'quick'
    | 'local'
    | 'apple'
    | 'apple-highlights'
    | 'apple-editor'
    | 'apple-siglip'
    | 'apple-siglip-qwen'
    | 'apple-scenes'
    | 'apple-five'
    | 'apple-curator'
    | 'curator'
    | 'account'
    | 'openrouter';
  library?: LibraryScores;
  compare_library?: LibraryScores;
  directory: string;
  target: string;
  criteria: string;
  passes: 1 | 2;
  saved_only?: boolean;
  per_folder?: boolean;
  layout_id?: string;
  group_similar?: boolean;
  include_builtins?: boolean;
  include_curator?: boolean;
  include_qwen?: boolean;
  check_blind?: boolean;
  blind_collection_id?: string;
  keeper_folder?: string;
  keeper_folder_id?: string;
  other_edits_id?: string;
}

export interface FolderLayout {
  layout_id: string;
  folders: { name: string; total: number }[];
}

export async function getFolderLayout(directory: string): Promise<FolderLayout> {
  const query = new URLSearchParams({ directory });
  const response = await fetch(`${await getBaseUrl()}/api/triage/folders?${query}`);
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || 'Could not check the folders.');
  return data;
}

export interface BlindCollection {
  collection_id: string;
  photos: ImageRecord[];
  saved_count: number | null;
  previously_ranked: boolean;
}

export interface KeeperReport {
  total_input: number;
  grouping: {
    replaced: number;
    gained: Record<string, number>;
    lost: Record<string, number>;
  } | null;
  budget: number;
  needed_hits: number;
  keeper_ranks: Record<string, number | null>;
  other_edits?: {
    second_hits: number;
    shuffled_hits: number;
    unanimous_ids: string[];
    unanimous_hits: number;
  } | null;
  same_size_hits: number | null;
  strongest?: {
    count: number;
    same_size_hits: number | null;
    in_shortlist: number;
  } | null;
  reviewed: number;
  hits: number;
  misses: number;
  keeper_count: number;
  review_fraction: number;
  recall: number;
  precision: number | null;
  min_review_for_90: number | null;
  feasible: boolean;
  passed: boolean;
}

export async function getBlindCollection(directory: string): Promise<BlindCollection> {
  const query = new URLSearchParams({ directory });
  const response = await fetch(`${await getBaseUrl()}/api/triage/reference?${query}`);
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || 'Could not open this collection.');
  return data;
}

interface KeeperMatch {
  total_input: number;
  keeper_count: number;
  keeper_folder_id: string;
}

export type MatchedFolder = KeeperMatch & { keeper_folder: string };
export type TravelEdit = 'primary' | 'same' | 'shuffled' | 'all';
export interface TravelTest extends MatchedFolder {
  directory: string;
  trips: number;
  layout_id: string;
  other_edits_id?: string;
}

export interface EditorSheets {
  packet: string;
  brief: string;
}

async function referenceRequest<T>(action: string, input: object): Promise<T> {
  const response = await fetch(`${await getBaseUrl()}/api/triage/reference/${action}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not verify the edit.');
  }
  return data;
}

export async function checkKeeperFolder(
  directory: string,
  keeper_folder: string,
): Promise<MatchedFolder> {
  const match = await referenceRequest<KeeperMatch>('folder', { directory, keeper_folder });
  return { ...match, keeper_folder };
}

export function openTravelTest(edit: TravelEdit, directory?: string): Promise<TravelTest> {
  return referenceRequest('travel', { edit, directory });
}

export function prepareEditorSheets(
  directory: string,
  count: number,
  destination: string,
  shuffle: boolean,
): Promise<EditorSheets> {
  return referenceRequest('sheets', { directory, count, destination, shuffle });
}

export function openEditorSheets(
  directory: string,
  count: number,
  packet: string,
): Promise<EditorSheets | MatchedFolder> {
  return referenceRequest('sheets/open', { directory, count, packet });
}

export function sealEditorReply(
  directory: string,
  count: number,
  packet: string,
  reply: string,
): Promise<MatchedFolder> {
  return referenceRequest('sheets/seal', { directory, count, packet, reply });
}

export async function sealChoices(
  directory: string,
  collection_id: string,
  keeper_ids: string[],
  passed_ids: string[],
) {
  const response = await fetch(`${await getBaseUrl()}/api/triage/reference`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ directory, collection_id, keeper_ids, passed_ids }),
  });
  if (!response.ok) {
    const data = await response.json();
    throw new Error(data.detail || 'Could not save your choices.');
  }
}

export async function copyKeepers(
  directory: string,
  collection_id: string,
  destination: string,
): Promise<number> {
  const response = await fetch(`${await getBaseUrl()}/api/triage/reference/copy`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ directory, collection_id, destination }),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || 'Could not copy your keepers.');
  return data.copied;
}

export interface TriageJob {
  photo_count: number;
  job_id: string;
  status: string;
}

export interface ActiveTriage extends TriageJob {
  config: TriageConfig;
  keeper_count: number;
  collection_id: string;
}

export async function activeTriage(jobId?: string): Promise<ActiveTriage | null> {
  const query = jobId ? '?resume=' + encodeURIComponent(jobId) : '';
  const response = await fetch((await getBaseUrl()) + '/api/triage/active' + query, {
    signal: AbortSignal.timeout(10000),
  });
  if (!response.ok) throw new Error('Could not reconnect to triage.');
  return response.json();
}

export interface TriageProgress {
  phase: string;
  percentage: number;
  message: string;
}

export interface TriageStatus {
  job_id: string;
  status: string;
  total_input: number;
  pass1_survivors: number;
  final_selected: number;
  error_message?: string;
  progress?: TriageProgress;
}

export interface TriagePhoto extends ImageRecord {
  thumbnail?: string;
  rating?: number | null;
}

export interface TriageResults {
  folders?: FolderResult[];
  reviewed_extras: string[];
  review_receipt?: string | null;
  job_id: string;
  total_input: number;
  final_selected: number;
  pass1_survivors: number;
  selected_photos: TriagePhoto[];
  remaining_photos: TriagePhoto[];
  keeper_report: KeeperReport | null;
  strongest_ids?: string[];
  primary_ranking: string;
  saved_rankings: ComparisonRow[];
  saved_keeper_ranks: Record<string, Record<string, number>>;
  combined_at_30: { reviewed: number; hits: number; missed_ids: string[] } | null;
  comparison_notes: string[];
  exploratory: boolean;
  test_issue: 'reference' | 'ranking' | null;
  missed_keepers: ImageRecord[];
  unscored_photos: ImageRecord[];
  alternatives: Record<string, ImageRecord[]>;
}

export interface FolderResult extends Pick<
  TriageResults,
  'keeper_report' | 'saved_rankings' | 'saved_keeper_ranks' | 'combined_at_30'
> {
  name: string;
  image_ids: string[];
  target: number;
}

async function postReview(
  review: TriageResults,
  endpoint: 'extras' | 'summary',
  data: { extras: string[]; loaded?: number[]; failed?: number[] },
) {
  const url = `${await getBaseUrl()}/api/triage/${review.job_id}/${endpoint}`;
  const send = (receipt?: string) =>
    fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...data, receipt }),
    });
  const response = await send();
  // Keep the receipt in memory. A fresh engine can verify the original result
  // even if the files moved or the user already removed the models.
  return response.status === 404 && review.review_receipt
    ? send(review.review_receipt)
    : response;
}

export async function reviewExtras(review: TriageResults, extras: string[]): Promise<string[]> {
  const response = await postReview(review, 'extras', { extras });
  if (!response.ok) throw new Error('Review count unavailable.');
  return response.json();
}

export async function keeperSummary(
  review: TriageResults,
  extras: ReadonlySet<string>,
  loaded: ReadonlySet<number>,
  failed: ReadonlySet<number>,
): Promise<string> {
  const response = await postReview(review, 'summary', {
    extras: [...extras],
    loaded: [...loaded],
    failed: [...failed],
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || 'Could not save your test summary.');
  return data.text;
}

export async function startTriage(config: TriageConfig): Promise<TriageJob> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/triage/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to start triage');
  }

  return response.json();
}

export async function getTriageStatus(jobId: string): Promise<TriageStatus> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/triage/${jobId}/status`);

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to get triage status');
  }

  return response.json();
}

export class TriageConflict extends Error {}

export interface ComparisonRow {
  method: string;
  hits_at_10: number;
  hits_at_20: number;
  hits_at_30: number;
  min_review_for_90: number;
}

export async function getTriageResults(jobId: string): Promise<TriageResults> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/triage/${jobId}/results?thumbnails=false`);

  if (!response.ok) {
    const error = await response.json();
    if (response.status === 409) throw new TriageConflict(error.detail);
    throw new Error(error.detail || 'Failed to get triage results');
  }

  return response.json();
}

export async function getSimilarPicks(
  jobId: string,
  folder: number | undefined,
  signal: AbortSignal,
): Promise<[string, string][]> {
  const query = folder === undefined ? '' : `?folder=${folder}`;
  const base = await getBaseUrl();
  const response = await fetch(`${base}/api/triage/${jobId}/similar-picks${query}`, {
    method: 'POST',
    signal,
  });
  if (response.status === 404) throw new Error('Run triage again to compare these picks.');
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || 'Could not compare these picks.');
  return data;
}

export async function skipComparisons(jobId: string): Promise<void> {
  const base = await getBaseUrl();
  const response = await fetch(`${base}/api/triage/${jobId}/skip-comparisons`, {
    method: 'POST',
  });
  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Could not stop extra comparisons.');
  }
}

export async function cancelTriage(jobId: string): Promise<void> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/triage/${jobId}`, {
    method: 'DELETE',
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to cancel triage');
  }
}

// Settings API - OpenRouter API Key

export interface ApiKeyStatus {
  is_set: boolean;
  masked_key?: string;
}

export async function getApiKeyStatus(): Promise<ApiKeyStatus> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/settings/api-key`);

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to get API key status');
  }

  return response.json();
}

export async function setApiKey(apiKey: string): Promise<void> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/settings/api-key`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ api_key: apiKey }),
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to set API key');
  }
}

export async function deleteApiKey(): Promise<void> {
  const baseUrl = await getBaseUrl();
  const response = await fetch(`${baseUrl}/api/settings/api-key`, {
    method: 'DELETE',
  });

  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Failed to delete API key');
  }
}
