import { useState, type ReactNode } from 'react';
import { SlidersHorizontal } from 'lucide-react';
import type { SortOption } from '../types/photo';

interface FilterBarProps {
  sortBy: SortOption;
  onSortChange: (sort: SortOption) => void;
  stats: { count: number; scored: number; avg: number };
  correctionsCount: number;
  adjustable: number;
  mix: number | null;
  onMixChange: (weight: number | null) => void;
  children: ReactNode;
}

export function FilterBar({
  sortBy,
  onSortChange,
  stats,
  correctionsCount,
  adjustable,
  mix,
  onMixChange,
  children,
}: FilterBarProps) {
  const [expanded, setExpanded] = useState(false);
  const weight = mix ?? 60;
  const actions = 3 + Number(adjustable > 0) + Number(correctionsCount > 0);
  return (
    <>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Cloud library</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            {stats.scored} of {stats.count} reviewed
            {stats.scored > 0 && ' · Average ' + stats.avg.toFixed(1)}
            {correctionsCount > 0 && (
              <span>
                {' '}
                · {correctionsCount} correction{correctionsCount === 1 ? '' : 's'} made
              </span>
            )}
          </p>
        </div>
        <div className="grid w-full grid-cols-2 items-stretch gap-2 text-sm sm:flex sm:w-auto sm:flex-wrap">
          <select
            aria-label="Sort photos"
            value={sortBy}
            onChange={(e) => onSortChange(e.target.value as SortOption)}
            className={
              'min-w-0 cursor-pointer rounded-lg border border-[var(--border-color)] bg-[var(--bg-secondary)] px-3 py-2 text-sm' +
              (actions % 2 ? ' col-span-2' : '')
            }
          >
            <option value="score_desc">Highest score</option>
            <option value="score_asc">Lowest score</option>
            <option value="name">Filename</option>
            <option value="aesthetic">Aesthetic score</option>
            <option value="technical">Technical score</option>
          </select>
          {adjustable > 0 && (
            <button
              aria-expanded={expanded}
              aria-controls="ranking-weights"
              onClick={() => setExpanded(!expanded)}
              className="flex items-center justify-center gap-2 rounded-lg border border-[var(--border-color)] bg-[var(--bg-secondary)] px-3 py-2 hover:bg-[var(--bg-tertiary)]"
            >
              <SlidersHorizontal size={16} aria-hidden />{' '}
              {mix === null ? 'Weights' : 'Mix ' + mix + '/' + (100 - mix)}
            </button>
          )}
          {children}
        </div>
      </div>
      {adjustable > 0 && expanded && (
        <section
          id="ranking-weights"
          aria-label="Score weights"
          className="mb-5 flex flex-col gap-5 rounded-xl border border-[var(--border-color)] bg-[var(--bg-secondary)] px-5 py-4 text-sm sm:flex-row sm:items-center"
        >
          <div className="flex-1">
            <div className="flex justify-between gap-2 mb-1 font-medium">
              <span>Aesthetic {weight}%</span>
              <span>Technical {100 - weight}%</span>
            </div>
            <input
              type="range"
              min="0"
              max="100"
              step="1"
              value={weight}
              onChange={(event) => onMixChange(Number(event.target.value))}
              className="w-full cursor-pointer accent-violet-400"
              aria-label="Aesthetic weight"
              aria-valuetext={weight + '% aesthetic, ' + (100 - weight) + '% technical'}
            />
          </div>
          <div className="flex-[1.4] text-[var(--text-secondary)]">
            Preview a new ranking here and in the CSV. Your saved scores stay unchanged.
            {adjustable < stats.scored &&
              ' Earlier reviews without all six ratings keep their scores.'}
          </div>
          <button
            className="underline disabled:opacity-50"
            onClick={() => onMixChange(null)}
            disabled={mix === null}
          >
            Restore saved scores
          </button>
        </section>
      )}
    </>
  );
}
