import { scoreAttributes } from '../../../shared/review';
import type { PhotoWithScore } from './types/photo';
import type { Backend, LibraryScores, TriageResults } from './services/sidecar';

export const libraryModels: Record<Backend, string> = {
  quick: 'Local estimate',
  local: 'Qwen',
  cloud: 'Cloud AI',
  openrouter: 'OpenRouter',
};

export function weighted(photo: PhotoWithScore, mix: number): PhotoWithScore {
  if (!photo.score || mix === 60) return photo;
  const { aesthetic, technical, total } = scoreAttributes(photo.score.attributes, mix);
  return {
    ...photo,
    score: {
      ...photo.score,
      aesthetic_score: aesthetic,
      technical_score: technical,
      final_score: total,
    },
  };
}

// The grid and the shortlist share the same full-precision values, even if
// the weight preference could not be saved to local storage.
export function scoredLibrary(
  photos: PhotoWithScore[],
  backend: Backend,
  weight: number,
): LibraryScores | undefined {
  if (!photos.length) return;
  const scores: Record<string, number> = {};
  for (const photo of photos) {
    const score = weighted(photo, weight).score;
    if (!score) return;
    scores[photo.image_id] = score.final_score;
  }
  return { backend, weight, scores };
}

// Use only the scores already in the grid. A file change can leave two
// equally sized folders with different contents, so check the IDs too.
export function libraryOverlap(
  library: LibraryScores | undefined,
  results: TriageResults,
  withinFolder: boolean,
) {
  const count = results.selected_photos.length;
  if (!library || !count) return;
  const { scores } = library;
  if (!withinFolder && Object.keys(scores).length !== results.total_input) return;
  const ids = [
    ...results.selected_photos,
    ...results.remaining_photos,
    ...results.unscored_photos,
  ].map((photo) => photo.image_id);
  if (
    ids.length !== results.total_input ||
    new Set(ids).size !== results.total_input ||
    ids.some((id) => !Number.isFinite(scores[id]))
  )
    return;
  // Match Highest score, including content order for ties, before grouping.
  ids.sort((a, b) => scores[b] - scores[a] || (a < b ? -1 : a > b ? 1 : 0));
  const ranks = new Map(ids.map((id, index) => [id, index + 1]));
  const top = new Set(ids.slice(0, count));
  const shared = results.selected_photos.filter((p) => top.has(p.image_id));
  return { count, shared: shared.length, ranks, scores };
}
