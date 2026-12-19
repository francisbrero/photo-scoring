import { test, expect, _electron as electron } from '@playwright/test';
import * as fs from 'fs/promises';
import * as path from 'path';
import { packagedPath } from './packaged';

// Opt in on a supported Mac. All installation and removal is in a throwaway home.
if (process.env.PHOTO_SCORE_TEST_SIGLIP === '1') {
  test('install SigLIP, rank on Apple silicon and replay offline after removal', async () => {
    test.setTimeout(30 * 60 * 1000);
    const info = test.info();
    const weights = process.env.PHOTO_SCORE_TEST_SIGLIP_DIR;
    const home = info.outputPath('profile');
    const folder = info.outputPath('album');
    const model = path.join(home, '.photo_score/models/siglip-v1');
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
          PATH: '/usr/bin:/bin:/usr/sbin:/sbin',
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
      await dialog.getByLabel('Triage mode').selectOption('apple-siglip');
      await expect(dialog.getByLabel('Number or percentage to keep')).toHaveValue('30%');
      return { window, dialog, panel: dialog.getByRole('region', { name: 'SigLIP setup' }) };
    }

    try {
      const { window, dialog, panel } = await openReview();
      const start = dialog.getByRole('button', { name: 'Start Triage' });
      await expect(start).toBeDisabled();
      await panel
        .getByRole('button', { name: weights ? 'Set up SigLIP' : 'Download SigLIP' })
        .click();
      const ready = panel.getByText('Ready · Apple GPU · No uploads');
      await expect(ready.or(panel.getByRole('alert'))).toBeVisible({ timeout: 20 * 60 * 1000 });
      await expect(ready).toBeVisible();
      await window.screenshot({ path: info.outputPath('ready.png'), scale: 'css' });
      await start.click();
      await expect(dialog.getByText(/Travel editor · SigLIP · 3 of 10 shortlisted/)).toBeVisible({
        timeout: 90000,
      });
      const selections = 'button[aria-pressed="true"]';
      const first = await dialog.locator(selections).allTextContents();
      expect(first).toHaveLength(3);
      await window.screenshot({ path: info.outputPath('siglip.png'), scale: 'css' });
      await app.close();
      app = await launch();
      const next = await openReview();
      await expect(next.panel.getByText('Ready · Apple GPU · No uploads')).toBeVisible();
      await next.window.keyboard.press('Escape');
      await next.window.getByTitle('Settings').click();
      const settings = next.window.getByRole('dialog', { name: 'Settings' });
      await settings.getByTitle('Remove SigLIP').click();
      await settings.getByRole('button', { name: 'Remove SigLIP download' }).click();
      await expect(settings.getByRole('button', { name: 'Download SigLIP' })).toBeVisible({
        timeout: 60000,
      });
      await expect(settings.getByRole('button', { name: 'Download Curator' })).toBeVisible();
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
