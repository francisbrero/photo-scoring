import { useMemo, useState } from 'react';
import type { Photo, Correction } from '../types/photo';
import { downloadCsv, fields } from '../../../shared/review';

type Corrections = Record<string, Correction>;

function read(key: string): Corrections {
  try {
    const data = JSON.parse(localStorage.getItem(key) ?? '{}');
    return data && typeof data === 'object' && !Array.isArray(data) ? data : {};
  } catch {
    return {};
  }
}

export function useCorrections(userId: string, photos: Photo[]) {
  const key = 'photo_corrections:' + userId;
  const [saved, setSaved] = useState(() => read(key));
  const [legacy] = useState(() => read('photo_corrections'));
  const [storageError, setStorageError] = useState(false);
  // Old versions wrote a single shared dictionary. Only expose corrections
  // belonging to photos returned by the authenticated library request.
  const corrections = useMemo(() => {
    const entries: Corrections = Object.create(null);
    for (const { image_path } of photos) {
      const entry = saved[image_path] ?? legacy[image_path];
      if (entry?.image_path === image_path) entries[image_path] = entry;
    }
    return entries;
  }, [photos, saved, legacy]);

  function updateCorrection(
    imagePath: string,
    field: keyof Correction,
    value: string | number,
    photo: Photo,
  ) {
    // Keep the baseline from the account even during a local weight preview.
    const original = photos.find((row) => row.id === photo.id) ?? photo;
    const existing = corrections[imagePath] ?? {
      image_path: imagePath,
      original_score: original.final_score ?? undefined,
      original_aesthetic: original.aesthetic_score ?? undefined,
      original_technical: original.technical_score ?? undefined,
    };
    const next = {
      ...saved,
      [imagePath]: { ...existing, [field]: value, timestamp: new Date().toISOString() },
    };
    setSaved(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
      setStorageError(false);
    } catch {
      setStorageError(true);
    }
  }

  const correctionsCount = Object.keys(corrections).length;
  function exportCorrections() {
    const exported_at = new Date().toISOString();
    const data = {
      exported_at,
      corrections_count: correctionsCount,
      corrections: Object.values(corrections),
    };
    const link = document.createElement('a');
    link.href = URL.createObjectURL(
      new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }),
    );
    link.download = 'photo_corrections_' + exported_at.slice(0, 10) + '.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  function exportCSV(ordered: Photo[]) {
    const headers = [
      'image_path',
      'final_score',
      'aesthetic_score',
      'technical_score',
      ...fields,
      'scene_type',
      'lighting',
      'subject_position',
      'description',
      'location_name',
      'location_country',
      'human_score',
      'human_composition',
      'human_subject',
      'human_appeal',
      'human_notes',
      'original_filename',
      'critique',
      'tip',
    ];
    const rows = ordered.map((photo) => {
      const c = corrections[photo.image_path];
      return [
        photo.image_path,
        photo.final_score,
        photo.aesthetic_score,
        photo.technical_score,
        ...fields.map((field) => photo[field]),
        photo.scene_type,
        photo.lighting,
        photo.subject_position,
        photo.description,
        photo.location_name,
        photo.location_country,
        c?.score,
        c?.composition,
        c?.subject,
        c?.appeal,
        c?.notes,
        photo.original_filename,
        photo.explanation,
        photo.improvements,
      ];
    });
    downloadCsv(
      [headers, ...rows],
      'photo_scores_corrected_' + new Date().toISOString().slice(0, 10) + '.csv',
    );
  }
  return {
    corrections,
    updateCorrection,
    exportCorrections,
    exportCSV,
    correctionsCount,
    storageError,
  };
}
