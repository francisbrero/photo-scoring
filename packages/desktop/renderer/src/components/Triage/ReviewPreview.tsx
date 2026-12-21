import { useEffect, useRef, useState } from 'react';
import { Check, ChevronLeft, ChevronRight, ExternalLink, ImageOff, X } from 'lucide-react';
import type { LibraryComparison } from '../../libraryScores';
import {
  previewUrl,
  type KeeperReport,
  type TriagePhoto,
  type TriageResults,
} from '../../services/sidecar';
import { PhotoDetail, ZoomButton } from './PhotoDetail';
import { center, photoPoint, type Point } from './photoPoint';

export function ReviewImage({
  base,
  photo,
  large = false,
  fit = false,
  onPreview,
  inspect,
}: {
  base: string;
  photo: TriagePhoto;
  large?: boolean;
  fit?: boolean;
  onPreview?: (ready: boolean) => void;
  inspect?: (point: Point) => void;
}) {
  const [failed, setFailed] = useState(false);
  const size = large || fit ? 'h-full' : 'aspect-[4/3] max-h-[44vh]';
  return (
    <div className={`w-full ${size} bg-gray-950 flex items-center justify-center`}>
      {failed ? (
        <span className="text-gray-400 text-xs flex items-center gap-2 p-3">
          <ImageOff size={16} /> Preview unavailable. Check the original.
        </span>
      ) : (
        base && (
          <img
            src={previewUrl(base, photo, large ? 2400 : 640, true)}
            alt={large ? photo.filename : ''}
            draggable={false}
            loading={large ? 'eager' : 'lazy'}
            decoding="async"
            className={`w-full h-full object-contain ${inspect ? 'cursor-zoom-in' : ''}`}
            onClick={inspect ? (event) => inspect(photoPoint(event)) : undefined}
            onLoad={() => onPreview?.(true)}
            onError={() => {
              setFailed(true);
              onPreview?.(false);
            }}
          />
        )
      )}
    </div>
  );
}

export function KeeperPosition({
  report,
  photo,
}: {
  report: KeeperReport | null;
  photo: TriagePhoto;
}) {
  if (!report || !Object.hasOwn(report.keeper_ranks, photo.image_id)) return null;
  const rank = report.keeper_ranks[photo.image_id];
  const found = rank != null && rank <= report.reviewed;
  return (
    <span
      className={`inline-block shrink-0 rounded px-2 py-1 text-xs font-medium tabular-nums shadow-sm ${found ? 'bg-emerald-950 text-emerald-200' : 'bg-gray-900 text-amber-200'}`}
    >
      {found ? 'Matched' : 'Missed'} · {rank == null ? 'Unscored' : `Rank ${rank}`}
    </span>
  );
}

export type RankDifference =
  | { foundBy: string; missedBy: string; cutoff: { label: string; size: number } }
  | 'missed-by-all'
  | 'grouping';

export interface PreviewSelection {
  photos: TriagePhoto[];
  initial: number;
  difference?: RankDifference;
  library?: LibraryComparison;
}

interface Props extends PreviewSelection {
  base: string;
  report: KeeperReport | null;
  keeperRanks: TriageResults['saved_keeper_ranks'];
  reviewCount: number;
  onInspect: (photo: TriagePhoto) => Promise<boolean>;
  countError: string;
  selected: ReadonlySet<string>;
  toggle: (id: string) => void;
  close: () => void;
}

