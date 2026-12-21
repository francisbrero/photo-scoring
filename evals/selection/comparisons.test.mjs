import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseComparison, compareCollections, pct, personalMethods, randomRange } from './comparisons.mjs';

const methods = ['Qwen · Standout', 'Technical quality'];
const headers =
  'total_input keeper_count group_similar exploratory budget_at_10 budget_at_20 budget_at_30 method hits_at_10 hits_at_20 hits_at_30 min_review_for_90'.split(
    ' ',
  );
const first = [19, 3, 0, 0, 1, 3, 5, methods[0], 1, 2, 3, 5];
const second = [19, 3, 0, 0, 1, 3, 5, methods[1], 0, 0, 1, 8];
const line = (row) => row.map((field) => '"' + field + '"').join(',');
const csv = (...rows) => [headers, ...rows].map(line).join('\r\n');
const read = (...rows) => parseComparison(csv(...rows), methods);

test('new comparisons measure the first 5% and old comparisons do not infer missing hits', () => {
  const withFive = (budget, hits) => parseComparison([
    line([...headers, 'budget_at_5', 'hits_at_5']),
    line([20, 3, 0, 0, 2, 4, 6, methods[0], 1, 2, 3, 5, budget, hits]),
  ].join('\n'), methods);
  const old = read(first);
  assert.equal(compareCollections([withFive(1, 1)], methods, 5)[0].found, 1);
  assert.equal(compareCollections([withFive(1, 0)], methods, 5)[0].found, 0);
  assert.equal(compareCollections([withFive(1, 1), old], methods, 10)[0].found, 2);
  assert.throws(() => compareCollections([withFive(1, 1), old], methods, 5));
  assert.throws(() => withFive(2, 1));
  assert.throws(() => withFive(1, 2));
});

test('local edits work in personal reports without changing the published method list', () => {
  const allowed = personalMethods(methods);
  const names = [
    'Travel highlights',
    'Travel editor',
    'Travel editor · SigLIP',
    'Travel editor · SigLIP + Qwen',
    'Travel editor · Scene coverage',
    'Travel editor · Five together',
    'Library · Local estimate · 0% aesthetic',
    'Library · Qwen · 100% aesthetic',
  ];
  const report = parseComparison(csv(...names.map((method) => first.with(7, method))), allowed);
  assert.deepEqual(compareCollections([report], allowed, 30).map((r) => r.method), names);
  assert.equal(methods.length, 2);
  for (const name of ['Library · Qwen · 101% aesthetic', 'Library · Unknown · 20% aesthetic']) {
    assert.throws(() => parseComparison(csv(first.with(7, name)), allowed));
  }
});

test('shuffle ranges keep each budget separate and include at least 95% of draws', () => {
  const slots = (r) => Math.floor((r.total * 3) / 10);
  const small = { total: 3, picks: 1 };
  assert.deepEqual(randomRange([small, small, small], slots), [0, 0]);
  assert.deepEqual(randomRange([{ total: 10, picks: 9 }], slots), [2, 3]);
  assert.deepEqual(
    randomRange([{ total: 40, picks: 1 }], () => 1),
    [0, 0],
  );
  assert.deepEqual(
    randomRange([{ total: 39, picks: 1 }], () => 1),
    [0, 1],
  );
  assert.deepEqual(
    randomRange([{ total: 40, picks: 1 }], () => 39),
    [1, 1],
  );
  const half = { total: 2, picks: 1 };
  assert.deepEqual(
    randomRange(Array(10).fill(half), () => 1),
    [2, 8],
  );
  assert.deepEqual(
    randomRange([half, half], (r) => r.total),
    [2, 2],
  );
  assert.equal(randomRange([{ total: Number.MAX_SAFE_INTEGER, picks: 10 }], slots), null);
});

test('percentages agree with the desktop and CLI, including decimal ties', () => {
  assert.equal(pct(9 / 16), '56.25%');
  assert.equal(pct(1 / 32), '3.13%');
  assert.equal(pct(229 / 800), '28.63%');
  assert.equal(pct(359 / 399), '89.97%');
  assert.equal(pct(301 / 1003), '30.01%');
  assert.equal(pct(9999 / 10000), '99.99%');
});

test('percentages cannot round a near miss into an apparent success', () => {
  assert.equal(pct(1808 / 2009), '<90%');
  assert.equal(pct(601 / 2003), '>30%');
  assert.equal(pct(20000 / 20001), '<100%');
  assert.equal(pct(1 / 20001), '>0%');
  assert.equal(pct(0.9), '90%');
  assert.equal(pct(0.3), '30%');
});

test('the exact comparison header and either CLI or desktop line endings work', () => {
  const desktop = read(first, second);
  const cli = parseComparison('\uFEFF' + csv(first, second).replaceAll('\r', '') + '\n', methods);
  assert.deepEqual(desktop, cli);
  assert.deepEqual(desktop.scores.get(methods[1]), { hits: [0, 0, 1], needed: 8 });
});

test('compare only shared methods with the same grouping and round down separately', () => {
  const a = read(first, second);
  const b = read([9, 2, 0, 0, 0, 1, 2, methods[0], 0, 1, 1, 3]);
  const c = read([9, 2, 1, 0, 0, 1, 2, methods[0], 0, 1, 1, 3]);
  assert.deepEqual(compareCollections([a, b], methods, 30), [
    { method: methods[0], found: 4, needed: 8, reached: 1 },
  ]);
  assert.equal(compareCollections([a, b], methods, 10)[0].found, 1);
  assert.equal(compareCollections([a, b], methods, 20)[0].found, 3);
  assert.deepEqual(compareCollections([a, c], methods, 30), []);
  assert.deepEqual(compareCollections([read(second), b], methods, 30), []);
});

