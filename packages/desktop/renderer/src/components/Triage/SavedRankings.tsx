import { useState } from 'react';
import { ChartNoAxesColumn, ChevronDown, ChevronUp, Download } from 'lucide-react';
import { csvText, downloadCsv } from '../../../../../shared/review';
import type { ComparisonRow, KeeperReport, TriageResults } from '../../services/sidecar';
import type { RankDifference } from './ReviewPreview';
import { SelectionReport, type ShortlistPreviews } from './SelectionReport';

interface Props {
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

  function inspectButton(count: number, foundBy: string, missedBy: string, sign: string) {
    if (!count) return <span className="text-gray-400">{sign}0</span>;
    const label = `Show ${count} ${count === 1 ? 'keeper' : 'keepers'} found by ${foundBy} and missed by ${missedBy} at 30%`;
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
                keeperRanks[id][foundBy] <= report.budget &&
                keeperRanks[id][missedBy] > report.budget,
            )
            .sort((a, b) => keeperRanks[a][foundBy] - keeperRanks[b][foundBy]);
          inspect(ids, { foundBy, missedBy });
        }}
      >
        {sign}
        {count}
      </button>
    );
  }

  function difference(row: ComparisonRow) {
    if (row === reference) return 'Reference';
    const shared = keepers.filter(
      (ranks) => ranks[row.method] <= report.budget && ranks[reference.method] <= report.budget,
    ).length;
    if (shared === row.hits_at_30 && shared === reference.hits_at_30) {
      return shared ? 'Same keepers' : 'Both missed all';
    }
    return (
      <>
        {inspectButton(row.hits_at_30 - shared, row.method, reference.method, '+')}
        {' / '}
        {inspectButton(reference.hits_at_30 - shared, reference.method, row.method, '−')}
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
      ],
      ...rows.map((r) => [
        ...counts,
        r.method,
        r.hits_at_10,
        r.hits_at_20,
        r.hits_at_30,
        r.min_review_for_90,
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
            <p className="text-xs text-gray-300">
              Keepers found in the first {Math.floor(total / 10)}, {Math.floor(total / 5)} and{' '}
              {report.budget} photos. Each ranking uses its own review budget.
            </p>
            {rows.length > 1 && (
              <label className="mt-2 flex flex-wrap items-center gap-2 text-xs text-gray-300">
                Keepers gained and lost at 30% compared with
                <select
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
                    <th scope="col" className="font-medium">
                      10%
                    </th>
                    <th scope="col" className="font-medium">
                      20%
                    </th>
                    <th scope="col" className="font-medium text-violet-200">
                      30%
                    </th>
                    <th scope="col" className="font-medium">
                      Recall at 30%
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
                    const value =
                      ((100 * row.hits_at_30) / report.keeper_count)
                        .toFixed(2)
                        .replace(/\.?0+$/, '') + '%';
                    return (
                      <tr key={row.method}>
                        <th scope="row" className="py-2 text-left font-medium">
                          {row.method}
                        </th>
                        <td>{row.hits_at_10}</td>
                        <td>{row.hits_at_20}</td>
                        <td className="font-semibold text-violet-200">{row.hits_at_30}</td>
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
                          <td className="whitespace-nowrap pl-2">{difference(row)}</td>
                        )}
                        <td>{row.min_review_for_90}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {combined && (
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
                Complete offline reviews only.{' '}
                {groupSimilar ? 'One per burst first.' : 'Grouping is off.'} Select a gain or loss
                to review those keepers. Each new photo counts toward your budget.
              </p>
              <SelectionReport summary={summary} />
              <button
                type="button"
                title="Save aggregate counts without photos, filenames or IDs"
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
