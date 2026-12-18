import { useEffect, useRef, useState } from 'react';
import { readPhoto, requestReview } from './analyze';
import { expandFolders, openSource, type Source } from './importFiles';
import { samples } from './samples';
import type { Photo } from './scoring';
import { clearPhotos, deletePhoto, loadPhotos, savePhoto, updatePhoto } from './storage';

const csvMode =
  document.querySelector('meta[name="photo-library"]')?.getAttribute('content') === 'csv';

export function useLibrary() {
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState('');
  const [progress, setProgress] = useState('');
  const [storageError, setStorageError] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const demo = !csvMode && (!photos.length || !!photos[0].sample);

  useEffect(() => {
    let disposed = false;
    async function init() {
      try {
        if (csvMode) {
          const response = await fetch('/api/library');
          if (!response.ok) throw Error();
          const { photos, skipped } = await response.json();
          if (disposed) return;
          setPhotos(photos);
          if (skipped) setMessage(skipped + ' CSV rows skipped. Check file paths and scores.');
        } else {
          const saved = await loadPhotos();
          if (!disposed) setPhotos(saved);
        }
      } catch {
        if (csvMode) setMessage('Could not load scores. Check the viewer server and CSV file.');
        else setStorageError(true);
      } finally {
        if (!disposed) setLoading(false);
      }
    }
    init();
    return () => {
      disposed = true;
      controller.current?.abort();
    };
  }, []);

  async function update(photo: Photo, changes: Pick<Photo, 'favorite'> | Pick<Photo, 'ai'>) {
    if (!csvMode && !photo.sample) {
      await updatePhoto(photo.id, changes).catch(() => setStorageError(true));
    }
    setPhotos((prev) =>
      (prev.length ? prev : samples).map((p) => (p.id === photo.id ? { ...p, ...changes } : p)),
    );
  }

  async function add(sources: Source[]) {
    if (csvMode || loading || controller.current || !sources.length) return;
    if (!crypto.subtle) {
      setMessage('Open this workspace on localhost or HTTPS for private imports.');
      return;
    }
    const signal = (controller.current = new AbortController()).signal;
    setProgress('Reading files…');
    const { files, unreadable } = await expandFolders(sources, signal);
    const seen = new Set(photos.map((p) => p.id));
    // Persist each photo as it finishes. Batch UI updates so a large import
    // doesn't rebuild and sort the filmstrip on every single file.
    let batch: Photo[] = [];
    let lastUpdate = 0;
    function flush() {
      if (!batch.length) return;
      const ready = batch;
      batch = [];
      lastUpdate = performance.now();
      setPhotos((prev) => (prev[0]?.sample ? ready : [...prev, ...ready]));
    }
    let imported = 0,
      duplicates = 0,
      failed = unreadable;
    setMessage('');
    for (const [i, source] of files.entries()) {
      if (signal.aborted) break;
      setProgress('Analyzing ' + (i + 1) + ' of ' + files.length);
      try {
        const photo = await readPhoto(await openSource(source), seen);
        if (signal.aborted) break;
        if (!photo) {
          duplicates++;
          continue;
        }
        if (!(source instanceof File)) photo.name = source.fullPath.replace(/^\//, '');
        seen.add(photo.id);
        imported++;
        batch.push(photo);
        if (imported === 1 || performance.now() - lastUpdate > 180) flush();
        await savePhoto(photo).catch(() => setStorageError(true));
      } catch {
        failed++;
      }
    }
    flush();
    const parts = [imported + ' imported'];
    if (!files.length && !failed && !signal.aborted) parts.push('No files found');
    if (duplicates) parts.push(duplicates + ' duplicate(s) skipped');
    if (failed) parts.push(failed + ' unreadable or unsupported');
    if (signal.aborted) parts.push('Import stopped');
    setMessage(parts.join(' · '));
    setProgress('');
    controller.current = null;
  }

  async function review(items: Photo[], key: string) {
    if (controller.current) return;
    const signal = (controller.current = new AbortController()).signal;
    setMessage('');
    try {
      for (const [i, photo] of items.entries()) {
        setProgress('Reviewing ' + (i + 1) + ' of ' + items.length);
        const ai = await requestReview(photo, key, signal);
        if (signal.aborted) break;
        await update(photo, { ai });
      }
    } catch (e) {
      setMessage(
        signal.aborted ? 'Review stopped' : e instanceof Error ? e.message : 'Review failed',
      );
    } finally {
      controller.current = null;
      setProgress('');
    }
  }

  async function remove(id: string) {
    if (csvMode || controller.current || demo) return;
    try {
      await deletePhoto(id);
      setPhotos((previous) => previous.filter((photo) => photo.id !== id));
      setMessage('Photo removed from this browser. Original unchanged.');
    } catch {
      setMessage('Could not remove this photo from browser storage.');
    }
  }

  async function clear() {
    if (csvMode || controller.current || demo) return;
    try {
      await clearPhotos();
      setStorageError(false);
      setPhotos([]);
      setMessage('');
    } catch {
      setMessage('Could not clear browser storage.');
    }
  }

  return {
    photos: photos.length || csvMode ? photos : samples,
    demo,
    csvMode,
    loading,
    message,
    setMessage,
    storageError,
    progress,
    busy: loading || !!progress,
    stop: () => controller.current?.abort(),
    update,
    add,
    remove,
    clear,
    review,
  };
}
