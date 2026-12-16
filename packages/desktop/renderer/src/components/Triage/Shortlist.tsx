import { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown, ChevronUp, ExternalLink, Layers } from 'lucide-react';
import {
  getBaseUrl,
  previewUrl,
  type TriagePhoto,
  type TriageResults,
} from '../../services/sidecar';
import type { ImageRecord } from '../../types/photo';

interface Props {
  results: TriageResults;
  selected: ReadonlySet<string>;
  toggle: (id: string) => void;
}

const percent = (n: number) => (n * 100).toFixed(1).replace(/\.0$/, '') + '%';

export function Shortlist({ results, selected, toggle }: Props) {
  const { alternatives, missed_keepers: missed, keeper_report: report } = results;
  const [base, setBase] = useState('');
  const [expanded, setExpanded] = useState('');
  const [seen, setSeen] = useState<Set<string>>(new Set());
  const [previewError, setPreviewError] = useState(false);
  const extraPanel = useRef<HTMLElement>(null);
  const reviewCount = results.final_selected + seen.size;
  const extra = expanded === 'missed' ? missed : (alternatives[expanded] ?? []);
  const winner = results.selected_photos.find((p) => p.image_id === expanded);

  useEffect(() => {
    void getBaseUrl()
      .then(setBase)
      .catch(() => setPreviewError(true));
  }, []);

  useEffect(() => {
    if (expanded) extraPanel.current?.focus();
  }, [expanded]);

  function reveal(id: string, photos: ImageRecord[]) {
    setExpanded((previous) => (previous === id ? '' : id));
    setSeen((existing) => new Set([...existing, ...photos.map((p) => p.image_id)]));
  }

  function card(photo: TriagePhoto | ImageRecord, src: string | undefined, initial = false) {
    const checked = selected.has(photo.image_id);
    const siblings = initial && alternatives[photo.image_id];
    return (
      <div key={photo.image_id} className="group relative min-w-0">
        <button
          className={`relative overflow-hidden w-full rounded-lg border-2 ${checked ? 'border-violet-300' : 'border-transparent hover:border-gray-400'}`}
          aria-pressed={checked}
          aria-label={photo.filename}
          onClick={() => toggle(photo.image_id)}
        >
          {src ? (
            <img
              src={src}
              alt=""
              className="w-full bg-gray-950 aspect-[4/3] object-contain max-h-[44vh]"
            />
          ) : (
            <div className="aspect-[4/3] bg-gray-950 grid place-items-center text-xs text-gray-400">
              Preview unavailable
            </div>
          )}
          {checked && (
            <Check
              size={21}
              className="p-1 bg-violet-300 rounded-full text-gray-950 absolute right-2 top-2"
            />
          )}
          <div className="p-2 bg-gray-900 flex items-center justify-between gap-2">
            <span className="truncate text-xs">{photo.filename}</span>
            {'rating' in photo && photo.rating != null && (
              <span className="text-violet-300 font-semibold tabular-nums">
                {photo.rating.toFixed(1)}
              </span>
            )}
          </div>
        </button>
        <button
          className="absolute left-2 top-2 tool bg-gray-900/90 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
          title="Reveal in Finder"
          onClick={() => window.electron.shell.showItemInFolder(photo.file_path)}
        >
          <ExternalLink size={15} />
        </button>
        {siblings && (
          <button
            className="mt-1 inline-flex items-center gap-1 text-xs text-violet-300 hover:underline"
            aria-expanded={expanded === photo.image_id}
            onClick={() => reveal(photo.image_id, siblings)}
          >
            <Layers size={14} /> {siblings.length} similar{' '}
            {siblings.length === 1 ? 'frame' : 'frames'}
          </button>
        )}
      </div>
    );
  }

  return (
    <>
      {report && (
        <section
          aria-label="Keeper test"
          className="rounded-xl border border-gray-700 bg-gray-900 mb-5 p-4"
        >
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-xs text-gray-400 mb-1">Initial shortlist · Keeper test</p>
              <h3 className="text-lg font-semibold">
                {report.hits} of {report.keeper_count}{' '}
                {report.keeper_count === 1 ? 'keeper' : 'keepers'} found · {percent(report.recall)}
              </h3>
            </div>
            <span className={report.passed ? 'text-emerald-300' : 'text-amber-200'}>
              {!report.feasible
                ? 'Too many keepers for this budget'
                : report.reviewed > report.budget
                  ? 'Over 30% budget'
                  : report.passed
                    ? 'Target met'
                    : 'Below 90% recall'}
            </span>
          </div>
          <div className="flex items-center flex-wrap gap-x-5 gap-y-2 text-sm text-gray-300 mt-2">
            <span>{percent(report.review_fraction)} to review</span>
            <span>{percent(report.precision)} of picks were keepers</span>
            <span>
              {report.min_review_for_90 == null
                ? 'Some keepers could not be scored'
                : `${report.min_review_for_90} ${report.min_review_for_90 === 1 ? 'photo' : 'photos'} needed for 90% recall`}
            </span>
            {missed.length > 0 && (
              <button
                className="inline-flex items-center gap-1 text-violet-300 hover:underline"
                onClick={() => reveal('missed', missed)}
                aria-expanded={expanded === 'missed'}
              >
                {expanded === 'missed' ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                {expanded === 'missed' ? 'Hide' : 'See'} {missed.length} missed{' '}
                {missed.length === 1 ? 'keeper' : 'keepers'}
              </button>
            )}
          </div>
        </section>
      )}
      {seen.size > 0 && (
        <p role="status" className="mb-3 text-xs text-gray-300">
          Including extra frames opened · {reviewCount} of {results.total_input} (
          {percent(reviewCount / results.total_input)}) shown
          {reviewCount * 10 > results.total_input * 3 && ' · Over 30% budget'}
        </p>
      )}
      {expanded && (
        <section
          ref={extraPanel}
          tabIndex={-1}
          aria-label="Extra photos"
          className="mb-4 rounded-xl border border-gray-700 p-3 bg-gray-900"
        >
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-medium">{winner ? 'Compare similar frames' : 'Missed keepers'}</h3>
            <button className="control" onClick={() => setExpanded('')}>
              Close comparison
            </button>
          </div>
          {previewError && <p role="alert">Could not load additional previews.</p>}
          <div className="grid gap-3 grid-cols-[repeat(auto-fit,minmax(210px,1fr))]">
            {winner && card(winner, base ? previewUrl(base, winner, 780) : undefined)}
            {extra.map((photo) => card(photo, base ? previewUrl(base, photo, 780) : undefined))}
          </div>
        </section>
      )}
      <div
        className={`grid gap-3 grid-cols-[repeat(auto-fit,minmax(178px,1fr))] ${results.final_selected === 1 ? 'max-w-[460px] mx-auto' : ''}`}
      >
        {results.selected_photos.map((photo) =>
          card(
            photo,
            photo.thumbnail ? 'data:image/jpeg;base64,' + photo.thumbnail : undefined,
            true,
          ),
        )}
      </div>
    </>
  );
}
