import { useMemo, useState } from 'react';
import type { Photo, SortOption } from '../types/photo';
import { fields, scoreAttributes, type Attributes } from '../../../shared/review';

const byName = new Intl.Collator(undefined, { numeric: true });

function complete(photo: Photo): photo is Photo & Attributes {
  return (
    photo.final_score !== null &&
    fields.every((key) => {
      const value = photo[key];
      return typeof value === 'number' && value >= 0 && value <= 1;
    })
  );
}

export function useFilters(saved: Photo[]) {
  // Start with the actual stored ratings, including historical or custom weights.
  const [mix, setMix] = useState<number | null>(null);
  const adjustable = useMemo(() => saved.filter(complete).length, [saved]);
  const photos = useMemo(
    () =>
      mix === null
        ? saved
        : saved.map((photo) => {
            if (!complete(photo)) return photo;
            const { total, aesthetic, technical } = scoreAttributes(photo, mix);
            return {
              ...photo,
              final_score: Number(total.toFixed(2)),
              aesthetic_score: Number(aesthetic.toFixed(4)),
              technical_score: Number(technical.toFixed(4)),
            };
          }),
    [saved, mix],
  );
  const [sortBy, setSortBy] = useState<SortOption>('score_desc');
  const sortedPhotos = useMemo(() => {
    const field =
      sortBy === 'technical'
        ? 'technical_score'
        : sortBy === 'aesthetic'
          ? 'aesthetic_score'
          : 'final_score';
    return [...photos].sort((a, b) => {
      if (sortBy === 'name')
        return byName.compare(
          a.original_filename || a.image_path,
          b.original_filename || b.image_path,
        );
      const left = a[field],
        right = b[field];
      // Missing scores go last in either direction.
      if (left == null || right == null) return Number(left == null) - Number(right == null);
      return sortBy === 'score_asc' ? left - right : right - left;
    });
  }, [photos, sortBy]);
  const stats = useMemo(() => {
    let scored = 0,
      sum = 0;
    for (const { final_score } of photos) {
      if (final_score == null) continue;
      scored++;
      sum += final_score;
    }
    return { count: photos.length, scored, avg: scored ? sum / scored : 0 };
  }, [photos]);
  return { sortBy, setSortBy, sortedPhotos, stats, mix, setMix, adjustable };
}
