import { useEffect, useRef, useState } from 'react';
import { Check, ChevronLeft, ChevronRight, Eye, GalleryHorizontal, X } from 'lucide-react';
import type { KeeperReport, TriagePhoto, TriageResults } from '../../services/sidecar';
import { ReviewImage, type PreviewSelection } from './ReviewPreview';
import { folderLabel } from './target';

interface Props {
  results: TriageResults;
  report: KeeperReport;
  folder?: string;
  base: string;
  seen: ReadonlySet<string>;
  countExtras: (photos: TriagePhoto[]) => Promise<boolean>;
  counting: boolean;
  countError: string;
  inspect: (selection: PreviewSelection) => void;
}

const pageSize = 5;

export function CompareEdits(props: Props) {
  const { results, report } = props;
  const [open, setOpen] = useState(false);
  const sizes: number[] = [];
  if (
    report.strongest?.same_size_hits != null &&
    report.strongest.count < report.keeper_count &&
    results.strongest_ids?.length
  ) {
    sizes.push(report.strongest.count);
  }
  if (report.same_size_hits != null && report.keeper_count) sizes.push(report.keeper_count);
  if (!sizes.length) return null;
  return (
    <>
      <button
        type="button"
        className="mt-2 inline-flex items-center gap-1.5 text-sm text-violet-300 hover:underline"
        onClick={() => setOpen(true)}
      >
        <GalleryHorizontal size={15} /> Compare edits
      </button>
      {open && <EditDialog {...props} sizes={sizes} close={() => setOpen(false)} />}
    </>
  );
}

