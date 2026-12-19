import { useState } from 'react';
import { ChartNoAxesColumn, ChevronDown, ChevronUp, Download } from 'lucide-react';
import { csvText, downloadCsv } from '../../../../../shared/review';
import type { ComparisonRow, KeeperReport, TriageResults } from '../../services/sidecar';
import type { RankDifference } from './ReviewPreview';
import { SelectionReport, type ShortlistPreviews } from './SelectionReport';

interface Props {
  target: string;
  primary: string;
  rows: ComparisonRow[];
  keeperRanks: TriageResults['saved_keeper_ranks'];
  combined: TriageResults['combined_at_30'];
  inspect: (ids: string[], difference: RankDifference) => void;
  reviewCount: number;
  previews: ShortlistPreviews;
  report: KeeperReport;
  total: number;
  groupSimilar: boolean;
  testIssue: TriageResults['test_issue'];
}

export function SavedRankings({
  target,
  primary,
  rows,
  keeperRanks,
  combined,
  inspect,
  reviewCount,
  previews,
  report,
  total,
  groupSimilar,
  testIssue,
}: Props) {
  const [open, setOpen] = useState(false);
  const [baseline, setBaseline] = useState(primary);
  const reference = rows.find((row) => row.method === baseline) ?? rows[0];
  const keepers = Object.values(keeperRanks);
  // The actual shortlist can be a custom count, include a one-photo minimum,
  // or have fewer scored photos than requested. Keep the 30% limit fixed.
  const cutoffs = [5, 10, 20, 30].map((rate) => ({
    rate,
    label: `${rate}%`,
    size: Math.floor((total * rate) / 100),
  }));
  const initial = cutoffs.find((c) => c.label === target && c.size === report.reviewed) ?? {
    rate: 0,
    label: 'the initial cutoff',
    size: report.reviewed,
  };
  if (!initial.rate) cutoffs.unshift(initial);
  const [cutoffLabel, setCutoffLabel] = useState(initial.label);
  const cutoff = cutoffs.find((c) => c.label === cutoffLabel) ?? initial;

  function hits(method: string, size: number) {
    return keepers.filter((ranks) => ranks[method] <= size).length;
  }

  function inspectButton(count: number, foundBy: string, missedBy: string, sign: string) {
    if (!count) return <span className="text-gray-400">{sign}0</span>;
    const label = `Show ${count} ${count === 1 ? 'keeper' : 'keepers'} found by ${foundBy} and missed by ${missedBy} at ${cutoff.label}`;
    return (
      <button
        type="button"
        className="px-1 py-1 text-violet-300 underline underline-offset-2 hover:text-white"
        aria-label={label}
        title={label}
        onClick={() => {
          const ids = Object.keys(keeperRanks)
            .filter(
              (id) =>
                keeperRanks[id][foundBy] <= cutoff.size && keeperRanks[id][missedBy] > cutoff.size,
            )
            .sort((a, b) => keeperRanks[a][foundBy] - keeperRanks[b][foundBy]);
          inspect(ids, { foundBy, missedBy, cutoff });
        }}
      >
        {sign}
        {count}
      </button>
    );
  }

  function difference(row: ComparisonRow, found: number) {
    if (row === reference) return 'Reference';
    const referenceHits = hits(reference.method, cutoff.size);
    const shared = keepers.filter(
      (ranks) => ranks[row.method] <= cutoff.size && ranks[reference.method] <= cutoff.size,
    ).length;
    if (shared === found && shared === referenceHits) {
      return shared ? 'Same keepers' : 'Both missed all';
    }
    return (
      <>
        {inspectButton(found - shared, row.method, reference.method, '+')}
        {' / '}
        {inspectButton(referenceHits - shared, reference.method, row.method, '−')}
      </>
    );
  }

  function reportRows() {
    const counts = [
      total,
      report.keeper_count,
      Number(groupSimilar),
      // Like the CLI comparison, an export contains no primary method.
      // Flag changed or late choices separately from rerunning a new setup.
      Number(testIssue === 'reference'),
      Math.floor(total / 10),
      Math.floor(total / 5),
      report.budget,
    ];
    return [
      [
        'total_input',
        'keeper_count',
        'group_similar',
        'exploratory',
        'budget_at_10',
        'budget_at_20',
        'budget_at_30',
        'method',
        'hits_at_10',
        'hits_at_20',
        'hits_at_30',
        'min_review_for_90',
        'budget_at_5',
        'hits_at_5',
      ],
      ...rows.map((r) => [
        ...counts,
        r.method,
        r.hits_at_10,
        r.hits_at_20,
        r.hits_at_30,
        r.min_review_for_90,
        Math.floor(total / 20),
        hits(r.method, Math.floor(total / 20)),
      ]),
    ];
  }

  function summary() {
    const curves = rows.map(({ method }) =>
      Array.from({ length: 20 }, (_, i) => {
        const limit = Math.floor((total * (i + 1)) / 20);
        return keepers.filter((ranks) => ranks[method] <= limit).length;
      }),
    );
    return {
      primary,
      counts: csvText(reportRows()),
      curves,
      initial: {
        comparisonRate: cutoff.rate || 30,
        hits: report.hits,
        reviewed: report.reviewed,
        shown: reviewCount,
        previews,
        changed: testIssue === 'ranking',
      },
    };
  }

  return (
    <div className="mt-3 border-t border-gray-700 pt-3">
      <button
        className="inline-flex items-center gap-1.5 text-sm text-violet-300 hover:underline"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <ChartNoAxesColumn size={16} />
        {open ? 'Hide saved rankings' : 'Compare saved rankings'}
        {open ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
      </button>
      {open &&
        (rows.length === 0 ? (
          <p className="mt-2 text-xs text-gray-300">
            No ranking has a saved score for every photo. Review skipped photos before comparing.
          </p>
        ) : (
          <div className="mt-2">
            <div className="flex flex-wrap items-center gap-3 text-xs text-gray-300">
              <label className="inline-flex items-center gap-2">
                Review cutoff
                <select
                  className="rounded-md border border-gray-600 bg-gray-800 px-2 py-1 text-white"
                  value={cutoff.label}
                  onChange={(event) => setCutoffLabel(event.target.value)}
                >
                  {cutoffs.map((item) => (
                    <option key={item.label} value={item.label}>
                      {item.rate ? item.label : 'Shortlist'} · {item.size}{' '}
                      {item.size === 1 ? 'photo' : 'photos'}
                      {item === initial && item.rate ? ' (shortlist)' : ''}
                    </option>
                  ))}
                </select>
              </label>
              {rows.length > 1 && (
                <label className="inline-flex flex-wrap items-center gap-2">
                  Compared with
                  <select
                    aria-label={`Keepers gained and lost at ${cutoff.label} compared with`}
                    className="rounded-md border border-gray-600 bg-gray-800 px-2 py-1 text-white"
                    value={reference.method}
                    onChange={(event) => setBaseline(event.target.value)}
                  >
                    {rows.map(({ method }) => (
                      <option key={method}>{method}</option>
                    ))}
                  </select>
                </label>
              )}
            </div>
            <div className="overflow-x-auto">
              <table
                aria-label="Saved rankings"
                className="mt-2 w-full min-w-[490px] text-right text-xs tabular-nums text-gray-200"
              >
                <thead className="text-gray-400">
                  <tr>
                    <th scope="col" className="py-2 text-left font-medium">
                      Ranking
                    </th>
                    {cutoffs.map((item) => (
                      <th
                        key={item.label}
                        scope="col"
                        className={
                          item === cutoff ? 'font-semibold text-violet-200' : 'font-medium'
                        }
                        title={`Keepers found in ${item.size} of ${total} photos`}
                      >
                        {item.rate ? item.label : 'Shortlist'}
                      </th>
                    ))}
                    <th scope="col" className="font-medium">
                      Recall at {cutoff.size} {cutoff.size === 1 ? 'photo' : 'photos'}
                    </th>
                    {rows.length > 1 && (
                      <th scope="col" className="font-medium">
                        Gained / lost
                      </th>
                    )}
                    <th scope="col" className="font-medium">
                      Photos to 90%
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-800">
                  {rows.map((row) => {
                    const found = hits(row.method, cutoff.size);
                    const value =
                      ((100 * found) / report.keeper_count).toFixed(2).replace(/\.?0+$/, '') + '%';
                    return (
                      <tr key={row.method}>
                        <th scope="row" className="py-2 text-left font-medium">
                          {row.method}
                        </th>
                        {cutoffs.map((item) => (
                          <td
                            key={item.label}
                            className={item === cutoff ? 'font-semibold text-violet-200' : ''}
                          >
                            {item === cutoff ? found : hits(row.method, item.size)}
                          </td>
                        ))}
                        <td>
                          <div className="flex items-center justify-end gap-2">
                            <span className="h-1 w-16 overflow-hidden rounded-full bg-gray-700">
                              <span
                                className="block h-full bg-violet-300"
                                style={{ width: value }}
                              />
                            </span>
                            <span className="w-12">{value}</span>
                          </div>
                        </td>
                        {rows.length > 1 && (
                          <td className="whitespace-nowrap pl-2">{difference(row, found)}</td>
                        )}
                        <td>{row.min_review_for_90}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {combined && cutoff.rate === 30 && (
              <p className="mt-2 text-sm text-gray-300">
                Combining all {rows.length} lists at 30% would show {combined.reviewed} of {total}{' '}
                photos and find {combined.hits} of {report.keeper_count}{' '}
                {report.keeper_count === 1 ? 'keeper' : 'keepers'}.{' '}
                {combined.missed_ids.length > 0 && (
                  <button
                    type="button"
                    className="text-violet-300 hover:underline"
                    onClick={() => inspect(combined.missed_ids, 'missed-by-all')}
                  >
                    Inspect {combined.missed_ids.length} missed by all
                  </button>
                )}
              </p>
            )}
            <div className="flex items-center flex-wrap gap-3 mt-2 text-xs text-gray-400">
              <p className="grow basis-64">
                Keepers found per ranking.{' '}
                {groupSimilar ? 'One per burst first.' : 'Grouping is off.'} Changing the cutoff
                leaves your test unchanged. Opening a new keeper counts toward your budget.
              </p>
              <SelectionReport summary={summary} />
              <button
                type="button"
                title="Save standard 5%, 10%, 20% and 30% counts without photos, filenames or IDs"
                className="inline-flex items-center gap-1 shrink-0 text-violet-300 hover:underline"
                onClick={() => downloadCsv(reportRows(), 'keeper-comparison.csv')}
              >
                <Download size={14} /> Export comparison
              </button>
            </div>
          </div>
        ))}
    </div>
  );
}
