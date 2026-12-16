import { useEffect, useRef, useState } from 'react';
import { ImageOff, LoaderCircle, ZoomIn, ZoomOut } from 'lucide-react';
import { detailUrl, type TriagePhoto } from '../../services/sidecar';
import type { Point } from './photoPoint';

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
  const viewport = useRef<HTMLButtonElement>(null);
  const [source, setSource] = useState('');
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>('loading');

  useEffect(() => {
    const node = viewport.current!;
    let active = '';
    let timer: ReturnType<typeof setTimeout>;
    const observer = new ResizeObserver(() => {
      clearTimeout(timer);
      if (!node.clientWidth || !node.clientHeight) return;
      const url = detailUrl(base, photo, point, node);
      if (url === active) return;
      // Recenter the same point after resizing, without decoding an original
      // for every intermediate window size.
      timer = setTimeout(
        () => {
          active = url;
          setStatus('loading');
          setSource(url);
        },
        active ? 140 : 0,
      );
    });
    observer.observe(node);
    return () => {
      observer.disconnect();
      clearTimeout(timer);
    };
  }, [base, photo, point]);

  return (
    <button
      type="button"
      aria-label="Return to full photo"
      title="Click to see the full photo"
      ref={viewport}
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
            <LoaderCircle
              aria-label="Loading detail"
              className="absolute animate-spin text-gray-400"
            />
          )}
          {source && (
            <img
              key={source}
              src={source}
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
