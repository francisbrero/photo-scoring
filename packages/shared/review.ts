// Browser and Electron both recompute scores from stored, normalized attributes.
// These defaults are shared with photo_score/scoring/reducer.py.
export const fields = [
  'composition',
  'subject_strength',
  'visual_appeal',
  'sharpness',
  'exposure_balance',
  'noise_level',
] as const;
export const labels = [
  'Composition',
  'Subject strength',
  'Visual appeal',
  'Sharpness',
  'Exposure',
  'Noise control',
];
export type Attributes = Record<(typeof fields)[number], number>;
export type Review = { attributes: Attributes; critique: string; tip: string; source: string };
export type Scores = { total: number; aesthetic: number; technical: number };
export type ExportRow = Scores & {
  photo: { name: string; favorite?: boolean };
  review: Review;
};

export function scoreAttributes(a: Attributes, mix = 60): Scores {
  const aesthetic = 0.4 * a.composition + 0.35 * a.subject_strength + 0.25 * a.visual_appeal;
  const technical = 0.4 * a.sharpness + 0.35 * a.exposure_balance + 0.25 * a.noise_level;
  const penalty =
    (1 - 0.5 * Math.max(0, 1 - a.sharpness / 0.2)) *
    (1 - 0.3 * Math.max(0, 1 - a.exposure_balance / 0.1));
  const total = (mix * aesthetic + (100 - mix) * technical) * penalty;
  return { aesthetic, technical, total };
}

export function exportCsv(items: ExportRow[]) {
  const rows = [
    [
      'image_path',
      'final_score',
      'aesthetic_score',
      'technical_score',
      ...fields,
      'favorite',
      'source',
      'critique',
      'tip',
    ],
    ...items.map(({ photo, total, aesthetic, technical, review }) => [
      photo.name,
      total.toFixed(2),
      aesthetic.toFixed(4),
      technical.toFixed(4),
      ...fields.map((k) => review.attributes[k]),
      photo.favorite == null ? '' : Number(photo.favorite),
      review.source,
      review.critique,
      review.tip,
    ]),
  ];
  downloadCsv(rows, 'photo-scores.csv');
}

export function csvText(rows: (string | number | null | undefined)[][]) {
  const quote = (value: string | number | null | undefined) => {
    const text = String(value ?? '');
    return '"' + (/^\s*[=+@-]/.test(text) ? "'" : '') + text.replaceAll('"', '""') + '"';
  };
  return rows.map((row) => row.map(quote).join(',')).join('\r\n');
}

export function downloadCsv(rows: (string | number | null | undefined)[][], filename: string) {
  downloadText(csvText(rows), filename, 'text/csv');
}

export function downloadText(text: string, filename: string, type = 'text/plain') {
  const blob = new Blob([text], { type: type + ';charset=utf-8' });
  const link = document.createElement('a');
  link.download = filename;
  link.href = URL.createObjectURL(blob);
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

const weightKey = 'photoscore:aesthetic-weight';

export function loadWeight() {
  try {
    const stored = localStorage.getItem(weightKey);
    if (stored === null) return null;
    const value = Number(stored);
    return Number.isInteger(value) && value >= 0 && value <= 100 ? value : null;
  } catch {
    return null;
  }
}

export function saveWeight(value: number | null) {
  if (value === null) localStorage.removeItem(weightKey);
  else localStorage.setItem(weightKey, String(value));
}
