import type { MouseEvent } from 'react';

export type Point = { x: number; y: number };
export const center: Point = { x: 0.5, y: 0.5 };

// The preview is letterboxed with object-contain. Map back to the upright
// photo so inspection works for portrait, landscape and rotated originals.
export function photoPoint(event: MouseEvent<HTMLImageElement>): Point {
  const img = event.currentTarget;
  const box = img.getBoundingClientRect();
  if (!img.naturalWidth || !img.naturalHeight) return center;
  const scale = Math.min(box.width / img.naturalWidth, box.height / img.naturalHeight);
  const position = (distance: number, size: number) =>
    Math.min(1, Math.max(0, 0.5 + distance / (size * scale)));
  return {
    x: position(event.clientX - box.left - box.width / 2, img.naturalWidth),
    y: position(event.clientY - box.top - box.height / 2, img.naturalHeight),
  };
}
