import { useState, useCallback, useRef } from 'react';
import type { PhotoWithScore } from '../types/photo';
import {
  type Backend,
  UnreadablePhotoError,
  discoverPhotos,
  getBaseUrl,
  previewUrl,
  scorePhoto,
  getCachedScores,
} from '../services/sidecar';

const LAST_DIRECTORY_KEY = 'photo-scoring-last-directory';
const FOLDER_LIBRARY_KEY = 'photo-scoring-folder-library';

export interface FolderInfo {
  path: string;
  name: string;
  addedAt: string;
  lastOpenedAt: string;
}

function loadFolderLibrary(): FolderInfo[] {
  try {
    const stored = localStorage.getItem(FOLDER_LIBRARY_KEY);
    return stored ? JSON.parse(stored) : [];
  } catch {
    return [];
  }
}

function saveFolderLibrary(folders: FolderInfo[]): void {
  localStorage.setItem(FOLDER_LIBRARY_KEY, JSON.stringify(folders));
}

function addToFolderLibrary(directory: string): FolderInfo[] {
  const folders = loadFolderLibrary();
  const now = new Date().toISOString();
  const name = directory.split(/[\\/]/).pop() || directory;

  const existingIndex = folders.findIndex((f) => f.path === directory);
  if (existingIndex >= 0) {
    // Update lastOpenedAt
    folders[existingIndex].lastOpenedAt = now;
  } else {
    // Add new folder
    folders.push({
      path: directory,
      name,
      addedAt: now,
      lastOpenedAt: now,
    });
  }

  // Sort by lastOpenedAt (most recent first)
  folders.sort((a, b) => new Date(b.lastOpenedAt).getTime() - new Date(a.lastOpenedAt).getTime());

  saveFolderLibrary(folders);
  return folders;
}

export function usePhotos() {
  const [backend, setBackend] = useState<Backend>(() =>
    localStorage.getItem('photo-scoring-mode') === 'local' ? 'local' : 'quick',
  );
  const generation = useRef(0);
  const scoresShown = useRef(false);
  const batch = useRef<AbortController | null>(null);
  const [scoringAll, setScoringAll] = useState(false);
  const scoring = useRef(new Set<string>());
  const [photos, setPhotos] = useState<PhotoWithScore[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [currentDirectory, setCurrentDirectory] = useState<string | null>(null);
  const [initialized, setInitialized] = useState(false);
  const [folderLibrary, setFolderLibrary] = useState<FolderInfo[]>(loadFolderLibrary);

  const stopScoring = useCallback(() => {
    batch.current?.abort();
  }, []);

  const loadPhotos = useCallback(
    async (directory: string, mode = backend) => {
      stopScoring();
      const run = ++generation.current;
      scoresShown.current = false;
      setIsLoading(true);
      setError(null);

      // Clear existing photos immediately when switching folders
      setPhotos([]);
      setCurrentDirectory(directory);

      try {
        const [images, base] = await Promise.all([discoverPhotos(directory), getBaseUrl()]);
        if (run !== generation.current) return;
        localStorage.setItem(LAST_DIRECTORY_KEY, directory);
        setFolderLibrary(addToFolderLibrary(directory));
        // Let the browser request only visible thumbnails. Reuse discovery hashes
        // for cache lookup so opening a folder needs one pass over the originals.
        const entries = images.map((image) => ({ ...image, thumbnail: previewUrl(base, image) }));
        setPhotos(entries);
        if (images.length) {
          const scores = await getCachedScores(images, mode);
          if (run !== generation.current) return;
          scoresShown.current = Object.values(scores).some(Boolean);
          setPhotos(
            entries.map((entry) => ({ ...entry, score: scores[entry.file_path] ?? undefined })),
          );
        }
      } catch (err) {
        if (run === generation.current)
          setError(err instanceof Error ? err.message : 'Failed to load photos');
      } finally {
        if (run === generation.current) setIsLoading(false);
      }
    },
    [backend, stopScoring],
  );

  function changeBackend(next: Backend, folder = currentDirectory) {
    setBackend(next);
    // On restart remember a local preference. Cloud use always needs an explicit choice.
    localStorage.setItem('photo-scoring-mode', next === 'local' ? 'local' : 'quick');
    if (folder) loadPhotos(folder, next);
  }

  const scoreSinglePhoto = useCallback(
    async (imageId: string) => {
      const photo = photos.find((p) => p.image_id === imageId);
      if (!photo || isLoading || scoring.current.has(imageId)) return false;
      const run = generation.current;
      scoring.current.add(imageId);
      if (!batch.current) setError(null);

      setPhotos((prev) =>
        prev.map((p) => (p.image_id === imageId ? { ...p, isScoring: true } : p)),
      );

      try {
        const ids = scoresShown.current ? undefined : photos.map((p) => p.image_id);
        const result = await scorePhoto(photo.file_path, backend, undefined, ids);
        if (run !== generation.current) return;
        if (result.image_id !== imageId) throw new Error('Photo changed. Refresh your folder.');
        scoresShown.current = true;
        setPhotos((prev) =>
          prev.map((p) => (p.image_id === imageId ? { ...p, score: result, isScoring: false } : p)),
        );
        return true;
      } catch (err) {
        if (run !== generation.current) return false;
        const message = err instanceof Error ? err.message : 'Failed to score photo';
        setError(`${photo.filename} · ${message}`);
        setPhotos((prev) =>
          prev.map((p) => (p.image_id === imageId ? { ...p, isScoring: false } : p)),
        );
        return err instanceof UnreadablePhotoError ? 'skipped' : false;
      } finally {
        scoring.current.delete(imageId);
      }
    },
    [photos, backend, isLoading],
  );

  const scoreAllPhotos = useCallback(
    async (unscored: ReadonlySet<string>) => {
      if (batch.current || isLoading) return;
      const controller = new AbortController();
      batch.current = controller;
      setScoringAll(true);
      setError(null);
      try {
        for (const id of unscored) {
          if (controller.signal.aborted) break;
          const result = await scoreSinglePhoto(id);
          // Skip individual broken images. Stop if the engine or provider fails.
          if (!result && backend !== 'quick') break;
        }
      } finally {
        batch.current = null;
        setScoringAll(false);
      }
    },
    [backend, isLoading, scoreSinglePhoto],
  );

  // Get the last opened directory (for auto-loading on startup)
  const getLastDirectory = useCallback(() => {
    return localStorage.getItem(LAST_DIRECTORY_KEY);
  }, []);

  // Remove a folder from the library
  const removeFromLibrary = useCallback(
    (path: string) => {
      const folders = loadFolderLibrary().filter((f) => f.path !== path);
      saveFolderLibrary(folders);
      setFolderLibrary(folders);

      // If we're removing the current directory, clear it
      if (path === currentDirectory) {
        stopScoring();
        generation.current++;
        setIsLoading(false);
        setPhotos([]);
        setCurrentDirectory(null);
        localStorage.removeItem(LAST_DIRECTORY_KEY);
      }
    },
    [currentDirectory, stopScoring],
  );

  return {
    backend,
    changeBackend,
    photos,
    isLoading,
    error,
    currentDirectory,
    loadPhotos,
    scorePhoto: scoreSinglePhoto,
    scoreAllPhotos,
    scoringAll,
    stopScoring,
    getLastDirectory,
    initialized,
    setInitialized,
    folderLibrary,
    removeFromLibrary,
  };
}
