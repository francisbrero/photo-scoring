import { createHash } from 'crypto';
import * as fs from 'fs/promises';
import * as path from 'path';
import { test, expect } from '@playwright/test';
import { launchDesktop } from './desktop';

test('load a travel edit and run independent 30% tests without personal labels', async () => {
  const info = test.info();
  const root = info.outputPath('profile', '.photo_score', 'examples', 'travel-15');
  const app = await launchDesktop(info);
  try {
    const win = await app.firstWindow();
    const errors: string[] = [];
    win.on('pageerror', error => errors.push(error.message));
    await win.getByRole('button', { name: 'Check my picks' }).click({ timeout: 20000 });
    const modal = win.getByRole('dialog', { name: 'Photo Triage' });
    const button = (name: string) => modal.getByRole('button', { name, exact: true });
    const edit = modal.getByLabel('Travel reference');
    await expect(edit).toHaveValue('primary');
    await button('Load sample trips').click();
    await expect(modal.getByRole('alert')).toContainText('No sample installed');
    await expect(modal.getByText('Choose a folder', { exact: true })).toBeVisible();

    // Identical pixels rank in digest order. Each answer set uses different originals.
    for (const name of ['AI picks', 'Shuffled edit']) {
      await fs.mkdir(path.join(root, name), { recursive: true });
    }
    for (const n of [1, 2]) {
      const folder = path.join(root, 'Photos', 'Trip ' + n);
      await fs.mkdir(folder, { recursive: true });
      const photo = await fs.readFile(path.resolve('../webapp/public/samples/' + n + '.webp'));
      const files = [];
      for (let i = 0; i < 100; i++) {
        const name = n + '-' + i + '.webp';
        const bytes = Buffer.concat([photo, Buffer.from(String(i))]);
        await fs.writeFile(path.join(folder, name), bytes);
        files.push({ name, hash: createHash('sha256').update(bytes).digest('hex') });
      }
      files.sort((a, b) => a.hash.localeCompare(b.hash));
      for (const [i, { name }] of files.entries()) {
        if (i < 10 || i >= 90) {
          const answers = i < 10 ? 'AI picks' : 'Shuffled edit';
          await fs.copyFile(path.join(folder, name), path.join(root, answers, name));
        }
      }
    }

    await edit.selectOption('shuffled');
    await app.evaluate(({ dialog }, folder) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, root);
    await button('Open test folder').click();
    await expect(modal.getByText('Testing against Shuffled edit')).toBeVisible();
    await expect(modal.getByText('Travel test · 2 trips')).toBeVisible();
    await modal.getByTitle('Remove comparison').click();
    await modal.getByText('Check my picks', { exact: true }).click();

    await button('Top 5%').click();
    await modal.getByLabel('Show one per burst first').check();
    await button('Load sample trips').click();
    await expect(modal.getByText('Testing against AI picks')).toBeVisible();
    await expect(modal.getByText('20 matched keepers')).toBeVisible();
    await expect(modal.getByLabel('Rank each folder separately')).toBeChecked();
    await expect(modal.getByLabel('Rank each folder separately')).toBeDisabled();
    await expect(modal.getByLabel('Show one per burst first')).not.toBeChecked();
    await expect(modal.getByLabel('Number or percentage to keep')).toHaveValue('30%');
    await modal.getByLabel('Triage mode').selectOption('quick');
    await expect(modal.getByText('Review 60 of 200', { exact: true })).toBeVisible();
    await expect(modal.getByRole('list', { name: 'Review limits' })).toContainText('30 of 100');
    await button('Start Triage').click();
    const results = modal.getByRole('region', { name: 'Folder results' });
    const trip = (n: number) => results.getByRole('button', { name: new RegExp('^Trip ' + n) });
    await expect(trip(1)).toContainText('Target met', { timeout: 30000 });
    await expect(trip(2)).toContainText('30 of 100 to review');
    await trip(2).click();
    await expect(trip(2)).toContainText('Target met');
    await expect(modal.getByRole('region', { name: 'Keeper test' })).toContainText('10 of 10');
    expect(errors).toEqual([]);
  } finally {
    await app.close();
  }
});
