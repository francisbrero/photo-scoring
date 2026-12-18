import { useState, useEffect } from 'react';
import type { Photo } from '../types/photo';
import { apiFetch } from '../lib/api';
import { useAuth } from '../contexts/AuthContext';

async function fetchLibrary(token: string, signal: AbortSignal): Promise<Photo[]> {
  const photos = new Map<string, Photo>();
  let offset = 0;
  while (!signal.aborted) {
    const response = await apiFetch('/api/photos?limit=100&offset=' + offset, {
      signal,
      headers: { Authorization: 'Bearer ' + token },
    });
    if (!response.ok) throw new Error('Could not load photos (HTTP ' + response.status + ').');
    const { photos: page, has_more } = await response.json();
    if (!Array.isArray(page)) throw new Error('The server returned an invalid photo list.');
    const previousSize = photos.size;
    for (const photo of page) photos.set(photo.id, photo);
    if (!has_more) break;
    if (photos.size === previousSize)
      throw new Error('Could not retrieve the next page of photos.');
    offset += page.length;
  }
  return [...photos.values()];
}

export function usePhotos() {
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const { session } = useAuth();
  const token = session?.access_token;

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    const { signal } = controller;
    fetchLibrary(token, signal)
      .then((items) => {
        if (!signal.aborted) {
          setPhotos(items);
          setError(null);
        }
      })
      .catch((reason) => {
        if (!signal.aborted)
          setError(reason instanceof Error ? reason.message : 'Failed to load photos');
      })
      .finally(() => {
        if (!signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [token]);

  return { photos, setPhotos, loading, error };
}