test('three photos have no 30% slot and a late reference stays exploratory', () => {
  const row = read([3, 1, 1, 1, 0, 0, 0, methods[0], 0, 0, 0, 1]);
  assert.equal(row.late, 1);
  assert.equal(compareCollections([row], methods, 30)[0].reached, 0);
});

test('the current test can add validated counts for other review budgets', () => {
  const series = (ranks) =>
    Array.from({ length: 20 }, (_, i) => ranks.filter((rank) => 20 * rank <= 19 * (i + 1)).length);
  const a = series([1, 2, 5]);
  const b = series([4, 6, 8]);
  const open = parseComparison(csv(first, second), methods, [a, b]);
  assert.equal(compareCollections([open], methods, 5)[0].found, 0);
  assert.equal(compareCollections([open], methods, 25)[1].found, 1);
  assert.equal(compareCollections([open], methods, 30)[0].reached, 1);
  assert.equal(compareCollections([open], methods, 35)[0].reached, 0);
  assert.equal(compareCollections([open], methods, 100)[1].found, 3);
  // A 35% setting rounds down to three reviews on ten photos, still within budget.
  const small = [10, 1, 0, 0, 1, 2, 3, methods[0], 0, 0, 1, 3];
  const curve = Array.from({ length: 20 }, (_, i) => Number(i >= 5));
  const ten = parseComparison(csv(small), methods, [curve]);
  assert.equal(compareCollections([ten], methods, 35)[0].reached, 1);
  assert.equal(compareCollections([ten], methods, 40)[0].reached, 0);
  assert.throws(() => compareCollections([read(first)], methods, 35));
  for (const bad of [
    [a],
    [b, a],
    [a.slice(1), b],
    [a.with(1, '1'), b],
    [a.with(0, 1), b],
    [a, series([4, 6, 9])],
    [a.with(18, 2), b],
    [a.with(10, null), b],
  ]) {
    assert.throws(() => parseComparison(csv(first, second), methods, bad));
  }
});

test('reject modified headers, arbitrary strings, repeated methods and inconsistent settings', () => {
  assert.throws(() => parseComparison('filename,score\nphoto,54', methods));
  assert.throws(() => read());
  assert.throws(() => read(first, first));
  assert.throws(() => read(first, second.with(3, 1)));
  for (const [index, bad] of [
    [7, '<img src=x>'],
    [0, ' 19'],
    [0, 19.5],
    [1, -3],
    [2, 2],
    [3, 2],
    [1, 0],
    [8, '=1'],
  ]) {
    assert.throws(() => read(first.with(index, bad)));
  }
});

test('all reported counts must be possible for one exact ranking', () => {
  // False budget, too many hits per slot, fewer hits later, more hits than keepers,
  // impossible 90% positions, and too few remaining photos to recover all picks.
  for (const [index, bad] of [
    [6, 6],
    [8, 2],
    [9, 0],
    [10, 4],
    [11, 2],
    [11, 6],
    [11, 20],
    [1, 18],
  ]) {
    assert.throws(() => read(first.with(index, bad)));
  }
  assert.throws(() => read(second.with(11, 6)));
  assert.throws(() => read([100, 10, 0, 0, 10, 20, 30, methods[0], 0, 0, 1, 100]));
  assert.doesNotThrow(() => read([100, 10, 0, 0, 10, 20, 30, methods[0], 0, 0, 1, 99]));
});

test('every complete public order agrees at all twenty desktop review budgets', () => {
  const data = JSON.parse(readFileSync(new URL('./results.json', import.meta.url), 'utf8'));
  const all = Object.keys(data.shoots.bicycles.plain);
  assert.equal(all.length, 8);
  const collections = {};
  for (const [study, group] of Object.entries(data)) {
    if (study === 'versions') continue;
    collections[study] = Object.keys(group).length;
    for (const [collection, result] of Object.entries(group)) {
      const { total, picks } = result;
      const slots = (percent) => Math.floor((total * percent) / 100);
      for (const [grouped, mode] of ['plain', 'grouped'].entries()) {
        const rows = [],
          curves = [];
        for (const name of all) {
          const { unscored, hits, needed } = result[mode][name];
          const incomplete =
            study === 'shoots' && collection === 'gallery' && name.startsWith('Qwen');
          assert.equal(
            unscored ?? 0,
            Number(incomplete),
            [study, collection, mode, name].join(' '),
          );
          if (unscored) continue;
          rows.push([
            total,
            picks,
            grouped,
            0,
            slots(10),
            slots(20),
            slots(30),
            name,
            hits[1],
            hits[3],
            hits[5],
            needed,
          ]);
          curves.push(hits);
        }
        const imported = parseComparison(csv(...rows), all, curves);
        for (let budget = 5; budget <= 100; budget += 5) {
          const scores = compareCollections([imported], all, budget);
          assert.equal(scores.length, rows.length);
          for (const score of scores) {
            const expected = result[mode][score.method].hits[budget / 5 - 1];
            assert.equal(score.found, expected);
            assert.equal(
              score.reached,
              Number(expected * 10 >= picks * 9 && slots(budget) * 10 <= 3 * total),
            );
          }
        }
      }
    }
  }
  assert.deepEqual(collections, {
    shoots: 4,
    landscapes: 2,
    assignments: 3,
    confirmation: 3,
    neighbors: 4,
    dense: 4,
    owners: 7,
    frames: 1,
    bursts: 1,
  });
});
