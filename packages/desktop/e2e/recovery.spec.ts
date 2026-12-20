import { execFileSync } from 'node:child_process';
import * as fs from 'fs/promises';
import * as path from 'path';
import { test, expect } from '@playwright/test';
import { launchDesktop } from './desktop';

test('a delivered keeper test can count extras and save a summary after an engine restart', async () => {
  const info = test.info();
  test.skip(info.project.name !== 'packaged' || process.platform !== 'darwin');
  const keepers = info.outputPath('keepers');
  const samples = path.resolve('../webapp/public/samples');
  await fs.mkdir(keepers, { recursive: true });
  await fs.copyFile(path.join(samples, '1.webp'), path.join(keepers, 'one.webp'));
  const app = await launchDesktop(info);
  const choose = (directory: string) =>
    app.evaluate(({ dialog }, folder) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, directory);
  try {
    const window = await app.firstWindow();
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    const button = (name: string) => dialog.getByRole('button', { name, exact: true });
    let runs = 0;
    window.on('request', (req) => {
      if (req.url().endsWith('/api/triage/start')) runs++;
    });
    await choose(samples);
    await window.getByRole('button', { name: 'Check my picks' }).click({ timeout: 20000 });
    await dialog.getByLabel('Triage mode').selectOption('quick');
    await button('Browse').click();
    await expect(dialog.getByText('10 distinct photos')).toBeVisible();
    await choose(keepers);
    await button('Choose keeper folder').click();
    await expect(dialog.getByText('1 matched keeper')).toBeVisible();
    const compare = dialog.getByLabel(/Compare with Apple Vision/);
    if (await compare.count()) await compare.uncheck();
    await dialog.getByLabel('Number or percentage to keep').fill('1');
    await button('Start Triage').click();
    const preview = dialog.locator('button[aria-pressed="true"] img').first();
    await expect(preview).toBeVisible({ timeout: 20000 });
    const src = await preview.evaluate((img: HTMLImageElement) => img.src);
    const port = new URL(src).port;
    expect(port).toMatch(/^\d+$/);
    await button('Review 1 more photo').click();
    const count = dialog.getByText(/Including extra frames opened/);
    await expect(count).toContainText('2 of 10');

    // Only signal the exact packaged engine launched by our private Electron
    // instance. Verify its parent, full executable path and live preview port.
    const parent = app.process().pid;
    const resources = await app.evaluate(() => process.resourcesPath);
    const expected = path.join(resources, 'sidecar/sidecar') + ' --port ' + port + ' --host 127.0.0.1';
    const children = execFileSync('/usr/bin/pgrep', ['-P', String(parent)], { encoding: 'utf8' });
    const processes = execFileSync('/bin/ps', [
      '-ww', '-p', children.trim().split(/\s+/).join(','), '-o', 'pid=,ppid=,command=',
    ], { encoding: 'utf8' });
    const matches = processes.split('\n')
      .map((row) => row.trim().match(/^(\d+)\s+(\d+)\s+(.+)$/))
      .filter((match) => match && Number(match[2]) === parent && match[3] === expected);
    expect(matches).toHaveLength(1);
    process.kill(Number(matches[0]![1]), 'SIGTERM');
    await expect(preview).not.toHaveAttribute('src', src, { timeout: 20000 });
    await expect.poll(() => preview.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
    await button('Review 1 more photo').click();
    await expect(count).toContainText('3 of 10');
    const snapshot = info.outputPath('recovered.txt');
    await app.evaluate(({ session }, file) => {
      session.defaultSession.once('will-download', (_event, item) => item.setSavePath(file));
    }, snapshot);
    await button('Save test summary').click();
    await expect.poll(() => fs.readFile(snapshot, 'utf8').catch(() => '')).toContain(
      'Initial shortlist  1. Requested slots 1. Extra photos 2.',
    );
    const saved = await fs.readFile(snapshot, 'utf8');
    expect(saved).toContain('Review  3/10 photos (30.0%). Limit 3.');
    expect(saved).toContain('Initial previews  loaded');
    expect(saved).not.toMatch(/Exploratory|\.webp|[a-f0-9]{64}/);
    expect(runs).toBe(1);
  } finally {
    await app.close();
  }
});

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
