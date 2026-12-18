import type { ReactNode } from 'react';
import type { TriageResults } from '../../services/sidecar';
import { folderLabel, keeperVerdict, previewState } from './target';

interface Props {
  results: TriageResults;
  current: number;
  open: (index: number) => void;
  seen: ReadonlySet<string>;
  loaded: ReadonlySet<number>;
  failed: ReadonlySet<number>;
  keeperCopy: ReactNode;
}

export function FolderReview({ results, current, open, seen, loaded, failed, keeperCopy }: Props) {
  const { folders, primary_ranking: testing, exploratory } = results;
  if (!folders?.length) return null;
  const initial = new Set(results.selected_photos.map((p) => p.image_id));
  return (
    <section aria-label="Folder results" className="mb-5">
      <div className="flex items-center justify-between gap-3 mb-2">
        <h3 className="font-medium">Review by folder</h3>
        {keeperCopy}
      </div>
      <div className="max-h-48 overflow-y-auto rounded-lg border border-gray-700 divide-y divide-gray-700 bg-gray-900">
        {folders.map(({ name, image_ids, keeper_report: report }, index) => {
          const included = image_ids.filter((id) => initial.has(id)).length;
          const spent = included + image_ids.filter((id) => seen.has(id)).length;
          const over = 10 * spent > 3 * image_ids.length;
          const previews = previewState(included, loaded.has(index), failed.has(index));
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
              <span className="break-all font-medium text-sm">{folderLabel(name)}</span>
              <span className="tabular-nums text-right">
                {report && (
                  <span className="block">
                    {report.hits} of {report.keeper_count}{' '}
                    {report.keeper_count === 1 ? 'keeper' : 'keepers'}
                  </span>
                )}
                <span className={over ? 'text-amber-200' : 'text-gray-400'}>
                  {spent} of {image_ids.length} to review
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
