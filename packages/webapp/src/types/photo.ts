export interface Photo {
  id: string;
  image_path: string; // Storage path
  original_filename: string | null; // Original filename when uploaded
  image_url: string | null; // Signed URL for displaying the image
  final_score: number | null; // null means not yet scored
  aesthetic_score: number | null;
  technical_score: number | null;
  composition: number | null;
  subject_strength: number | null;
  visual_appeal: number | null;
  sharpness: number | null;
  exposure_balance: number | null;
  noise_level: number | null;
  scene_type?: string;
  lighting?: string;
  subject_position?: string;
  description?: string;
  location_name?: string;
  location_country?: string;
  explanation?: string;
  improvements?: string;
  features_json?: string;
  qwen_aesthetic?: number;
  gpt4o_aesthetic?: number;
  gemini_aesthetic?: number;
}

export function getColorPalette(features?: string): string {
  if (!features) return '';
  try {
    const palette = JSON.parse(features)?.color_palette;
    return typeof palette === 'string' ? palette : '';
  } catch {
    // Older rows can contain a Python representation instead of JSON.
    return '';
  }
}

export interface Correction {
  image_path: string;
  timestamp: string;
  original_score?: number;
  original_aesthetic?: number;
  original_technical?: number;
  score?: number;
  composition?: number;
  subject?: number;
  appeal?: number;
  notes?: string;
}

export type SortOption = 'score_desc' | 'score_asc' | 'name' | 'aesthetic' | 'technical';

export function getScoreLabel(score: number | null): string {
  if (score === null) return 'Not Scored';
  if (score >= 85) return 'Excellent';
  if (score >= 70) return 'Strong';
  if (score >= 50) return 'Competent';
  if (score >= 30) return 'Needs review';
  return 'Check original';
}

export function isScored(photo: Photo): boolean {
  return photo.final_score !== null;
}