// Only request the frame in view. Comparing two rankings can reveal new keepers.
export function ReviewPreview({
  base,
  photos,
  initial,
  difference,
  library,
  reviewCount,
  onInspect,
  countError,
  selected,
  toggle,
  close,
  report,
  keeperRanks,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [index, setIndex] = useState(initial);
  const [detail, setDetail] = useState<Point | null>(null);
  const [comparing, setComparing] = useState(!!difference && difference !== 'grouping');
  const zoom = () => setDetail(detail ? null : center);
  const photo = photos[index];
  const checked = selected.has(photo.image_id);
  const position = library?.positions.get(photo.image_id);
  const similar = library?.similarTo.get(photo.image_id);
  const budget = library ? Math.floor((library.total * 3) / 10) : 0;
  const previousRank =
    report?.grouping?.gained[photo.image_id] ?? report?.grouping?.lost[photo.image_id];
  const ranks = Object.entries(keeperRanks[photo.image_id] ?? {}).sort((a, b) => a[1] - b[1]);
  const cutoff =
    typeof difference === 'object'
      ? difference.cutoff
      : { label: '30%', size: report?.budget ?? 0 };

  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);

  useEffect(() => {
    // Closing a crop removes its button. Moving to the end of the list
    // disables an arrow. Keep keyboard navigation in the open preview.
    const node = dialog.current!;
    if (!node.contains(document.activeElement) || document.activeElement?.matches(':disabled')) {
      node.focus({ preventScroll: true });
    }
  }, [index, detail]);

  async function move(delta: number) {
    const next = index + delta;
    if (!photos[next]) return;
    if ((difference || library) && !(await onInspect(photos[next]))) return;
    setIndex(next);
  }

  return (
    <dialog
      ref={dialog}
      aria-label="Inspect photo"
      onCancel={(event) => {
        event.preventDefault();
        event.stopPropagation();
        if (detail) setDetail(null);
        else close();
      }}
      onKeyDown={(event) => {
        if (event.altKey || event.metaKey || event.ctrlKey) return;
        if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
          event.preventDefault();
          move(event.key === 'ArrowLeft' ? -1 : 1);
        } else if (event.key.toLowerCase() === 'z') {
          event.preventDefault();
          if (!event.repeat) zoom();
        } else if (event.key === ' ') {
          event.preventDefault();
          if (!event.repeat) toggle(photo.image_id);
        }
      }}
      className="m-auto w-[94vw] h-[94vh] bg-gray-950 text-white rounded-xl border border-gray-700 backdrop:bg-black/80"
    >
      <div className="h-full flex flex-col">
        {countError && (
          <p role="alert" className="bg-gray-900 p-2 text-sm text-amber-200">
            {countError}
          </p>
        )}
        <header className="flex items-center px-5 py-3 gap-3 bg-gray-800">
          <span className="text-sm font-semibold truncate mr-auto" title={photo.filename}>
            {photo.filename}
          </span>
          {!difference && <KeeperPosition report={report} photo={photo} />}
          {ranks.length > 0 && (
            <button
              type="button"
              aria-expanded={comparing}
              className="shrink-0 text-sm text-violet-300 hover:underline"
              onClick={() => setComparing(!comparing)}
            >
              {comparing ? 'Hide ranks' : 'Compare ranks'}
            </button>
          )}
          <span
            className="shrink-0 whitespace-nowrap text-gray-300 tabular-nums"
            aria-live="polite"
          >
            {index + 1} of {photos.length}
          </span>
          <ZoomButton active={!!detail} toggle={zoom} />
          <button
            className="tool"
            title="Show original in folder"
            onClick={() => window.electron.shell.showItemInFolder(photo.file_path)}
          >
            <ExternalLink size={17} />
          </button>
          <button
            className="tool"
            aria-label="Close preview"
            title="Close preview (Esc)"
            onClick={close}
          >
            <X size={20} />
          </button>
        </header>
        {library && (
          <div className="bg-gray-900 flex flex-wrap items-center justify-between gap-2 px-5 py-2 text-sm text-gray-200">
            <div aria-live="polite" className="min-w-0">
              <p>
                <strong>Library #{library.ranks.get(photo.image_id)}</strong> · Score{' '}
                {library.scores[photo.image_id].toFixed(1)} ·{' '}
                {position ? `Triage #${position}` : 'Unscored in Triage'} · Cutoff #{library.count}
              </p>
              {similar && (
                <p className="text-violet-300 break-words">
                  Similar to pick #{similar.rank} · {similar.filename}
                </p>
              )}
            </div>
            <p role="status" className={reviewCount >= budget ? 'text-amber-200' : ''}>
              {reviewCount} of {library.total} shown
              {reviewCount === budget && ' · At the 30% review limit'}
              {reviewCount > budget && ' · Over 30% budget'}
            </p>
          </div>
        )}
        {difference && report && (
          <div className="bg-gray-900 flex flex-wrap items-center justify-between gap-2 px-5 py-2 text-sm text-gray-200">
            {difference === 'missed-by-all' ? (
              <p>Every complete ranking missed this keeper at 30%.</p>
            ) : difference === 'grouping' ? (
              <p>
                Burst grouping moved this keeper from rank <strong>{previousRank}</strong> to{' '}
                <strong>{report.keeper_ranks[photo.image_id]}</strong>. The cutoff was rank{' '}
                {report.reviewed}.
              </p>
            ) : (
              <p>
                At {cutoff.label}, <strong>{difference.foundBy}</strong> found this keeper.{' '}
                <strong>{difference.missedBy}</strong> missed it.
              </p>
            )}
            <p role="status" className={reviewCount > report.budget ? 'text-amber-200' : ''}>
              {reviewCount} of {report.total_input} shown
              {reviewCount > report.budget && ' · Over 30% budget'}
            </p>
          </div>
        )}
        <div className="relative min-h-0 flex-1">
          <ReviewImage
            key={base + photo.image_id}
            base={base}
            photo={photo}
            large
            inspect={setDetail}
          />
          {detail && (
            <PhotoDetail
              key={`detail-${photo.image_id}`}
              base={base}
              photo={photo}
              point={detail}
              close={() => setDetail(null)}
            />
          )}
        </div>
        {comparing && report && ranks.length > 0 && (
          <section aria-label="Ranks for this keeper" className="bg-gray-900 px-5 py-3 text-sm">
            <p className="mb-2 text-gray-300" aria-live="polite">
              Found by {ranks.filter(([, rank]) => rank <= cutoff.size).length} of {ranks.length} at{' '}
              {cutoff.label} · {cutoff.size} {cutoff.size === 1 ? 'photo' : 'photos'} per ranking
            </p>
            <ol className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-x-5 gap-y-1">
              {ranks.map(([method, rank]) => (
                <li
                  key={method}
                  className={`flex items-center justify-between gap-2 rounded px-2 py-1 text-xs ${
                    rank <= cutoff.size
                      ? 'bg-emerald-950 text-emerald-200'
                      : 'bg-gray-800 text-gray-300'
                  }`}
                >
                  {method}
                  <span className="inline-flex items-center gap-1 shrink-0 tabular-nums">
                    {rank <= cutoff.size && <Check size={14} aria-label="Included" />}
                    Rank {rank}
                  </span>
                </li>
              ))}
            </ol>
          </section>
        )}
        <footer className="flex items-center justify-center gap-5 py-3 bg-gray-800">
          <button
            className="tool"
            aria-label="Previous photo"
            disabled={index === 0}
            onClick={() => move(-1)}
          >
            <ChevronLeft size={22} />
          </button>
          <button
            className={`control min-w-44 justify-center ${checked ? 'primary' : ''}`}
            aria-pressed={checked}
            onClick={() => toggle(photo.image_id)}
          >
            {checked && <Check size={16} />}
            {checked ? 'Selected' : 'Select'} · Space
          </button>
          <button
            className="tool"
            aria-label="Next photo"
            disabled={index === photos.length - 1}
            onClick={() => move(1)}
          >
            <ChevronRight size={22} />
          </button>
        </footer>
      </div>
    </dialog>
  );
}
