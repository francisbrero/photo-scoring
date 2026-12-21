import { expect, test } from '@playwright/test';
import { createHash } from 'node:crypto';
import * as fs from 'node:fs/promises';
import { join } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { launchDesktop } from './desktop';

test('Saved only survives restart and never fills in a missing review', async () => {
  const info = test.info();
  const album = info.outputPath('album');
  await fs.mkdir(album);
  const first = await launchDesktop(info);
  const ids: string[] = [];
  try {
    const window = await first.firstWindow();
    const toggle = window.getByRole('switch', { name: 'Saved only' });
    await expect(toggle).toBeEnabled({ timeout: 20000 });
    if (process.env.PHOTO_SCORE_TEST_HIDDEN === '1') {
      expect(await first.evaluate(({ BrowserWindow }) =>
        BrowserWindow.getAllWindows().every((win) => !win.isVisible() && !win.isFocused()),
      )).toBe(true);
    }
    await expect(toggle).not.toBeChecked();
    await toggle.click();
    await expect(toggle).toBeChecked();
    // Two flat test images, with no samples, downloads or model calls.
    for (const level of [45, 205]) {
      const encoded = await first.evaluate(({ nativeImage }, value) => {
        const bitmap = Buffer.alloc(40 * 40 * 4, value);
        for (let i = 3; i < bitmap.length; i += 4) bitmap[i] = 255;
        return nativeImage.createFromBitmap(bitmap, { width: 40, height: 40 }).toPNG().toString('base64');
      }, level);
      const bytes = Buffer.from(encoded, 'base64');
      ids.push(createHash('sha256').update(bytes).digest('hex'));
      await fs.writeFile(join(album, `frame-${level}.png`), bytes);
    }
    await first.evaluate(({ dialog }, folder) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, album);
    await window.getByTitle('Add folder').click();
    await expect(window.getByText('0/2 scored')).toBeVisible();
    await expect(window.getByText(/2 of 2 missing/)).toBeVisible();
    await expect(window.getByRole('button', { name: /Score All/ })).toHaveCount(0);
  } finally {
    await first.close();
  }

  const db = new DatabaseSync(info.outputPath('profile', '.photo_score', 'cache.db'));
  const insert = db.prepare(
    'INSERT INTO inference_results (image_id,model_name,model_version,raw_response,created_at) VALUES (?,?,?,?,?)',
  );
  const save = (id: string) => insert.run(
    id, 'local/qwen3-vl-2b-instruct', 'local-review-v5',
    JSON.stringify({
      composition: 0.6, subject_strength: 0.7, visual_appeal: 0.8, sharpness: 0.5,
      exposure_balance: 0.6, noise_level: 0.7,
      description: 'Grey frame', critique: 'Calm tones', tip: 'Add contrast',
    }),
    '2026-03-04T12:00:00',
  );
  save(ids[0]);

  const app = await launchDesktop(info);
  try {
    const window = await app.firstWindow();
    const reviews: string[] = [];
    const jobs: Record<string, unknown>[] = [];
    window.on('request', (request) => {
      if (request.method() !== 'POST') return;
      const path = new URL(request.url()).pathname;
      if (path.startsWith('/api/inference/') && !path.endsWith('/cached-scores')) reviews.push(path);
      if (path === '/api/triage/start') jobs.push(request.postDataJSON());
    });
    const toggle = window.getByRole('switch', { name: 'Saved only' });
    await expect(toggle).toBeChecked({ timeout: 20000 });
    await expect(window.getByText('0/2 scored')).toBeVisible({ timeout: 20000 });
    await window.getByLabel('Scoring mode').selectOption('local');
    await expect(window.getByText('1 reused', { exact: true })).toBeVisible();
    await expect(window.getByRole('button', { name: 'Score frame-205.png' })).toHaveCount(0);
    await window.getByText('frame-205.png', { exact: true }).click();
    await expect(window.getByRole('button', { name: 'Score photo' })).toBeDisabled();
    await window.keyboard.press('Escape');
    await expect(window.getByTitle('Export visible scores to CSV')).toBeDisabled();
    await window.getByLabel('Filter photos').selectOption('scored');
    const exported = info.outputPath('partial.csv');
    await app.evaluate(({ session }, file) => {
      session.defaultSession.once('will-download', (_event, item) => item.setSavePath(file));
    }, exported);
    await window.getByTitle('Export visible scores to CSV').click();
    await expect.poll(() => fs.readFile(exported, 'utf8').catch(() => '')).toContain('frame-45.png');
    expect(await fs.readFile(exported, 'utf8')).not.toContain('frame-205.png');
    await window.getByLabel('Filter photos').selectOption('all');
    await expect(window.getByRole('button', { name: /Score All/ })).toHaveCount(0);
    await window.screenshot({ path: info.outputPath('saved-only.png'), scale: 'css' });
    await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setSize(800, 640));
    await expect.poll(() => window.evaluate(() => globalThis.innerWidth)).toBe(800);
    const banner = window.getByRole('banner');
    expect(await banner.evaluate((bar) => bar.scrollWidth - bar.clientWidth)).toBe(0);
    await window.screenshot({ path: info.outputPath('saved-narrow.png'), scale: 'css' });
    await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setSize(1400, 850));

    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    await window.getByTitle('Triage Photos').click();
    await dialog.getByLabel('Triage mode').selectOption('local');
    await expect(dialog.getByRole('button', { name: 'Start Triage' })).toHaveCount(0);
    await expect(dialog.locator('option[value="openrouter"]')).toBeDisabled();
    const useSaved = dialog.getByRole('button', { name: 'Use saved reviews' });
    await expect(useSaved).toBeEnabled();
    await window.screenshot({ path: info.outputPath('saved-triage.png'), scale: 'css' });
    await useSaved.click();
    await expect(dialog.getByRole('alert')).toContainText('Some saved reviews are missing');
    expect(jobs[0]).toMatchObject({ mode: 'local', saved_only: true, include_builtins: false });
    await dialog.getByTitle('Close triage').click();

    // Simulate another process completing its review after an interruption.
    save(ids[1]);
    const snapshot = () => db.prepare('SELECT * FROM inference_results ORDER BY image_id').all();
    const original = snapshot();
    await window.getByTitle('Refresh folder').click();
    await expect(window.getByText('2 reused', { exact: true })).toBeVisible();
    await expect(window.getByTitle('Export visible scores to CSV')).toBeEnabled();
    await window.getByTitle('Triage Photos').click();
    await expect(dialog.getByLabel('Triage mode')).toHaveValue('library');
    await useSaved.click();
    await expect(dialog.getByText('1 of 1 selected')).toBeVisible({ timeout: 15000 });
    expect(jobs[1]).toMatchObject({ mode: 'library', saved_only: true });
    await dialog.getByTitle('Close triage').click();
    await window.getByLabel('Scoring mode').selectOption('quick');
    await expect(window.getByText(/2 of 2 missing/)).toBeVisible();
    await toggle.click();
    await expect(window.getByRole('button', { name: 'Score All (2)' })).toBeEnabled();
    expect(reviews).toEqual([]);
    expect(snapshot()).toEqual(original);
    expect(db.prepare('SELECT * FROM normalized_attributes').all()).toEqual([]);
  } finally {
    db.close();
    await app.close();
  }
});
