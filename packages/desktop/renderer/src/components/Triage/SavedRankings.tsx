import { useState } from 'react';
import { ChartNoAxesColumn, ChevronDown, ChevronUp, Download } from 'lucide-react';
import { downloadCsv } from '../../../../../shared/review';
import {
  compareSavedRankings,
  type ComparisonRow,
  type KeeperReport,
} from '../../services/sidecar';

interface Props {
  jobId: string;
  report: KeeperReport;
  total: number;
  groupSimilar: boolean;
  exploratory: boolean;
}

export function SavedRankings({ jobId, report, total, groupSimilar, exploratory }: Props) {
  const [rows, setRows] = useState<ComparisonRow[] | null>(null);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState('');

  function exportCounts() {
    if (!rows?.length) return;
    const counts = [
      total,
      report.keeper_count,
      Number(groupSimilar),
      Number(exploratory),
      Math.floor(total / 10),
      Math.floor(total / 5),
      report.budget,
    ];
    downloadCsv(
      [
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
      ],
      'keeper-comparison.csv',
    );
  }

  async function toggle() {
    setOpen(!open);
    if (open || rows) return;
    setError('');
    try {
      setRows(await compareSavedRankings(jobId));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not compare saved rankings.');
      setOpen(false);
    }
  }

  return (
    <div className="mt-3 border-t border-gray-700 pt-3">
      <button
        className="inline-flex items-center gap-1.5 text-sm text-violet-300 hover:underline"
        aria-expanded={open}
        onClick={toggle}
        disabled={open && !rows}
      >
        <ChartNoAxesColumn size={16} />
        {open
          ? rows
            ? 'Hide saved rankings'
            : 'Reading saved reviews…'
          : 'Compare saved rankings'}
        {open ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
      </button>
      {error && (
        <p role="alert" className="mt-2 text-sm text-amber-200">
          {error}
        </p>
      )}
      {open &&
        rows &&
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
                        <td>{row.min_review_for_90}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between gap-3 mt-2 text-xs text-gray-400">
              <p>
                Complete offline reviews only.{' '}
                {groupSimilar ? 'One per burst first.' : 'Grouping is off.'} No models run during
                this comparison.
              </p>
              <button
                type="button"
                title="Save aggregate counts without photos, filenames or IDs"
                className="inline-flex items-center gap-1 shrink-0 text-violet-300 hover:underline"
                onClick={exportCounts}
              >
                <Download size={14} /> Export comparison
              </button>
            </div>
          </div>
        ))}
    </div>
  );
}
