import { test, expect, _electron as electron } from '@playwright/test';
import * as fs from 'fs/promises';
import * as path from 'path';
import { compareInstalled, packagedPath } from './packaged';

// Real network setup is opt-in. All runtime, model and removal operations are
// confined to a disposable profile. Use the same CLI weights to test reuse.
if (process.env.PHOTO_SCORE_TEST_CURATOR === '1') {
  const weights = process.env.PHOTO_SCORE_TEST_CURATOR_DIR;
  const setup = weights ? 'reuse CLI weights' : 'install Curator';
  test(`${setup}, rank offline, restart and remove independently of Qwen`, async () => {
    test.setTimeout(30 * 60 * 1000);
    const info = test.info();
    const home = info.outputPath('profile');
    const folder = info.outputPath('album');
    const model = path.join(home, '.photo_score/models/curator-v1');
    await fs.mkdir(home, { recursive: true });
    await fs.mkdir(folder);
    if (weights) {
      await fs.cp(weights, model, { recursive: true, mode: fs.constants.COPYFILE_FICLONE });
    }
    for (let n = 1; n <= 10; n++) {
      const file = n + '.webp';
      await fs.copyFile(path.resolve('../webapp/public/samples', file), path.join(folder, file));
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
    async function openReview() {
      const window = await app.firstWindow();
      await app.evaluate(({ dialog }, dir) => {
        dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
      }, folder);
      await window.getByTitle('Triage Photos').click({ timeout: 30000 });
      const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
      await dialog.getByRole('button', { name: 'Browse' }).click();
      await expect(dialog.getByText('10 distinct photos')).toBeVisible();
      await dialog.getByLabel('Triage mode').selectOption('curator');
      await expect(dialog.getByLabel('Number or percentage to keep')).toHaveValue('30%');
      return { window, dialog, panel: dialog.getByRole('region', { name: 'Curator setup' }) };
    }

    try {
      const { window, dialog, panel } = await openReview();
      const start = dialog.getByRole('button', { name: 'Start Triage' });
      await expect(start).toBeDisabled();
      await panel
        .getByRole('button', { name: weights ? 'Set up Curator' : 'Download Curator' })
        .click();
      const ready = panel.getByText('Ready · CPU · No uploads');
      const issue = panel.getByRole('alert');
      if (!weights) {
        const progress = panel.getByLabel('Curator download');
        await expect(progress.or(ready).or(issue)).toBeVisible({ timeout: 10 * 60 * 1000 });
        if (await progress.isVisible()) {
          await window.screenshot({ path: info.outputPath('download.png'), scale: 'css' });
          await expect
            .poll(
              async () =>
                !(await progress.isVisible()) || Number(await progress.getAttribute('value')) > 0,
              { timeout: 180000 },
            )
            .toBeTruthy();
          if (await progress.isVisible()) {
            await panel.getByRole('button', { name: 'Cancel Curator setup' }).click();
            await panel
              .getByRole('button', { name: /Resume Curator download|Set up Curator/ })
              .click({ timeout: 30000 });
          }
        }
      }
      await expect(ready.or(issue)).toBeVisible({ timeout: 15 * 60 * 1000 });
      await expect(ready).toBeVisible();
      await window.screenshot({ path: info.outputPath('ready.png'), scale: 'css' });
      await compareInstalled(app, window, folder, 'Curator');
      await start.click();
      await expect(dialog.getByText('3 of 3 selected')).toBeVisible({ timeout: 120000 });
      const selections = 'button[aria-pressed="true"]';
      const first = await dialog.locator(selections).allTextContents();
      expect(first).toHaveLength(3);
      await expect(dialog.getByText('Review scores')).toHaveCount(0);
      await window.screenshot({ path: info.outputPath('curator.png'), scale: 'css' });
      await app.close();
      app = await launch();
      const next = await openReview();
      await expect(next.panel.getByText('Ready · CPU · No uploads')).toBeVisible();
      await next.dialog.getByRole('button', { name: 'Start Triage' }).click();
      await expect(next.dialog.getByText('3 of 3 selected')).toBeVisible({ timeout: 10000 });
      expect(await next.dialog.locator(selections).allTextContents()).toEqual(first);
      if (process.platform === 'darwin') {
        await next.dialog.getByRole('button', { name: 'New Triage' }).click();
        if (await next.dialog.locator('option[value="apple"]').count()) {
          await next.dialog.getByLabel('Triage mode').selectOption('apple-editor');
          await expect(next.dialog.getByText(/trained on blind AI picks/)).toBeVisible();
          await expect(next.panel.getByText('Ready · CPU · No uploads')).toBeVisible();
          await next.dialog.getByRole('button', { name: 'Start Triage' }).click();
          await expect(next.dialog.getByText('3 of 3 selected')).toBeVisible({ timeout: 30000 });
          await expect(next.dialog.getByText(/Travel editor · 3 of 10 shortlisted/)).toBeVisible();
          await next.window.screenshot({ path: info.outputPath('editor.png'), scale: 'css' });
        }
      }
      await next.window.keyboard.press('Escape');
      await next.window.getByTitle('Settings').click();
      const settings = next.window.getByRole('dialog', { name: 'Settings' });
      await settings.getByTitle('Remove Curator').click();
      await settings.getByRole('button', { name: 'Remove Curator download' }).click();
      await expect(settings.getByRole('button', { name: 'Download Curator' })).toBeVisible({
        timeout: 60000,
      });
      await expect(settings.getByRole('button', { name: 'Download Local AI' })).toBeVisible();
      await expect(fs.access(model)).rejects.toThrow();
      await next.window.keyboard.press('Escape');
      const saved = await openReview();
      await saved.dialog.getByRole('button', { name: 'Use saved reviews' }).click();
      await expect(saved.dialog.getByText('3 of 3 selected')).toBeVisible({ timeout: 10000 });
      expect(await saved.dialog.locator(selections).allTextContents()).toEqual(first);
      await expect(fs.access(model)).rejects.toThrow();
    } finally {
      await app.close();
    }
  });
}
