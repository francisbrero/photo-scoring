import { test, expect, _electron as electron } from '@playwright/test';
import * as path from 'path';
import * as fs from 'fs/promises';
import { compareInstalled, packagedPath } from './packaged';

// Explicit opt-in. The complete test downloads several GB into a temporary profile.
if (process.env.PHOTO_SCORE_TEST_LOCAL_AI === '1') {
  const weights = process.env.PHOTO_SCORE_TEST_QWEN_DIR;
  const setup = weights ? 'reuse CLI weights' : 'install, interrupt, resume';
  test(`${setup} and review with real local Qwen in a packaged app`, async () => {
    test.setTimeout(2 * 60 * 60 * 1000);
    const info = test.info();
    const home = info.outputPath('profile');
    const folder = info.outputPath('photos');
    await fs.mkdir(home, { recursive: true });
    await fs.mkdir(folder);
    if (weights) {
      // Test removal only on a private copy. Leave the source model untouched.
      const target = path.join(home, '.photo_score/models/Qwen--Qwen3-VL-2B-Instruct');
      await fs.cp(weights, target, { recursive: true, mode: fs.constants.COPYFILE_FICLONE });
    }
    for (const n of [1, 2, 4]) {
      const name = n + '.webp';
      await fs.copyFile(path.resolve('../webapp/public/samples', name), path.join(folder, name));
    }
    const launch = () =>
      electron.launch({
        executablePath: packagedPath(),
        args: [`--user-data-dir=${home}`],
        env: {
          ...process.env,
          HOME: home,
          USERPROFILE: home,
          ...(process.platform === 'darwin' ? { PATH: '/usr/bin:/bin:/usr/sbin:/sbin' } : {}),
          OPENROUTER_API_KEY: '',
          PHOTO_SCORE_API_URL: 'http://127.0.0.1:1',
        },
      });
    let app = await launch();
    try {
      const window = await app.firstWindow();
      await app.evaluate(({ dialog }, dir) => {
        dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
      }, folder);
      await window.getByTitle('Add folder').click({ timeout: 30000 });
      await window.getByLabel('Scoring mode').selectOption('local');
      const issue = window.getByRole('alert');
      if (weights) {
        await window.getByRole('button', { name: 'Set up Local AI' }).click();
      } else {
        await window.getByRole('button', { name: 'Download Local AI' }).click();
        const progress = window.getByLabel('Model download');
        await expect(progress.or(issue)).toBeVisible({ timeout: 15 * 60 * 1000 });
        await expect(issue).toHaveCount(0);
        await expect
          .poll(async () => Number(await progress.getAttribute('value')), { timeout: 180000 })
          .toBeGreaterThan(30_000_000);
        await window.screenshot({ path: info.outputPath('download.png'), scale: 'css' });
        await window.getByRole('button', { name: 'Cancel setup' }).click();
        await window.getByRole('button', { name: 'Resume download' }).click({ timeout: 30000 });
      }
      const ready = window.getByText(/Ready · .* · No uploads/);
      await expect(ready.or(issue)).toBeVisible({ timeout: 90 * 60 * 1000 });
      await expect(ready).toBeVisible();
      await window.getByText('1.webp', { exact: true }).click();
      await window.getByRole('button', { name: 'Score photo' }).click();
      await expect(window.getByText('Local AI · Qwen3-VL 2B')).toBeVisible({ timeout: 600000 });
      await expect(window.locator('dialog section').last().locator('p')).toHaveCount(3);
      await window.screenshot({ path: info.outputPath('qwen.png'), scale: 'css' });
      await window.keyboard.press('Escape');
      await window.getByTitle('Triage Photos').click();
      await expect(window.getByLabel('Triage mode')).toHaveValue('local');
      await compareInstalled(app, window, folder, 'Qwen');
      await window.getByLabel('Number or percentage to keep').fill('2');
      await window.getByRole('button', { name: /Portfolio/ }).click();
      await window.getByRole('button', { name: 'Start Triage' }).click();
      await expect(window.getByText('2 of 2 selected')).toBeVisible({ timeout: 1200000 });
      const picks = await window.locator('dialog button[aria-pressed="true"]').allTextContents();
      expect(picks).toHaveLength(2);
      await window.screenshot({ path: info.outputPath('picks.png'), scale: 'css' });
      const checked = window.locator('dialog button[aria-pressed="true"]');
      const firstPick = await checked.first().getAttribute('aria-label');
      await checked.last().click();
      await expect(window.getByText('1 of 2 selected')).toBeVisible();
      await window.getByRole('button', { name: 'Favorite picks' }).click();
      await expect(window.getByRole('button', { name: 'In favorites' })).toBeDisabled();
      await window.getByRole('button', { name: 'Review scores' }).click();
      await expect(window.getByText('3/3 scored')).toBeVisible();
      await app.close();
      app = await launch();
      const next = await app.firstWindow();
      await expect(next.getByText('3/3 scored')).toBeVisible({ timeout: 30000 });
      await expect(next.getByLabel('Scoring mode')).toHaveValue('local');
      await expect(next.getByText(/Ready · .* · No uploads/)).toBeVisible();
      await next.getByLabel('Filter photos').selectOption('favorites');
      await expect(next.getByText('1 photo', { exact: true })).toBeVisible();
      await expect(next.getByText(firstPick!, { exact: true })).toBeVisible();
      await next.getByLabel('Filter photos').selectOption('all');
      await next.getByText('1.webp', { exact: true }).click();
      await expect(next.getByText('Local AI · Qwen3-VL 2B')).toBeVisible();
      await next.keyboard.press('Escape');
      await next.getByTitle('Triage Photos').click();
      await expect(next.getByLabel('Triage mode')).toHaveValue('library');
      await next.getByLabel('Triage mode').selectOption('local');
      await next.getByLabel('Number or percentage to keep').fill('2');
      await next.getByRole('button', { name: /Portfolio/ }).click();
      await next.getByRole('button', { name: 'Start Triage' }).click();
      await expect(next.getByText('2 of 2 selected')).toBeVisible({ timeout: 10000 });
      expect(await next.locator('dialog button[aria-pressed="true"]').allTextContents()).toEqual(
        picks,
      );
      await next.keyboard.press('Escape');
      await next.getByTitle('Settings').click();
      const settings = next.getByRole('dialog', { name: 'Settings' });
      await settings.getByTitle('Remove Local AI').click();
      await settings.getByRole('button', { name: 'Remove download' }).click();
      await expect(settings.getByRole('button', { name: 'Download Local AI' })).toBeVisible({
        timeout: 60000,
      });
      await next.keyboard.press('Escape');
      await next.getByTitle('Refresh folder').click();
      await expect(next.getByText('3/3 scored')).toBeVisible();
      await next.getByText('1.webp', { exact: true }).click();
      await expect(next.getByText('Local AI · Qwen3-VL 2B')).toBeVisible();
    } finally {
      await app.close();
    }
  });
}
