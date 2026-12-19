import { scoreAttributes } from '../../../shared/review';
import type { PhotoWithScore } from './types/photo';
import type { Backend, LibraryScores } from './services/sidecar';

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
