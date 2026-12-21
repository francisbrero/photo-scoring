import { useRef, type ReactNode } from 'react';
import type { TriageResults } from '../../services/sidecar';
import { EditorAgreement, TravelAgreement } from './EditorAgreement';
import { folderLabel, keeperVerdict, percent, previewState } from './target';

interface Props {
  results: TriageResults;
  current: number;
  open: (index: number) => void;
  seen: ReadonlySet<string>;
  loaded: ReadonlySet<number>;
  failed: ReadonlySet<number>;
  actions: ReactNode;
}

export function FolderReview({ results, current, open, seen, loaded, failed, actions }: Props) {
  const { folders, primary_ranking: testing, exploratory } = results;
  const list = useRef<HTMLDivElement>(null);
  if (!folders?.length) return null;
  const initial = new Set(results.selected_photos.map((p) => p.image_id));
  const rows = folders.map(({ name, image_ids, keeper_report: report }, index) => {
    const included = image_ids.filter((id) => initial.has(id)).length;
    const spent = included + image_ids.filter((id) => seen.has(id)).length;
    const over = 10 * spent > 3 * image_ids.length;
    const previews = previewState(included, loaded.has(index), failed.has(index));
    return { name, total: image_ids.length, report, spent, over, previews };
  });
  const first = rows[0].report;
  // Keep the per-folder verdicts separate, especially when labels are missing.
  const comparable =
    rows.length > 1 &&
    !!first?.keeper_count &&
    rows.every(
      ({ total, report }) => total === rows[0].total && report?.keeper_count === first.keeper_count,
    );
  const hits = rows.reduce((sum, { report }) => sum + (report?.hits ?? 0), 0);
  const keepers = (first?.keeper_count ?? 0) * rows.length;
  const within = rows.filter(({ report, over }) => report?.passed && !over).length;
  const ready = rows.filter(({ previews }) => previews === 'ready').length;
  const gaps = rows.flatMap(({ report }, i) =>
    report && report.hits < report.needed_hits ? [i] : [],
  );
  const next = gaps.find((i) => i > current) ?? gaps[0];
  const sharedMisses = rows.flatMap(({ report }, i) => {
    const edits = report?.other_edits;
    return edits && edits.unanimous_hits < edits.unanimous_ids.length ? [i] : [];
  });
  const nextShared = sharedMisses.find((i) => i > current) ?? sharedMisses[0];
  function jump(index: number) {
    open(index);
    list.current?.children[index]?.scrollIntoView({ block: 'nearest' });
  }
  return (
    <section aria-label="Folder results" className="mb-5">
      <div className="flex items-center justify-between gap-3 mb-2">
        <h3 className="font-medium">Review by folder</h3>
        {actions}
      </div>
      {comparable && (
        <div
          role="group"
          aria-label="All folders"
          className="flex items-center justify-between flex-wrap gap-2 mb-3 text-sm tabular-nums"
        >
          <div>
            <p className="font-medium">
              {exploratory && 'Exploratory · '}
              {within} of {rows.length} folders reached 90% recall within budget
            </p>
            <p className="text-gray-300 mt-1 text-xs">
              Initial matches · {hits} of {keepers} ({percent(hits / keepers)} overall)
              {' · '}Previews loaded in {ready} of {rows.length} folders
            </p>
            <EditorAgreement reports={rows.map(({ report }) => report)} />
            <TravelAgreement reports={rows.map(({ report }) => report)} />
          </div>
          <div className="flex flex-wrap items-start gap-x-5 gap-y-2">
            {next != null && next !== current && (
              <button
                type="button"
                className="text-violet-300 hover:underline"
                onClick={() => jump(next)}
              >
                Next folder below 90%
              </button>
            )}
            {nextShared != null && nextShared !== current && (
              <button
                type="button"
                className="text-violet-300 hover:underline"
                onClick={() => jump(nextShared)}
              >
                Next trip with a missed unanimous pick
              </button>
            )}
          </div>
        </div>
      )}
      <div
        ref={list}
        className={`${first?.other_edits ? 'max-h-36 [@media(max-height:700px)]:max-h-28' : 'max-h-48'} overflow-y-auto rounded-lg border border-gray-700 divide-y divide-gray-700 bg-gray-900`}
      >
        {rows.map(({ name, total, report, spent, over, previews }, index) => {
          const status = report
            ? keeperVerdict(report, spent, previews, exploratory)
            : testing
              ? 'No keepers · unmeasured'
              : over
                ? 'Over 30% budget'
                : {
                    failed: 'Previews unavailable',
                    empty: 'Empty shortlist',
                    pending: 'Check previews',
                    ready: 'Previews loaded',
                  }[previews];
          return (
            <button
              type="button"
              key={name}
              aria-pressed={current === index}
              onClick={() => open(index)}
              className={`grid w-full grid-cols-[minmax(0,1fr)_auto_auto] items-center gap-x-4 px-3 py-2 text-left text-xs hover:bg-gray-700 ${current === index ? 'bg-violet-400/15 text-violet-200' : 'text-gray-300'}`}
            >
              <span className="break-all font-medium text-sm">
                {folderLabel(name)}
                {sharedMisses.includes(index) && (
                  <span className="ml-3 text-xs text-amber-200">Missed a unanimous pick</span>
                )}
              </span>
              <span className="tabular-nums text-right">
                {report && (
                  <span className="block">
                    {report.hits} of {report.keeper_count}{' '}
                    {report.keeper_count === 1 ? 'keeper' : 'keepers'}
                  </span>
                )}
                <span className={over ? 'text-amber-200' : 'text-gray-400'}>
                  {spent} of {total} to review
                </span>
              </span>
              <span
                className={`w-36 text-right ${status === 'Target met' ? 'text-emerald-300' : ''}`}
              >
                {status}
              </span>
            </button>
          );
        })}
      </div>
      <p className="mt-2 text-xs text-gray-400">
        Extra photos count in their own folder. Copy includes checked photos from all folders.
      </p>
    </section>
  );
}
