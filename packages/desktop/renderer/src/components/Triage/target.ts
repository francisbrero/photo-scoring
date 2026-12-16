// Match photo_score.triage.selector.target_size before submitting the job.
// Binary floats can round 18.4% of 375 down to 68 instead of 69.
export function targetSize(target: string, total: number) {
  if (!total) return 0;
  if (/^\d+$/.test(target)) return Math.min(Number(target), total);
  const rate = /^(\d+)(?:\.(\d+))?%$/.exec(target);
  if (!rate) return 0;
  const fraction = rate[2] ?? '';
  const numerator = BigInt(rate[1] + fraction);
  const denominator = 100n * 10n ** BigInt(fraction.length);
  if (!numerator || numerator > denominator) return 0;
  return Math.max(1, Number((BigInt(total) * numerator) / denominator));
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
