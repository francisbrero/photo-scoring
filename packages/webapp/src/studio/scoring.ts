import { scoreAttributes, type Review } from '../../../shared/review';
export { exportCsv, fields, labels, type Attributes, type Review } from '../../../shared/review';
export type Photo = Review & {
  id: string;
  name: string;
  src: string | Blob;
  thumb: string | Blob;
  width: number;
  height: number;
  csv?: { final_score: number; aesthetic_score: number; technical_score: number };
  favorite: boolean;
  sample?: boolean;
  ai?: Review;
};

export function score(photo: Photo, mix: number | null) {
  const review = photo.ai ?? photo;
  if (mix === null && photo.csv) {
    const {
      final_score: total,
      aesthetic_score: aesthetic,
      technical_score: technical,
    } = photo.csv;
    return { photo, review, total, aesthetic, technical };
  }
  return { photo, review, ...scoreAttributes(review.attributes, mix ?? 60) };
}
export type Ranked = ReturnType<typeof score>;
