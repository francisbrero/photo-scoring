import { createHash } from 'crypto';
import * as fs from 'fs/promises';
import * as path from 'path';
import { test, expect } from '@playwright/test';
import { launchDesktop } from './desktop';

test('folder budgets, checked photos and extra reviews stay separate across a reload', async () => {
  const info = test.info();
  const album = info.outputPath('shoots');
  const keepers = info.outputPath('choices');
  const output = info.outputPath('copied');
  for (const dir of [keepers, output]) await fs.mkdir(dir, { recursive: true });
  const expected: string[][] = [];
  for (const [i, n] of [6, 7, 2].entries()) {
    const dir = path.join(album, 'Day ' + (i + 1));
    await fs.mkdir(dir, { recursive: true });
    const sample = await fs.readFile(path.resolve('../webapp/public/samples', i + 1 + '.webp'));
    const files: { file: string; id: string }[] = [];
    // Identical pixels tie, so content order gives us a known first and second photo.
    for (let j = 0; j < n; j++) {
      const file = `shoot-${i}-${j}.webp`;
      const bytes = Buffer.concat([sample, Buffer.from(String(j))]);
      await fs.writeFile(path.join(dir, file), bytes);
      files.push({ file, id: createHash('sha256').update(bytes).digest('hex') });
    }
    const names = files.sort((a, b) => a.id.localeCompare(b.id)).map((f) => f.file);
    expected.push(names);
    if (i < 2) await fs.copyFile(path.join(dir, names[0]), path.join(keepers, names[0]));
  }

  const app = await launchDesktop(info);
  const choose = (dir: string) =>
    app.evaluate(({ dialog }, folder) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, dir);
  try {
    const window = await app.firstWindow();
    const errors: string[] = [];
    window.on('pageerror', (err) => errors.push(err.message));
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    const button = (name: string) => dialog.getByRole('button', { name, exact: true });
    const report = dialog.getByRole('region', { name: 'Keeper test' });
    const folders = dialog.getByRole('region', { name: 'Folder results' });
    const day = (n: number) => folders.getByRole('button', { name: new RegExp('^Day ' + n) });
    await choose(album);
    await window.getByRole('button', { name: 'Check my picks' }).click({ timeout: 20000 });
    await dialog.getByLabel('Triage mode').selectOption('quick');
    await button('Browse').click();
    await expect(dialog.getByText('15 distinct photos')).toBeVisible();
    const split = dialog.getByLabel('Rank each folder separately');
    await expect(split).not.toBeChecked();
    await split.check();
    const limits = dialog.getByRole('list', { name: 'Review limits' });
    await expect(limits).toContainText('1 of 6');
    await expect(limits).toContainText('2 of 7');
    await expect(limits).toContainText('0 of 2');
    const target = dialog.getByLabel('Number or percentage to keep');
    await target.fill('33.333333333333333333333333333%');
    await expect(limits).toContainText('1 of 6');
    await target.fill('34%');
    await expect(limits).toContainText('2 of 6');
    await expect(dialog.getByText(/At least one folder would exceed/)).toBeVisible();
    await button('Top 30%').click();
    await choose(keepers);
    await button('Choose keeper folder').click();
    await expect(dialog.getByText('Review 3 of 15', { exact: true })).toBeVisible();
    const extra = dialog.getByLabel(/Compare with Apple Vision/);
    if (await extra.count()) await extra.uncheck();
    await window.screenshot({ path: info.outputPath('folder-limits.png'), scale: 'css' });
    await button('Start Triage').click();
    await expect(day(1)).toContainText('Target met', { timeout: 20000 });
    await expect(day(2)).toContainText('Check all previews to confirm');
    await expect(day(3)).toContainText('No keepers · unmeasured');
    await expect(report).toContainText('1 of 1 keeper found');
    await expect(button(expected[0][0])).toHaveAttribute('aria-pressed', 'true');
    await window.route('**/api/triage/*/extras', (route) => route.fulfill({ status: 503 }), {
      times: 1,
    });
    await button('Review 1 more photo').click();
    await expect(dialog.getByRole('alert')).toContainText('Could not save the review count');
    await expect(button(expected[0][1])).toHaveCount(0);
    await expect(day(1)).toContainText('Target met');
    await button('Review 1 more photo').click();
    await expect(day(1)).toContainText('Over 30% budget');
    await button(expected[0][1]).click();
    await day(2).click();
    await expect(day(2)).toContainText('Target met');
    await expect(folders.getByRole('group', { name: 'All folders' })).toHaveCount(0);
    await expect(report).toContainText('at most 2 photos');
    await expect(dialog.getByText('Beyond the shortlist')).toHaveCount(0);
    await button(expected[1][1]).click();
    const snapshot = info.outputPath('keeper-test.txt');
    await app.evaluate(({ session }, file) => {
      session.defaultSession.once('will-download', (_event, item) => item.setSavePath(file));
    }, snapshot);
    await button('Save test summary').click();
    await expect
      .poll(() => fs.readFile(snapshot, 'utf8').catch(() => ''))
      .toContain('Folder 3  Unmeasured');
    const summary = await fs.readFile(snapshot, 'utf8');
    expect(summary).toContain('Folder 1  Over 30% budget');
    expect(summary).toContain('Review  2/6 photos (33.33%). Limit 1.');
    expect(summary).toContain('Folder 2  Target met');
    expect(summary).toContain('Exact keeper recall  1/1');
    expect(summary).not.toMatch(/Day [1-3]|shoot-|\.webp|[a-f0-9]{64}/);
    await window.screenshot({ path: info.outputPath('folder-results.png'), scale: 'css' });
    await window.reload();
    await expect(day(2)).toHaveAttribute('aria-pressed', 'true', { timeout: 20000 });
    await expect(button(expected[1][1])).toHaveAttribute('aria-pressed', 'false');
    await expect(day(1)).toContainText('Over 30% budget');
    await day(3).click();
    await expect(report).toHaveCount(0);
    await expect(dialog.getByText(/rounds down to zero/)).toBeVisible();
    await day(1).click();
    await expect(button(expected[0][1])).toHaveAttribute('aria-pressed', 'true');
    await expect(report).toContainText('Over 30% budget');
    await choose(output);
    window.once('dialog', (message) => message.accept());
    await button('Copy to Folder').click();
    await expect
      .poll(async () => (await fs.readdir(output)).sort())
      .toEqual([expected[0][0], expected[0][1], expected[1][0]].sort());
    await button('New Triage').click();
    await button('Start Triage').click();
    await expect(day(1)).toContainText('Over 30% budget');
    await expect(day(1)).toContainText('2 of 6 to review');
    await expect(button(expected[0][1])).toHaveAttribute('aria-pressed', 'false');
    await expect(dialog.getByText(/Includes earlier reviews/)).toBeVisible();
    await day(2).click();
    await expect(day(2)).toContainText('Target met');
    await day(1).click();
    await button('Review 1 more photo').click();
    await expect(day(1)).toContainText('3 of 6 to review');
    await expect(button(expected[0][2])).toBeVisible();
    expect(errors).toEqual([]);
  } finally {
    await app.close();
  }
});
