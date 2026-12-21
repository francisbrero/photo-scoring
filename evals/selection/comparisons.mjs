// Read only the fixed format written by the desktop and CLI comparison exports.
// Personal file names and paths never enter the results.
const header = [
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
]
  .map((s) => '"' + s + '"')
  .join(',');

const percent = new Intl.NumberFormat('en-US', { style: 'percent', maximumFractionDigits: 2 });

export function pct(ratio) {
  const value = percent.format(ratio);
  if (value === '90%' && ratio < 0.9) return '<90%';
  if (value === '30%' && ratio > 0.3) return '>30%';
  if (value === '100%' && ratio < 1) return '<100%';
  if (value === '0%' && ratio > 0) return '>0%';
  return value;
}

function choose(n, k) {
  let value = 1n;
  for (let i = 1; i <= Math.min(k, n - k); i++) {
    value = (value * BigInt(n - i + 1)) / BigInt(i);
  }
  return value;
}

// Count shuffles with exactly k keepers in the first "shown" slots.
// Adjacent binomial coefficients avoid repeated factorials.
function counts({ total, picks }, shown) {
  const first = Math.max(0, shown + picks - total);
  const last = Math.min(shown, picks);
  const ways = [choose(shown, first) * choose(total - shown, picks - first)];
  for (let k = first; k < last; k++) {
    const numerator = (shown - k) * (picks - k);
    const denominator = (k + 1) * (total - shown - picks + k + 1);
    ways.push((ways.at(-1) * BigInt(numerator)) / BigInt(denominator));
  }
  return { first, ways };
}

export function randomRange(rows, slots) {
  // A CSV can contain arbitrary input sizes. Bound exact arithmetic for large
  // imports. The expected number of hits is always available separately.
  if (rows.reduce((n, r) => n + r.total, 0) > 5000) return null;
  let offset = 0;
  let distribution = [1n];
  for (const row of rows) {
    const { first, ways } = counts(row, slots(row));
    offset += first;
    // Each collection has its own budget. Combine possible hit counts, never
    // pool photos into a single draw with a different budget.
    if (distribution.length * ways.length > 100000) return null;
    const next = Array(distribution.length + ways.length - 1).fill(0n);
    for (const [i, weight] of distribution.entries()) {
      for (let j = 0; j < ways.length; j++) next[i + j] += weight * ways[j];
    }
    distribution = next;
  }
  // Exclude at most 2.5% of the shuffles from each end, even at exact ties.
  const tail = distribution.reduce((n, value) => n + value, 0n) / 40n;
  let low = 0,
    high = distribution.length - 1;
  for (let left = tail; distribution[low] <= left; low++) left -= distribution[low];
  for (let left = tail; distribution[high] <= left; high--) left -= distribution[high];
  return [offset + low, offset + high];
}

// A local comparison can contain rankings that have no published benchmark.
// Only fixed labels and valid integer slider positions are accepted.
export function personalMethods(published) {
  const methods = [
    ...published, 'Travel highlights', 'Travel editor', 'Travel editor · SigLIP',
    'Travel editor · SigLIP + Qwen',
    'Travel editor · Scene coverage',
    'Travel editor · Five together',
  ];
  for (const source of ['Local estimate', 'Qwen', 'Cloud AI', 'OpenRouter']) {
    for (let weight = 0; weight <= 100; weight++) {
      methods.push(`Library · ${source} · ${weight}% aesthetic`);
    }
  }
  return methods;
}

export function parseComparison(csv, methods, curves) {
  function check(condition) {
    if (!condition) throw new Error('Expected an unedited Photo Scorer comparison CSV.');
  }
  const lines = csv
    .replace(/^\uFEFF/, '')
    .trimEnd()
    .split(/\r?\n/);
  const columns = lines.shift();
  const includesFive = columns === header + ',"budget_at_5","hits_at_5"';
  check((includesFive || columns === header) && lines.length > 0 && lines.length <= methods.length);
  if (curves !== undefined) check(Array.isArray(curves) && curves.length === lines.length);
  const scores = new Map();
  let settings;
  for (const [index, line] of lines.entries()) {
    // All fields are quoted. None of the supported names can contain commas or quotes.
    const fields = line.split(',');
    check(fields.length === (includesFive ? 14 : 12));
    const [total, picks, grouped, late, ten, twenty, thirty, name, a, b, c, needed, five, atFive] = fields.map(
      (s, i) => {
        if (i === 7) {
          const method = methods.find((m) => s === '"' + m + '"');
          check(method && !scores.has(method));
          return method;
        }
        check(/^"(0|[1-9]\d*)"$/.test(s));
        const count = Number(s.slice(1, -1));
        check(Number.isSafeInteger(count * 100));
        return count;
      },
    );
    check(total >= picks && picks > 0 && grouped < 2 && late < 2);
    const setup = [total, picks, grouped, late];
    if (!settings) settings = setup;
    check(setup.every((n, i) => n === settings[i]));
    check(ten === Math.floor(total / 10) && twenty === Math.floor(total / 5));
    check(thirty === Math.floor((total * 3) / 10));

    // The first position reaching the target must agree with all saved
    // prefixes. Between two positions there can be at most one hit per slot.
    const target = Math.ceil((9 * picks) / 10);
    check(needed >= target && needed <= total);
    const points = [
      [0, 0],
      [ten, a],
      [twenty, b],
      [thirty, c],
      [needed - 1, target - 1],
      [needed, target],
      [total, picks],
    ];
    const scoresForMethod = { hits: [a, b, c], needed };
    if (includesFive) {
      check(five === Math.floor(total / 20));
      points.push([five, atFive]);
      scoresForMethod.atFive = atFive;
    }
    if (curves !== undefined) {
      // The open desktop test can supply extra counts in 5% increments.
      // Every point must agree with the CSV and the first crossing of 90%.
      const curve = curves[index];
      check(Array.isArray(curve) && curve.length === 20);
      for (const [step, found] of curve.entries()) {
        check(Number.isSafeInteger(found) && found >= 0 && found <= picks);
        points.push([Math.floor((total * (step + 1)) / 20), found]);
      }
      scoresForMethod.curve = curve;
    }
    points.sort(([x], [y]) => x - y);
    for (let i = 1; i < points.length; i++) {
      const slots = points[i][0] - points[i - 1][0];
      const gained = points[i][1] - points[i - 1][1];
      check(gained >= 0 && gained <= slots);
    }
    scores.set(name, scoresForMethod);
  }
  const [total, picks, grouped, late] = settings;
  return { total, picks, grouped, late, scores };
}

export function hitsAt(scores, budget) {
  const found = scores.curve ? scores.curve[budget / 5 - 1]
    : budget === 5 ? scores.atFive : scores.hits[budget / 10 - 1];
  if (found === undefined) throw new Error('No recorded result at this review budget.');
  return found;
}

export function compareCollections(rows, methods, budget) {
  const common = methods.filter((key) => rows.every((r) => r.scores.has(key)));
  if (!rows.length || rows.some((r) => r.grouped !== rows[0].grouped)) return [];
  return common.map((method) => {
    let found = 0,
      needed = 0,
      reached = 0;
    for (const row of rows) {
      const scores = row.scores.get(method);
      found += hitsAt(scores, budget);
      needed += scores.needed;
      const slots = Math.floor((budget * row.total) / 100);
      if (scores.needed <= slots && slots <= Math.floor((3 * row.total) / 10)) reached++;
    }
    return { method, found, needed, reached };
  });
}
