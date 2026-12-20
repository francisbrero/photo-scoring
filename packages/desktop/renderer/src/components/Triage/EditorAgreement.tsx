import type { KeeperReport } from '../../services/sidecar';
import { percent } from './target';

interface Props {
  reports: (KeeperReport | null)[];
}

// These counts compare two equal-length edits, then measure how many of the
// strongest picks survived the initial shortlist. Reviewing more never changes them.
export function EditorAgreement({ reports }: Props) {
  const size = reports[0]?.strongest?.count;
  const full = reports[0]?.keeper_count;
  if (!size || !full || size === full) return null;

  let opening = 0;
  let equal = 0;
  let included = 0;
  let hasOpening = true;
  let hasEqual = true;
  for (const report of reports) {
    if (report?.strongest?.count !== size || report.keeper_count !== full) return null;
    const group = report.strongest;
    if (group.same_size_hits == null) hasOpening = false;
    else opening += group.same_size_hits;
    if (report.same_size_hits == null) hasEqual = false;
    else equal += report.same_size_hits;
    included += group.in_shortlist;
  }
  const total = size * reports.length;
  const score = (matched: number, outOf: number) => (
    <>
      <strong className="text-gray-100">{matched}/{outOf}</strong>
      {reports.length > 1 && <span className="text-gray-400"> ({percent(matched / outOf)})</span>}
    </>
  );

  return (
    <div
      role="group"
      aria-label="Editor agreement"
      className="flex flex-wrap gap-x-5 gap-y-1 mt-2 text-sm text-gray-300 tabular-nums"
    >
      {hasOpening && (
        <span title="Exact matches between the app’s first choices and the editor’s strongest picks">
          {size === 1 ? 'First pick' : `Top ${size} overlap`} ·{' '}
          {score(opening, total)}
        </span>
      )}
      {hasEqual && (
        <span title="Exact matches if the app chose as many photos as the editor did">
          Top {full} overlap ·{' '}
          {score(equal, full * reports.length)}
        </span>
      )}
      <span title="How many of the editor’s strongest picks are in the initial shortlist">
        {size === 1 ? 'First pick' : `Strongest ${size}`} in shortlist ·{' '}
        {score(included, total)}
      </span>
    </div>
  );
}