function EditDialog({
  results, report, folder, base, seen, countExtras, counting, countError, inspect, sizes, close,
}: Props & { sizes: number[]; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [size, setSize] = useState(sizes[0]);
  const [differences, setDifferences] = useState(false);
  const [page, setPage] = useState(0);
  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);

  // The reference is a set. Show both rows in the original app order regardless
  // of reference filenames, checkbox changes or photos revealed since triage.
  const ranked = [...results.selected_photos, ...results.remaining_photos];
  const rank = new Map(ranked.map((photo, i) => [photo.image_id, i + 1]));
  const top = ranked.slice(0, size);
  const strongest = size < report.keeper_count;
  const reference = new Set(strongest ? results.strongest_ids : Object.keys(report.keeper_ranks));
  const picks = [...ranked, ...results.unscored_photos].filter(p => reference.has(p.image_id));
  const shared = new Set(top.filter(p => reference.has(p.image_id)).map(p => p.image_id));
  const match = strongest ? report.strongest?.same_size_hits : report.same_size_hits;
  const complete = picks.length === size && top.length === size && shared.size === match;
  const total = differences ? size - shared.size : size;
  const start = page * pageSize;
  const shown = report.reviewed + seen.size;
  const visible = (p: TriagePhoto) =>
    (rank.get(p.image_id) ?? Infinity) <= report.reviewed || seen.has(p.image_id);
  function onPage(list: TriagePhoto[]) {
    const frames = differences ? list.filter(p => !shared.has(p.image_id)) : list;
    return frames.slice(start, start + pageSize);
  }
  const appPage = onPage(top);
  const referencePage = onPage(picks);
  // Both edits can contain the same unrevealed frame when the original
  // shortlist is shorter than the reference. Count that photo only once.
  const hidden = [...new Set([...appPage, ...referencePage])].filter(p => !visible(p));
  const exceeds = complete && shown <= report.budget && shown + hidden.length > report.budget;

  function row(title: string, batch: TriagePhoto[]) {
    const previews = batch.filter(visible);
    return (
      <section aria-label={title} className="mt-3 [@media(min-height:800px)]:mt-5">
        <h3 className="text-sm font-semibold mb-1 [@media(min-height:800px)]:mb-2">{title}</h3>
        <div
          className="grid gap-2.5"
          style={{ gridTemplateColumns: `repeat(${Math.min(total, pageSize)}, minmax(0, 1fr))` }}
        >
          {batch.map(photo => {
            const id = photo.image_id;
            const canView = visible(photo);
            const position = rank.get(id);
            const label = position ? `Rank ${position}` : 'Unscored';
            const matched = shared.has(id);
            const unanimous = report.other_edits?.unanimous_ids.includes(id);
            return (
              <button
                key={id}
                type="button"
                aria-label={(canView ? `Inspect ${photo.filename}, ${label}` : `Reveal ${label}, one extra review`)
                  + (unanimous ? ', picked in all three AI edits' : '')}
                className="flex flex-col min-w-0 w-full max-w-[330px] rounded-lg border border-gray-700 bg-gray-800 overflow-hidden text-left hover:border-violet-400 focus-visible:ring-2 focus-visible:ring-violet-400 [&>:first-child]:max-h-[clamp(84px,calc(46vh-184px),240px)]"
                disabled={!canView && counting}
                onClick={() => {
                  if (!canView) {
                    void countExtras([photo]);
                    return;
                  }
                  inspect({ photos: previews, initial: previews.indexOf(photo) });
                }}
              >
                {canView ? (
                  <ReviewImage base={base} key={base} photo={photo} />
                ) : (
                  <span className="flex flex-col items-center justify-center w-full aspect-[4/3] max-h-[44vh] bg-gray-950/60 gap-1 text-center text-xs text-gray-400">
                    <Eye size={18} />
                    <span className="text-violet-300">Reveal photo</span>
                    <span>+1 review</span>
                  </span>
                )}
                <span className="block w-full px-2 py-1.5 text-xs">
                  <span className="flex items-center justify-between gap-1 flex-wrap tabular-nums">
                    {label}
                    {matched && (
                      <span className="flex gap-0.5 items-center text-violet-300">
                        <Check size={13} /> Shared
                      </span>
                    )}
                  </span>
                  <span className="mt-1 flex items-center justify-between gap-1 text-gray-400">
                    <span className="truncate">{canView ? photo.filename : 'Outside shortlist'}</span>
                    {unanimous && (
                      <span className="shrink-0 text-emerald-300 font-semibold" title="All three AI edits included this photo">
                        3/3
                      </span>
                    )}
                  </span>
                </span>
              </button>
            );
          })}
        </div>
      </section>
    );
  }

  return (
    <dialog
      ref={dialog}
      aria-label="Compare edits"
      onCancel={event => {
        event.preventDefault();
        event.stopPropagation();
        close();
      }}
      className="m-auto w-[94vw] max-w-[1160px] max-h-[94vh] bg-gray-900 rounded-2xl text-gray-100 border border-gray-700 backdrop:bg-black/80"
    >
      <div className="max-h-[93vh] flex flex-col">
        <header className="flex items-center justify-between gap-4 border-b border-gray-700 px-5 py-2">
          <h2 className="font-semibold text-lg truncate">
            Compare edits {folder && <span className="font-normal text-gray-400">· {folderLabel(folder)}</span>}
          </h2>
          <button type="button" className="tool" aria-label="Close comparison" onClick={close}>
            <X size={20} />
          </button>
        </header>
        <div className="min-h-0 overflow-y-auto px-4 py-3 [@media(min-height:800px)]:p-5">
          <div className="flex items-center flex-wrap gap-3 text-sm">
            <div className="flex gap-1 p-1 bg-gray-950 rounded-lg">
              {sizes.map(n => (
                <button
                  key={n}
                  type="button"
                  className={`px-3 py-1 rounded-md ${n === size ? 'bg-violet-300 text-gray-950' : 'text-gray-300 hover:bg-gray-800'}`}
                  aria-pressed={n === size}
                  onClick={() => {
                    setSize(n);
                    setDifferences(false);
                    setPage(0);
                  }}
                >
                  {n === 1 ? 'First pick' : `Top ${n}`}
                </button>
              ))}
            </div>
            {complete && (
              <>
                <strong className="tabular-nums text-violet-300 mr-auto" role="status">
                  {shared.size} of {size} in both edits
                </strong>
                {hidden.length > 1 && (
                  <button
                    type="button"
                    className="inline-flex items-center gap-1.5 text-violet-300 hover:underline disabled:opacity-50"
                    disabled={counting}
                    onClick={() => void countExtras(hidden)}
                  >
                    <Eye size={16} /> Reveal page · +{hidden.length} reviews
                  </button>
                )}
                <label className="flex items-center gap-2 text-gray-300">
                  <input
                    type="checkbox"
                    checked={differences}
                    disabled={size === shared.size}
                    onChange={event => {
                      setDifferences(event.target.checked);
                      setPage(0);
                    }}
                  />
                  Differences only
                </label>
              </>
            )}
          </div>
          {complete ? (
            <>
              <p className="text-sm text-gray-400 mt-2">
                {report.other_edits
                  ? 'Both rows follow the app’s ranking. 3/3 means all three editors picked that photo in their top ten.'
                  : 'Both rows follow the app’s ranking. Shared photos match exactly.'}
              </p>
              {row('Photo Scorer', appPage)}
              {row(report.other_edits
                ? (strongest ? 'First AI edit · strongest picks' : 'First AI edit')
                : (strongest ? 'Reference · strongest picks' : 'Reference picks'), referencePage)}
            </>
          ) : (
            <p role="alert" className="mt-4 text-amber-200">Could not verify the two edits for this folder.</p>
          )}
        </div>
        <footer className="flex items-center flex-wrap justify-between gap-3 px-5 py-2 border-t border-gray-700 text-sm">
          <div aria-live="polite">
            <p className={shown > report.budget ? 'text-amber-200' : 'text-gray-200'}>
              {shown} of {report.total_input} reviewed · 30% limit of {report.budget}
              {shown > report.budget && ' · Over budget'}
            </p>
            <p className="text-xs text-gray-400">
              {exceeds && (
                <span className="text-amber-200">
                  {shown === report.budget
                    ? 'Revealing another photo would exceed the budget. '
                    : 'Revealing this page would exceed the budget. '}
                </span>
              )}
              Extra reviews never change the initial matches.
            </p>
            {countError && <p role="alert" className="text-amber-200">{countError}</p>}
          </div>
          {complete && total > pageSize && (
            <nav aria-label="Edit pages" className="flex items-center gap-2">
              <button type="button" className="tool" aria-label="Previous picks" disabled={!page} onClick={() => setPage(page - 1)}>
                <ChevronLeft size={18} />
              </button>
              <span className="tabular-nums">{start + 1}–{Math.min(total, start + pageSize)} of {total}</span>
              <button type="button" className="tool" aria-label="Next picks" disabled={start + pageSize >= total} onClick={() => setPage(page + 1)}>
                <ChevronRight size={18} />
              </button>
            </nav>
          )}
        </footer>
      </div>
    </dialog>
  );
}
