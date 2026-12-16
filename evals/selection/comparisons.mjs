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

export function pct(ratio) {
  const value = (ratio * 100).toFixed(1).replace(/\.0$/, '') + '%';
  if (value === '90%' && ratio < 0.9) return '<90%';
  if (value === '30%' && ratio > 0.3) return '>30%';
  if (value === '100%' && ratio < 1) return '<100%';
  return value;
}

export function parseComparison(csv, methods) {
  function check(condition) {
    if (!condition) throw new Error('Expected an unedited Photo Scorer comparison CSV.');
  }
  const lines = csv
    .replace(/^\uFEFF/, '')
    .trimEnd()
    .split(/\r?\n/);
  check(lines.shift() === header && lines.length > 0 && lines.length <= methods.length);
  const scores = new Map();
  let settings;
  for (const line of lines) {
    // All fields are quoted. None of the supported names can contain commas or quotes.
    const fields = line.split(',');
    check(fields.length === 12);
    const [total, picks, grouped, late, ten, twenty, thirty, name, a, b, c, needed] = fields.map(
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

    // The first position reaching the target must agree with all three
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
    ].sort(([x], [y]) => x - y);
    for (let i = 1; i < points.length; i++) {
      const slots = points[i][0] - points[i - 1][0];
      const gained = points[i][1] - points[i - 1][1];
      check(gained >= 0 && gained <= slots);
    }
    scores.set(name, { hits: [a, b, c], needed });
  }
  const [total, picks, grouped, late] = settings;
  return { total, picks, grouped, late, scores };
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
      found += scores.hits[budget / 10 - 1];
      needed += scores.needed;
      if (scores.needed <= Math.floor((budget * row.total) / 100)) reached++;
    }
    return { method, found, needed, reached };
  });
}
