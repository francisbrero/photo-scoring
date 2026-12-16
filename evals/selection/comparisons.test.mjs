import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseComparison, compareCollections, pct } from './comparisons.mjs';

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

test('percentages cannot round a near miss into an apparent success', () => {
  assert.equal(pct(359 / 399), '<90%');
  assert.equal(pct(301 / 1003), '>30%');
  assert.equal(pct(9999 / 10000), '<100%');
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
