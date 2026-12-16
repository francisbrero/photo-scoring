import { useState, type MouseEvent } from 'react';
import { ImageOff, LoaderCircle, ZoomIn, ZoomOut } from 'lucide-react';
import { detailUrl, type TriagePhoto } from '../../services/sidecar';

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

export function ZoomButton({ active, toggle }: { active: boolean; toggle: () => void }) {
  const label = active ? 'Fit photo' : 'Inspect detail';
  return (
    <button
      type="button"
      className="tool"
      aria-label={label}
      aria-pressed={active}
      aria-keyshortcuts="Z"
      title={`${label} (Z)`}
      onClick={toggle}
    >
      {active ? <ZoomOut size={18} /> : <ZoomIn size={18} />}
    </button>
  );
}

export function PhotoDetail({
  base,
  photo,
  point,
  close,
}: {
  base: string;
  photo: TriagePhoto;
  point: Point;
  close: () => void;
}) {
  const [viewport, setViewport] = useState<HTMLButtonElement | null>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>('loading');
  return (
    <button
      type="button"
      aria-label="Return to full photo"
      title="Click to see the full photo"
      ref={setViewport}
      onClick={close}
      className="absolute inset-0 w-full h-full flex items-center justify-center overflow-hidden bg-gray-950 enabled:cursor-zoom-out"
    >
      {status === 'failed' ? (
        <span role="alert" className="flex items-center gap-2 text-gray-300">
          <ImageOff size={17} /> Detail unavailable. Return to the preview and check the original.
        </span>
      ) : (
        <>
          {status === 'loading' && (
            <LoaderCircle aria-label="Loading detail" className="animate-spin text-gray-400" />
          )}
          {viewport && (
            <img
              src={detailUrl(base, photo, point, viewport)}
              alt="Original detail"
              draggable={false}
              className="shrink-0 max-w-none max-h-none"
              onLoad={() => setStatus('ready')}
              onError={() => setStatus('failed')}
            />
          )}
          {status === 'ready' && (
            <span className="absolute left-3 bottom-3 text-xs bg-black/70 text-white rounded-md px-2 py-1">
              Original detail · Z to fit
            </span>
          )}
        </>
      )}
    </button>
  );
}
