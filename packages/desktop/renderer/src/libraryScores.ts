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
  // Keep the original display order for the comparison, including the effect
  // of grouping. A frame the active method couldn't score has no triage rank.
  const outside = new Map(
    [...results.remaining_photos, ...results.unscored_photos].map((p) => [p.image_id, p]),
  );
  const omitted = ids.slice(0, count).flatMap((id) => outside.get(id) ?? []);
  const positions = new Map(
    results.remaining_photos.map((p, index) => [p.image_id, count + index + 1]),
  );
  // Only identify relationships the engine actually returned for this shortlist.
  const similarTo = new Map<string, { rank: number; filename: string }>();
  results.selected_photos.forEach((pick, index) => {
    for (const other of results.alternatives[pick.image_id] ?? []) {
      similarTo.set(other.image_id, { rank: index + 1, filename: pick.filename });
    }
  });
  return {
    count,
    total: ids.length,
    shared: count - omitted.length,
    ranks,
    scores,
    omitted,
    positions,
    similarTo,
  };
}

export type LibraryComparison = NonNullable<ReturnType<typeof libraryOverlap>>;
