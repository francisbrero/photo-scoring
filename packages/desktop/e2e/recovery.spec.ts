import * as fs from 'fs/promises';
import * as path from 'path';
import { test, expect } from '@playwright/test';
import { launchDesktop } from './desktop';

test('a first keeper-folder test stays independent through interrupted reloads', async () => {
  const info = test.info();
  const album = info.outputPath('shortlist');
  const keepers = info.outputPath('keepers');
  const copies = info.outputPath('export');
  for (const dir of [album, keepers, copies]) await fs.mkdir(dir, { recursive: true });
  for (let i = 1; i <= 5; i++) {
    const source = path.resolve('../webapp/public/samples', i + '.webp');
    const entry = path.join(album, i + '.webp');
    // CLI shortlists contain links to originals. Windows may require privileges.
    if (process.platform === 'win32') await fs.copyFile(source, entry);
    else await fs.symlink(source, entry);
    if (i === 1) await fs.copyFile(source, path.join(keepers, 'renamed'));
    if (i === 2) await fs.copyFile(source, path.join(keepers, 'second.jfif'));
  }
  const app = await launchDesktop(info);
  const choose = (dir: string) =>
    app.evaluate(({ dialog }, folder) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, dir);
  try {
    const window = await app.firstWindow();
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    await choose(album);
    await window.getByTitle('Add folder').click({ timeout: 20000 });
    await expect(window.getByRole('button', { name: 'Score All (5)' })).toBeEnabled();
    await window.getByTitle('Triage Photos').click();
    await dialog.getByLabel('Triage mode').selectOption('quick');
    await dialog.getByText('Check my picks', { exact: true }).click();
    await choose(keepers);
    await dialog.getByRole('button', { name: 'Choose keeper folder' }).click();
    await expect(dialog.getByText('Testing against keepers')).toBeVisible();
    await expect(dialog.getByText('2 matched keepers')).toBeVisible();
    await expect(dialog.getByRole('status')).toContainText('needs at least 2 of your picks');
    await fs.unlink(path.join(keepers, 'second.jfif'));
    await dialog.getByRole('button', { name: 'Start Triage' }).click();
    await expect(dialog.getByRole('alert')).toContainText('keeper choices changed');
    await dialog.getByRole('button', { name: 'Change folder' }).click();
    await expect(dialog.getByText('1 matched keeper')).toBeVisible();
    const target = dialog.getByLabel('Number or percentage to keep');
    await target.fill('40%');
    await expect(dialog.getByText(/would exceed the 30% limit/)).toBeVisible();
    await target.fill('39.99999999999999999999%');
    await expect(dialog.getByText(/would exceed the 30% limit/)).toHaveCount(0);
    await expect(dialog.getByText('Review 1 of 5', { exact: true })).toBeVisible();

    let starts = 0;
    let lookups = 0;
    window.on('request', (request) => {
      if (request.url().endsWith('/api/triage/start')) starts++;
      if (request.url().endsWith('/api/inference/cached-scores')) lookups++;
    });

    // Wait until scores exist, with the original results request still unsent.
    const results = /\/api\/triage\/[^/]+\/results\?/;
    let resume!: () => void;
    const holding = new Promise<void>((ready) => {
      resume = ready;
    });
    await window.route(
      results,
      async (route) => {
        await holding;
        await route.continue();
      },
      { times: 1 },
    );
    const requested = window.waitForRequest(results);
    await dialog.getByRole('button', { name: 'Start Triage' }).click();
    await requested;
    await window.reload();
    resume();
    const report = dialog.getByRole('region', { name: 'Keeper test' });
    await expect(report).toContainText('of 1 keeper', { timeout: 15000 });
    await expect(report).not.toContainText('Exploratory comparison');
    expect(lookups).toBe(0);
    const pick = dialog.locator('button[aria-pressed="true"]').first();
    const previousName = await pick.getAttribute('aria-label');
    expect(previousName).toMatch(/^[1-5]\.webp$/);
    await pick.click();
    await expect(dialog.getByText('0 of 1 selected')).toBeVisible();
    // Keep the unchecked state through a rename and bind future previews
    // and exports to the current path for the same bytes.
    await fs.rename(path.join(album, previousName!), path.join(album, 'moved.webp'));

    // Interrupt the reconnect itself, followed by a transient network failure.
    const active = /\/api\/triage\/active\?resume=/;
    let reconnect!: () => void;
    const pause = new Promise<void>((ready) => {
      reconnect = ready;
    });
    await window.route(
      active,
      async (route) => {
        await pause;
        await route.continue();
      },
      { times: 1 },
    );
    const pending = window.waitForRequest(active);
    await window.reload();
    await pending;
    await window.route(active, (route) => route.abort(), { times: 1 });
    await window.reload();
    reconnect();
    await expect(dialog.getByText('0 of 1 selected')).toBeVisible({ timeout: 15000 });
    await expect(report).not.toContainText('Exploratory comparison');
    expect(starts).toBe(1);
    expect(lookups).toBe(0);

    const moved = dialog.getByRole('button', { name: 'moved.webp', exact: true });
    await expect(moved).toHaveAttribute('aria-pressed', 'false');
    await moved.click();
    await choose(copies);
    const copied = window.waitForEvent('dialog', { timeout: 5000 });
    window.once('dialog', (message) => message.accept());
    await dialog.getByRole('button', { name: 'Copy to Folder' }).click();
    expect((await copied).message()).toContain('Copied 1');
    const files = await fs.readdir(copies);
    expect(files).toEqual(['moved.webp']);
    expect((await fs.lstat(path.join(copies, files[0]))).isFile()).toBe(true);
    expect(await fs.readFile(path.join(copies, files[0]))).toEqual(
      await fs.readFile(path.join(album, files[0])),
    );

    await dialog.getByTitle('Close triage').click();
    await expect(window.getByText('5/5 scored')).toBeVisible();
    expect(lookups).toBe(1);
    await window.reload();
    await expect(window.getByText('5/5 scored')).toBeVisible();
    await expect(dialog).toHaveCount(0);
  } finally {
    await app.close();
  }
});
