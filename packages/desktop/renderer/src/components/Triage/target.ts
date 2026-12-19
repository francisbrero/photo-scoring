import type { KeeperReport } from '../../services/sidecar';
import type { ShortlistPreviews } from './SelectionReport';

// Two decimals distinguish threshold misses within the 2,000-photo desktop limit.
// Round decimal ties like keeper_percent in the CLI and pct in the offline report.
export const percent = new Intl.NumberFormat('en-US', {
  style: 'percent',
  maximumFractionDigits: 2,
}).format;

// Match photo_score.triage.selector.target_size before submitting the job.
// Binary floats can round 18.4% of 375 down to 68 instead of 69.
export function targetSize(target: string, total: number, allowZero = false) {
  if (!total) return 0;
  if (/^\d+$/.test(target)) return Math.min(Number(target), total);
  const rate = /^(\d+)(?:\.(\d+))?%$/.exec(target);
  if (!rate) return 0;
  const fraction = rate[2] ?? '';
  const numerator = BigInt(rate[1] + fraction);
  const denominator = 100n * 10n ** BigInt(fraction.length);
  if (!numerator || numerator > denominator) return 0;
  return Math.max(allowZero ? 0 : 1, Number((BigInt(total) * numerator) / denominator));
}

export function folderLabel(name: string) {
  return name === '.' ? 'Top-level photos' : name;
}

export function previewState(count: number, loaded: boolean, failed: boolean): ShortlistPreviews {
  if (failed) return 'failed';
  if (!count) return 'empty';
  return loaded ? 'ready' : 'pending';
}

export function keeperVerdict(
  report: KeeperReport,
  reviewed: number,
  previews: ShortlistPreviews,
  exploratory: boolean,
) {
  if (exploratory) return 'Exploratory comparison';
  if (previews === 'failed') return 'Previews unavailable';
  if (!report.feasible) return 'Too many keepers for this budget';
  if (reviewed > report.budget) return 'Over 30% budget';
  if (!report.passed) return 'Below 90% recall';
  return previews === 'ready' ? 'Target met' : 'Check all previews to confirm';
}

export function budgetWarning(total: number, target: number, keepers?: number) {
  const budget = Math.floor((3 * total) / 10);
  const needed = keepers ? Math.ceil((9 * keepers) / 10) : 0;
  if (!target) return '';
  if (needed > budget)
    return `90% recall needs at least ${needed} of your picks. The 30% limit is ${budget} of ${total} photos.`;
  if (target > budget) return `This shortlist would exceed the 30% limit (${budget} of ${total}).`;
  if (needed > target)
    return `90% recall needs at least ${needed} keepers. This shortlist has room for ${target}.`;
  return '';
}
