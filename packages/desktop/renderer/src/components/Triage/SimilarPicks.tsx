import { useEffect, useRef, useState } from 'react';
import { Check, ChevronLeft, ChevronRight, Columns2, Maximize2, Minus } from 'lucide-react';
import { getSimilarPicks, type TriagePhoto } from '../../services/sidecar';
import { ReviewImage, type PreviewSelection } from './ReviewPreview';

interface Props {
  jobId: string;
  folder?: number;
  picks: TriagePhoto[];
  base: string;
  selected: ReadonlySet<string>;
  toggle: (id: string) => void;
  inspect: (selection: PreviewSelection) => void;
}

type Pair = [number, number];

// The server can name only original picks in this folder. Never look up a
// photo in the rest of the album, even if an old response arrives late.
function positions(picks: TriagePhoto[], pairs: [string, string][]): Pair[] {
  const ranks = new Map(picks.map((p, i) => [p.image_id, i]));
  const used = new Set<number>();
  return pairs.map(([a, b]) => {
    const first = ranks.get(a);
    const second = ranks.get(b);
    if (first === undefined || second === undefined || first >= second ||
        used.has(first) || used.has(second) || used.size >= 10) {
      throw new Error('These picks changed. Reopen the shortlist to compare them.');
    }
    used.add(first);
    used.add(second);
    return [first, second];
  });
}

export function SimilarPicks({ jobId, folder, picks, base, selected, toggle, inspect }: Props) {
  const [open, setOpen] = useState(false);
  const [pairs, setPairs] = useState<Pair[]>();
  const [index, setIndex] = useState(0);
  const [error, setError] = useState('');
  const panel = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!open || pairs) return;
    const controller = new AbortController();
    const { signal } = controller;
    getSimilarPicks(jobId, folder, signal).then((ids) => {
      if (!signal.aborted) setPairs(positions(picks, ids));
    }).catch((reason) => {
      if (!signal.aborted) setError(reason instanceof Error ? reason.message : 'Could not compare picks.');
    });
    return () => controller.abort();
  }, [open, pairs, jobId, folder, picks]);

  const pair = pairs?.[index];
  useEffect(() => {
    if (open && pair) panel.current?.scrollIntoView({ block: 'center' });
  }, [open, pair]);

  return (
    <section
      aria-label="Possible repeats"
      ref={panel}
      className={open ? 'mb-5 rounded-xl border border-gray-700 bg-gray-900 p-3' : 'mb-4'}
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <button
          className="control"
          aria-expanded={open}
          onClick={() => {
            setError('');
            setOpen(!open);
          }}
        >
          <Columns2 size={16} className="text-violet-300" />
          {open ? 'Close pairs' : 'Compare similar picks'}
        </button>
        {!open && <span className="text-xs text-gray-400">Shortlist only · No extra reviews</span>}
        {open && pair && pairs && (
          <>
            <h3 className="text-sm font-medium mr-auto">Possible repeats</h3>
            <div className="flex items-center gap-2">
              <button
                className="tool"
                aria-label="Previous pair"
                disabled={index === 0}
                onClick={() => setIndex(index - 1)}
              >
                <ChevronLeft size={17} />
              </button>
              <span className="text-sm tabular-nums" aria-live="polite">
                Pair {index + 1} of {pairs.length}
              </span>
              <button
                className="tool"
                aria-label="Next pair"
                disabled={index + 1 === pairs.length}
                onClick={() => setIndex(index + 1)}
              >
                <ChevronRight size={17} />
              </button>
            </div>
          </>
        )}
        {open && !pairs && !error && <span role="status">Comparing shortlisted photos…</span>}
        {open && error && <p role="alert" className="text-amber-200 text-sm">{error}</p>}
        {open && pairs?.length === 0 && (
          <span role="status" className="text-sm text-gray-300">
            No pairs flagged. Some repeats may be missed.
          </span>
        )}
      </div>
      {open && pair && (
        <>
          <div className="grid grid-cols-2 gap-3 mt-3">
            {pair.map((rank, side) => {
              const photo = picks[rank];
              const checked = selected.has(photo.image_id);
              return (
                <div key={photo.image_id} className="min-w-0">
                  <button
                    className="relative w-full h-[clamp(128px,32vh,360px)] overflow-hidden rounded-lg group"
                    aria-label={`Inspect rank ${rank + 1} · ${photo.filename}`}
                    onClick={() => inspect({ photos: pair.map((i) => picks[i]), initial: side })}
                  >
                    <ReviewImage base={base} photo={photo} fit />
                    <span className="absolute left-2 top-2 bg-gray-900/90 px-2 py-1 text-xs rounded">
                      Rank {rank + 1}
                    </span>
                    <Maximize2
                      size={30}
                      className="absolute right-2 top-2 bg-gray-900/90 p-2 rounded group-hover:text-violet-300"
                    />
                  </button>
                  <div className="flex items-center gap-2 justify-between mt-1">
                    <span className="text-xs truncate" title={photo.relative_path}>{photo.filename}</span>
                    <button
                      className={`control ${checked ? 'primary' : ''}`}
                      aria-label={`Keep rank ${rank + 1} · ${photo.filename}`}
                      aria-pressed={checked}
                      onClick={() => toggle(photo.image_id)}
                    >
                      {checked ? <Check size={15} /> : <Minus size={15} />}
                      {checked ? 'Selected' : 'Not selected'}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
          <p className="mt-2 text-xs text-gray-400">
            Click a photo to inspect it. Keep either or both for export. The ranking and review count stay the same.
          </p>
        </>
      )}
    </section>
  );
}
