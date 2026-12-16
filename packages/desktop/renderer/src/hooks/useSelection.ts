import { useMemo, useState } from 'react';
import type { PhotoWithScore } from '../types/photo';

type Filter = 'all' | 'scored' | 'unscored' | 'favorites';
const key = 'photoscore:favorites';

function readFavorites(): Set<string> {
  try {
    return new Set(JSON.parse(localStorage.getItem(key) ?? '[]'));
  } catch {
    return new Set();
  }
}

export function useSelection(photos: PhotoWithScore[], directory: string | null) {
  const [favorites, setFavorites] = useState(readFavorites);
  const [view, setView] = useState<{ directory: string | null; filter: Filter }>({
    directory,
    filter: 'all',
  });
  const filter = view.directory === directory ? view.filter : 'all';
  const [warning, setWarning] = useState('');

  function saveFavorites(next: Set<string>) {
    setFavorites(next);
    try {
      localStorage.setItem(key, JSON.stringify([...next]));
      setWarning('');
    } catch {
      setWarning('Your favorites will last until reload. Export your picks before closing.');
    }
  }

  function toggle(id: string) {
    const next = new Set(favorites);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    saveFavorites(next);
  }

  function addFavorites(ids: ReadonlySet<string>) {
    saveFavorites(new Set([...favorites, ...ids]));
  }

  const picks = useMemo(() => {
    // Identical originals share a review and only need one copy.
    const selected = new Map<string, PhotoWithScore>();
    for (const photo of photos) {
      if (favorites.has(photo.image_id) && !selected.has(photo.image_id))
        selected.set(photo.image_id, photo);
    }
    return [...selected.values()];
  }, [photos, favorites]);
  const filtered = useMemo(() => {
    if (filter === 'favorites') return picks;
    if (filter === 'all') return photos;
    return photos.filter((p) => (filter === 'scored') === Boolean(p.score));
  }, [filter, photos, picks]);
  const pending = new Set(filtered.filter((p) => !p.score && !p.isScoring).map((p) => p.image_id));
  return {
    filter,
    setFilter: (filter: Filter) => setView({ directory, filter }),
    favorites,
    toggle,
    addFavorites,
    warning,
    picks,
    filtered,
    pending,
  };
}

export type PhotoSelection = ReturnType<typeof useSelection>;
