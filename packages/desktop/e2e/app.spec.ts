import { release } from 'os';
import { test, expect } from '@playwright/test';
import * as path from 'path';
import * as fs from 'fs/promises';
import { launchDesktop } from './desktop';

test('Check my picks stays in the toolbar when the library reopens', async () => {
  const info = test.info();
  const first = await launchDesktop(info);
  try {
    const window = await first.firstWindow();
    const version = await first.evaluate(({ app }) => app.getVersion());
    await expect(window.getByRole('banner').getByText('v' + version, { exact: true })).toBeVisible();
    await first.evaluate(({ dialog }, folder) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, path.resolve('../webapp/public/samples'));
    const shortcut = window.getByRole('banner').getByRole('button', { name: 'Check my picks' });
    await expect(shortcut).toBeEnabled({ timeout: 20000 });
    await window.getByTitle('Add folder').click();
    await expect(window.getByText('0/10 scored')).toBeVisible();
    await expect(shortcut).toBeEnabled();
    // An uninstalled model selected in the library must not block a test.
    await window.getByLabel('Scoring mode').selectOption('local');
    await expect(shortcut).toBeEnabled();
  } finally {
    await first.close();
  }

  const app = await launchDesktop(info);
  try {
    const window = await app.firstWindow();
    await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setSize(800, 600));
    await expect(window.getByText('0/10 scored')).toBeVisible({ timeout: 20000 });
    await expect(window.getByLabel('Scoring mode')).toHaveValue('local');
    const shortcut = window.getByRole('banner').getByRole('button', { name: 'Check my picks' });
    await expect(shortcut).toBeInViewport({ ratio: 1 });
    await shortcut.click();
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    await expect(dialog.getByText('10 distinct photos')).toBeVisible();
    await expect(dialog.getByLabel('Triage mode')).toHaveValue(/^(apple|quick)$/);
    await expect(dialog.getByRole('button', { name: 'Start Triage' })).toBeDisabled();
    const blind = dialog.getByRole('button', { name: 'Blind review' });
    const folder = dialog.getByRole('button', { name: 'Choose keeper folder' });
    for (const button of [blind, folder]) {
      await expect(button).toBeInViewport({ ratio: 1 });
      await expect(button).toBeEnabled();
    }
    await window.screenshot({ path: info.outputPath('restored-picks.png'), scale: 'css' });
    await blind.click();
    await expect(dialog.getByRole('heading', { name: 'Blind review' })).toBeVisible();
    await expect(dialog.getByText(/Previously ranked on this device/)).toHaveCount(0);
    const button = (name: string) => dialog.getByRole('button', { name, exact: true });
    await button('Keep').click();
    for (let i = 1; i < 10; i++) await button('Pass').click();
    await button('Seal choices').click();
    await expect(dialog.getByText('Testing against 1 sealed keeper')).toBeVisible();
    const picker = dialog.getByLabel('Triage mode');
    for (const mode of ['local', 'curator']) {
      await picker.selectOption(mode);
      await expect(button('Start Triage')).toBeDisabled();
      await expect(dialog.getByLabel(/Compare with Quick estimates/)).toHaveCount(0);
      const [request] = await Promise.all([
        window.waitForRequest(
          (req) => req.method() === 'POST' && req.url().endsWith('/api/triage/start'),
        ),
        button('Use saved reviews').click(),
      ]);
      expect(request.postDataJSON()).toMatchObject({
        mode,
        saved_only: true,
        check_blind: true,
        include_builtins: false,
        include_curator: false,
        include_qwen: false,
      });
      await expect(dialog.getByRole('alert')).toContainText('Some saved reviews are missing');
    }

    await picker.selectOption('quick');
    await button('Start Triage').click();
    await expect(dialog.getByText('3 of 3 selected')).toBeVisible({ timeout: 15000 });
    await dialog.getByTitle('Close triage').click();
    await expect(window.getByLabel('Scoring mode')).toHaveValue('local');
    await window.reload();
    await expect(window.getByText('0/10 scored')).toBeVisible({ timeout: 20000 });
    await expect(window.getByLabel('Scoring mode')).toHaveValue('local');
  } finally {
    await app.close();
  }
});

test('a scored folder shortlists exactly the library order, including custom weights', async () => {
  const info = test.info();
  const app = await launchDesktop(info);
  try {
    const window = await app.firstWindow();
    await app.evaluate(({ dialog }, folder) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, path.resolve('../webapp/public/samples'));
    await window.getByTitle('Add folder').click({ timeout: 20000 });
    await window.getByRole('button', { name: 'Score All (10)' }).click();
    await expect(window.getByText('10/10 scored')).toBeVisible({ timeout: 20000 });
    const triage = window.getByRole('dialog', { name: 'Photo Triage' });
    const orders = [];
    for (const weight of [60, 0]) {
      if (weight === 0) {
        await window.getByRole('button', { name: 'Weights' }).click();
        await window.getByLabel('Aesthetic weight').press('Home');
        await expect(window.getByText('Technical 100%')).toBeVisible();
      }
      const cards = window.locator('main button[title]:has(img)');
      const expected = await cards.evaluateAll((items) => items.map((card) => card.getAttribute('title')));
      const scores = await cards.locator('data').allTextContents();
      const values = await cards.locator('data').evaluateAll((items) =>
        items.map((item) => item.getAttribute('value')),
      );
      expect(expected).toHaveLength(10);
      expect(scores).toHaveLength(10);
      expect(values.every((value) => value && Number.isFinite(Number(value)))).toBe(true);
      expect(scores[0]).toMatch(/^\d+\.\d$/);
      orders.push(expected);
      await window.getByTitle('Triage Photos').click();
      await expect(triage.getByLabel('Triage mode')).toHaveValue('library');
      await expect(triage.getByText(/Highest scores first/)).toContainText(weight + '% aesthetic');
      await triage.getByRole('button', { name: 'Top 5%' }).click();
      await expect(triage.getByLabel('Triage mode')).toHaveValue('library');
      const picks = triage.locator('button[aria-pressed][aria-label]');
      // Check the whole order as well as a shorter prefix. A rounded score or
      // a cutoff-dependent rerank can otherwise hide differences below the fold.
      for (const count of [10, 3]) {
        if (count === 10) {
          await triage.getByLabel('Number or percentage to keep').fill('10');
        } else {
          await triage.getByRole('button', { name: 'New Triage' }).click();
          await triage.getByRole('button', { name: 'Top 30%' }).click();
        }
        await triage.getByRole('button', { name: 'Start Triage' }).click();
        await expect(triage.getByText(`${count} of ${count} selected`)).toBeVisible({ timeout: 20000 });
        const names = await picks.evaluateAll((items) => items.map((c) => c.getAttribute('aria-label')));
        const ratings = picks.locator('data');
        expect(names).toEqual(expected.slice(0, count));
        expect(await ratings.allTextContents()).toEqual(scores.slice(0, count));
        expect(await ratings.evaluateAll((items) => items.map((item) => item.getAttribute('value'))))
          .toEqual(values.slice(0, count));
      }
      const overlap = triage.getByRole('region', { name: 'Library comparison' });
      await expect(overlap).toHaveCount(0);
      if (weight === 60) {
        await triage.getByRole('button', { name: 'New Triage' }).click();
        await triage.getByLabel('Triage mode').selectOption('quick');
        await triage.getByRole('button', { name: /Technical quality/ }).click();
        await triage.getByRole('button', { name: 'Start Triage' }).click();
        await expect(overlap).toBeVisible({ timeout: 15000 });
        const names = await picks.evaluateAll((items) => items.map((c) => c.getAttribute('aria-label')));
        const shared = names.filter((name) => expected.slice(0, 3).includes(name)).length;
        expect(shared).toBeLessThan(3);
        await expect(overlap).toContainText(`${shared} of 3 also in the top 3 by library score`);
        await overlap.getByRole('button', { name: 'Show library ranks' }).click();
        for (const [index, name] of names.entries()) {
          const pos = expected.indexOf(name);
          await expect(picks.nth(index)).toHaveAccessibleDescription(
            `Library rank ${pos + 1}, score ${scores[pos]}`,
          );
        }
        await picks.first().click();
        await expect(triage.getByText('2 of 3 selected')).toBeVisible();
        await expect(overlap).toContainText(`${shared} of 3 also in the top 3 by library score`);
        await overlap.getByRole('button', { name: 'Hide library ranks' }).click();
        await expect(triage.getByText(/^Library #/)).toHaveCount(0);
      }
      if (weight === 0) {
        await window.reload();
        await expect(triage.getByText('3 of 3 selected')).toBeVisible({ timeout: 20000 });
        await expect(triage.getByText(/0% aesthetic \/ 100% technical/)).toBeVisible();
        await picks.first().click();
        const check = triage.getByRole('button', { name: 'Check my picks' });
        await check.click();
        await expect(triage.getByText(/new picks here are exploratory/)).toBeVisible();
        await triage.getByRole('button', { name: 'Back to shortlist' }).click();
        await expect(triage.getByText('2 of 3 selected')).toBeVisible();
        await check.click();
        await triage.getByRole('button', { name: 'Set up comparison' }).click();
        await expect(triage.getByLabel('Triage mode')).toHaveValue('library');
        await expect(triage.getByRole('button', { name: 'Top 30%' })).toHaveAttribute('aria-pressed', 'true');
        await expect(triage.getByRole('button', { name: 'Start Triage' })).toBeDisabled();
        await triage.getByRole('button', { name: 'Blind review' }).click();
        await expect(triage.getByText(/Previously ranked on this device/)).toBeVisible();
        await triage.getByRole('button', { name: 'Back to triage' }).click();
      }
      await triage.getByTitle('Close triage').click();
      await expect(window.getByText('10/10 scored')).toBeVisible();
    }
    expect(orders[0]).not.toEqual(orders[1]);
  } finally {
    await app.close();
  }
});

test('Travel highlights spreads a small edit across scenes and reports exact picks', async () => {
  test.skip(process.platform !== 'darwin' || parseInt(release()) < 24, 'Requires Apple Vision');
  const info = test.info();
  const folder = info.outputPath('travel');
  const reference = info.outputPath('keepers');
  await fs.mkdir(folder);
  await fs.mkdir(reference);
  for (let scene = 1; scene <= 4; scene++) {
    const bytes = await fs.readFile(path.resolve('../webapp/public/samples', scene + '.webp'));
    // Distinct files with identical pixels must not take both slots.
    for (let i = 0; i < 10; i++) {
      await fs.writeFile(
        path.join(folder, scene + '-' + i + '.webp'),
        Buffer.concat([bytes, Buffer.from([i])]),
      );
    }
  }
  await fs.copyFile(path.join(folder, '1-0.webp'), path.join(reference, 'keeper.webp'));
  const app = await launchDesktop(info);
  try {
    const window = await app.firstWindow();
    await app.evaluate(({ dialog }, folders) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folders.shift()!] });
    }, [folder, reference]);
    await window.getByTitle('Add folder').click({ timeout: 20000 });
    await expect(window.getByText('0/40 scored')).toBeVisible();
    await window.getByTitle('Triage Photos').click();
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    const button = (name: string) => dialog.getByRole('button', { name, exact: true });
    await expect(dialog.getByText('40 distinct photos')).toBeVisible();
    await expect(dialog.getByLabel('Triage mode')).toHaveValue('apple-highlights');
    await expect(dialog.getByText(/The first 5% favors different scenes/)).toBeVisible();
    await button('Top 5%').click();
    await dialog.getByText('Check my picks', { exact: true }).click();
    await button('Choose keeper folder').click();
    await expect(dialog.getByLabel(/Compare with Quick estimates/)).toBeChecked();
    await button('Start Triage').click();
    await expect(dialog.getByText('2 of 2 selected')).toBeVisible({ timeout: 30000 });
    const picks = dialog.locator('button[aria-pressed][aria-label$=".webp"]');
    const files = await picks.evaluateAll((cards) => cards.map((c) => c.getAttribute('aria-label')!));
    expect(new Set(files.map((file) => file.split('-')[0])).size).toEqual(2);
    const siblings = button('9 similar frames');
    await expect(siblings).toHaveCount(2);
    await siblings.first().click();
    await expect(dialog.getByText('Compare similar frames')).toBeVisible();
    await expect(dialog.getByText(/Including extra frames opened/)).toContainText('11 of 40');
    await button('Close comparison').click();
    await button('Compare saved rankings').click();
    const table = dialog.getByRole('table', { name: 'Saved rankings' });
    await expect(table).toContainText('Travel highlights');
    await expect(table).toContainText('Apple Vision');
    await button('Explore results').click();
    const frame = window.frameLocator('iframe[title="Selection results"]');
    await expect(frame.locator('#personalMethod')).toHaveText('Travel highlights');
    await window.getByRole('button', { name: 'Close report' }).click();
    // The comparison filled the Quick library. Starting another setup must
    // not lose the refresh when we close the dialog.
    await button('New Triage').click();
    await dialog.getByTitle('Close triage').click();
    await expect(window.getByText('40/40 scored')).toBeVisible({ timeout: 15000 });
    await expect(window.getByLabel('Scoring mode')).toHaveValue('quick');
    await window.getByTitle('Triage Photos').click();
    await expect(dialog.getByLabel('Triage mode')).toHaveValue('library');
  } finally {
    await app.close();
  }
});

test('desktop opens a folder, scores locally and shows the full review', async () => {
  const info = test.info();
  const folder = info.outputPath('photos');
  await fs.mkdir(folder);
  await fs.copyFile(
    path.resolve('../webapp/public/samples/1.webp'),
    path.join(folder, 'test.webp'),
  );
  const packaged = info.project.name === 'packaged';
  const development = info.project.name === 'development';
  const app = await launchDesktop(info);
  try {
    expect(await app.evaluate(({ app }) => app.isPackaged)).toBe(packaged);
    await app.evaluate(({ dialog }, selected) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [selected] });
    }, folder);
    const window = await app.firstWindow();
    const rendererErrors: string[] = [];
    window.on('pageerror', (error) => rendererErrors.push(error.message));
    await expect(window).toHaveTitle(/Photo Scorer/);
    expect(new URL(window.url()).protocol).toBe(development ? 'http:' : 'file:');
    await expect(window.getByText('Library', { exact: true })).toBeVisible({ timeout: 20000 });
    await window
      .locator('main img')
      .first()
      .evaluate((img) => (img as HTMLImageElement).decode());
    await window.screenshot({ path: info.outputPath('welcome.png'), scale: 'css' });
    await window.getByRole('button', { name: 'Create shortlist' }).click();
    await expect(window.getByLabel('Number or percentage to keep')).toHaveValue('30%');
    await expect(window.getByRole('button', { name: 'Blind review' })).toBeHidden();
    await window.keyboard.press('Escape');
    await window.getByTitle('Settings').click();
    await expect(window.getByRole('dialog', { name: 'Settings' })).toBeVisible();
    // Development uv can run an Intel interpreter even on Apple silicon.
    // A packaged app ships a sidecar of its own architecture.
    const download = window.getByRole('button', { name: 'Download Local AI' });
    const mac = process.platform === 'darwin';
    const compatibleBuild =
      !mac ||
      (packaged &&
        parseInt(release()) >= 23 &&
        (await app.evaluate(() => process.arch)) === 'arm64');
    const qwenSetup = compatibleBuild
      ? download
      : download.or(window.getByText(/^Qwen requires .*macOS 14 or later/));
    await expect(qwenSetup).toBeVisible();
    const settings = window.getByRole('dialog', { name: 'Settings' });
    const visionDownload = settings.getByRole('button', { name: 'Download Qwen Vision' });
    const unsupported = settings.getByText(/^Qwen Vision requires native Apple silicon/);
    await expect(visionDownload.or(unsupported)).toBeVisible();
    const visionSupported = await visionDownload.isVisible();
    if (packaged) expect(visionSupported).toBe(mac && compatibleBuild && parseInt(release()) >= 24);
    const sceneSetup = settings.getByRole('region', { name: 'Scene models setup' });
    if (visionSupported) {
      await expect(sceneSetup).toContainText('1.87 GB');
      await expect(sceneSetup.getByRole('button', { name: 'Download Scene models' })).toBeEnabled();
    } else {
      await expect(sceneSetup).toContainText('Scene models require native Apple silicon');
    }
    await settings.getByRole('button', { name: 'Selection benchmarks' }).click();
    const report = window.getByRole('dialog', { name: 'Offline selection report' });
    await expect(report).toBeVisible();
    await window.keyboard.press('Escape');
    await expect(report).toHaveCount(0);
    await expect(window.getByLabel('OpenRouter API key')).toBeVisible();
    await window.keyboard.press('Escape');
    const port = await window.evaluate(() => globalThis.window.electron.sidecar.getPort());
    const external = await window.request.get(`http://127.0.0.1:${port}/api/photos/discover`);
    expect(external.status()).toBe(403);
    await window.getByTitle('Add folder').click();
    expect(rendererErrors).toEqual([]);
    await expect(window.getByLabel('Scoring mode')).toHaveValue('quick');
    await window.getByTitle('Triage Photos').click();
    const triage = window.getByRole('dialog', { name: 'Photo Triage' });
    const picker = triage.getByLabel('Triage mode');
    if (visionSupported) {
      // A failed refresh must not hide the mode or show stale setup actions.
      await window.route('**/api/qwen-vision', (route) => route.abort(), { times: 1 });
      await window.evaluate(() => globalThis.window.dispatchEvent(new Event('focus')));
      await picker.selectOption('apple-siglip-qwen');
      await expect(triage.getByRole('region', { name: 'SigLIP setup' })).toContainText('1.72 GB');
      const qwen = triage.getByRole('region', { name: 'Qwen Vision setup' });
      await qwen.getByRole('button', { name: 'Try again' }).click();
      await expect(qwen).toContainText('1.78 GB');
      await expect(triage.getByRole('button', { name: 'Start Triage' })).toBeDisabled();
      await expect(triage.getByRole('button', { name: 'Download Local AI' })).toHaveCount(0);
      const results = triage.getByText('How it did on 23 trips');
      await results.click();
      await expect(triage.getByText(/184 of 230 independent AI/)).toContainText('49 of their 115');
      await results.click();
      await window.screenshot({ path: info.outputPath('travel-models.png'), scale: 'css' });
      await triage.getByRole('button', { name: 'Use saved reviews' }).click();
      await expect(triage.getByRole('alert')).toContainText('Some saved reviews are missing');
      await expect(triage.getByRole('button', { name: 'Download Qwen Vision' })).toBeEnabled();
      await picker.selectOption('apple-scenes');
      await expect(picker.locator('option:checked')).toHaveText('Travel editor · Scene coverage');
      await expect(triage.getByText(/Keeps the first 15%/)).toBeVisible();
      await expect(results).toHaveCount(0);
      const replayButton = triage.getByRole('button', { name: 'Replay 91 trips' });
      const replay = window.frameLocator('iframe[title="Selection results"]');
      // Escape must finish in the focused report without closing the outer dialog.
      for (let attempt = 0; attempt < 3; attempt++) {
        await replayButton.click();
        await expect(replay.locator('#hits')).toContainText('770 of 910');
        await replay.getByRole('button', { name: /Saved edit · Shuffled/ }).click();
        if (attempt === 0) {
          await window.keyboard.down('Escape');
          await expect(report).toBeVisible();
          await window.keyboard.up('Escape');
        } else {
          await window.keyboard.press('Escape');
        }
        await expect(report).toHaveCount(0);
        await expect(replayButton).toBeFocused();
        await expect(picker).toHaveValue('apple-scenes');
      }
      const scenes = triage.getByRole('region', { name: 'Scene models setup' });
      await expect(scenes).toContainText('1.87 GB');
      await expect(triage.getByRole('button', { name: /^Download / })).toHaveCount(3);
      await expect(triage.getByRole('button', { name: 'Start Triage' })).toBeDisabled();
      await window.screenshot({ path: info.outputPath('scene-models.png'), scale: 'css' });
      // Returning from an embedded report can also refresh model status on focus.
      // Keep checks unavailable until the saved-only attempt has finished.
      const sceneStatus = '**/api/scene-models';
      await window.route(sceneStatus, (route) => route.abort());
      await window.evaluate(() => globalThis.window.dispatchEvent(new Event('focus')));
      await expect(scenes.getByRole('button', { name: 'Try again' })).toBeVisible();
      await triage.getByRole('button', { name: 'Use saved reviews' }).click();
      await expect(triage.getByText(/Some saved reviews are missing/)).toBeVisible();
      await window.unroute(sceneStatus);
      await scenes.getByRole('button', { name: 'Try again' }).click();
      await expect(scenes).toContainText('1.87 GB');
      await triage.getByRole('button', { name: 'use SigLIP + Qwen' }).click();
      await expect(picker).toHaveValue('apple-siglip-qwen');
      await expect(scenes).toHaveCount(0);
      await picker.selectOption('apple-siglip');
      await expect(triage.getByRole('region', { name: 'Qwen Vision setup' })).toHaveCount(0);
    } else {
      await expect(picker.locator('option[value="apple-siglip-qwen"]')).toHaveCount(0);
      await expect(picker.locator('option[value="apple-scenes"]')).toHaveCount(0);
    }
    await window.keyboard.press('Escape');
    await window.getByRole('button', { name: 'Score All (1)' }).click();
    await expect(window.getByText('1/1 scored')).toBeVisible();
    await window.getByTitle('Triage Photos').click();
    await triage.getByText('Check my picks', { exact: true }).click();
    await triage.getByRole('button', { name: 'Blind review' }).click();
    await expect(triage.getByText(/Previously ranked on this device/)).toBeVisible();
    await triage.getByRole('button', { name: 'Back to triage' }).click();
    await triage.getByTitle('Close triage').click();
    await window
      .locator('main button img')
      .first()
      .evaluate((img) => (img as HTMLImageElement).decode());
    await window.getByText('test.webp', { exact: true }).click();
    await expect(window.getByText('Local pixel estimate')).toBeVisible();
    await expect(window.getByText('Final Score')).toBeVisible();
    await window.locator('dialog img').evaluate((img) => (img as HTMLImageElement).decode());
    await window.screenshot({ path: info.outputPath('review.png'), scale: 'css' });
    await window.keyboard.press('Escape');
    await window.getByLabel('Scoring mode').selectOption('local');
    await expect(qwenSetup).toBeVisible();
    await expect(window.getByRole('button', { name: 'Score All (1)' })).toBeDisabled();
    await window.getByTitle('Triage Photos').click();
    await expect(window.getByLabel('Triage mode')).toHaveValue('local');
    await expect(triage.getByRole('button', { name: 'Start Triage' })).toBeDisabled();
    await expect(triage.getByText('Analysis depth')).toHaveCount(0);
    await window.screenshot({ path: info.outputPath('triage-setup.png'), scale: 'css' });
    await triage.getByRole('button', { name: /Technical quality/ }).click();
    await expect(triage.getByText(/Technical rankings are the same/)).toBeVisible();
    await window.getByLabel('Triage mode').selectOption('openrouter');
    await triage.getByLabel('Custom selection criteria').fill('portraits');
    await window.getByLabel('Triage mode').selectOption('quick');
    await expect(triage.getByLabel('Custom selection criteria')).toHaveCount(0);
    await expect(triage.getByRole('button', { name: /Technical quality/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await expect(triage.getByText('1 distinct photo', { exact: true })).toBeVisible();
    await window.keyboard.press('Escape');
    await window.getByLabel('Scoring mode').selectOption('cloud');
    await expect(window.getByText('0/1 scored')).toBeVisible();
    await window.getByLabel('Scoring mode').selectOption('openrouter');
    await expect(window.getByRole('button', { name: 'Add key' })).toBeVisible();
    await expect(window.getByRole('button', { name: 'Score All (1)' })).toBeDisabled();
    await window.getByLabel('Scoring mode').selectOption('quick');
    await expect(window.getByText('1/1 scored')).toBeVisible();
    await app.evaluate(({ dialog }, selected) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [selected] });
    }, path.resolve('../webapp/public/samples'));
    await window.getByTitle('Add folder').click();
    // The test photo and the first sample are identical under different names.
    await expect(window.getByText('1/10 scored')).toBeVisible();
    await window.getByTitle('Triage Photos').click();
    await expect(window.getByText(/This folder is partly scored/)).toBeVisible();
    await expect(window.getByLabel('Triage mode').locator('option[value="library"]')).toHaveCount(0);
    await window.getByTitle('Close triage').click();
    await window.getByRole('button', { name: 'Score All (9)' }).click();
    await expect(window.getByText('10/10 scored')).toBeVisible({ timeout: 20000 });
    await window.screenshot({ path: info.outputPath('library.png'), scale: 'css' });
    const exported = info.outputPath('desktop-scores.csv');
    await app.evaluate(({ session }, file) => {
      session.defaultSession.once('will-download', (_event, item) => item.setSavePath(file));
    }, exported);
    await window.getByRole('button', { name: 'Weights' }).click();
    await window.getByRole('slider', { name: 'Aesthetic weight' }).press('Home');
    await expect(window.getByText('Technical 100%')).toBeVisible();
    await window.getByTitle('Export visible scores to CSV').click();
    await expect
      .poll(() => fs.readFile(exported, 'utf8').catch(() => ''))
      .toContain('local/pillow');
    const lines = (await fs.readFile(exported, 'utf8')).split('\r\n');
    expect(lines).toHaveLength(11);
    const row = lines[1].split('","');
    expect(Number(row[1])).toBeCloseTo(Number(row[3]) * 100, 1);
    await window.getByRole('button', { name: 'Reset', exact: true }).click();
    await window.getByRole('button', { name: 'Weights' }).click();
    await window.getByLabel('Sort photos').selectOption('filename');
    await window.getByText('1.webp', { exact: true }).click();
    await window.keyboard.press('f');
    await expect(
      window.getByRole('dialog').getByRole('button', { name: 'Favorite', exact: true }),
    ).toHaveAttribute('aria-pressed', 'true');
    await window.keyboard.press('ArrowRight');
    await expect(window.getByRole('dialog').getByText('2.webp', { exact: true })).toBeVisible();
    await window.keyboard.press('Escape');
    await window.getByLabel('Filter photos').selectOption('favorites');
    await expect(window.getByText('1 photo', { exact: true })).toBeVisible();
    await window.getByLabel('Scoring mode').selectOption('openrouter');
    await expect(window.getByRole('button', { name: 'Score favorites (1)' })).toBeDisabled();
    await window.getByLabel('Scoring mode').selectOption('quick');
    const copies = info.outputPath('favorites');
    await fs.mkdir(copies);
    await app.evaluate(({ dialog }, selected) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [selected] });
    }, copies);
    await window.getByRole('button', { name: 'Copy favorites (1)' }).click();
    await expect(window.getByRole('status')).toContainText('Copied 1 photo');
    expect(await fs.readdir(copies)).toEqual(['1.webp']);
    expect(await fs.readFile(path.join(copies, '1.webp'))).toEqual(
      await fs.readFile(path.join(folder, 'test.webp')),
    );
    await window.getByLabel('Filter photos').selectOption('unscored');
    await expect(window.getByText('No photos match this filter.')).toBeVisible();
    await app.evaluate(({ dialog }, selected) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [selected] });
    }, folder);
    await window.getByTitle('Add folder').click();
    await expect(window.getByRole('button', { name: 'Favorite test.webp' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await window.reload();
    await expect(window.getByRole('button', { name: 'Favorite test.webp' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await window.getByTitle('Triage Photos').click();
    const appleVision = process.platform === 'darwin' && parseInt(release()) >= 24;
    await expect(window.getByLabel('Triage mode')).toHaveValue('library');
    if (appleVision) {
      await window.getByLabel('Triage mode').selectOption('apple');
      await expect(triage.getByText('Choose by')).toHaveCount(0);
      await expect(triage.getByText(/built into macOS/)).toBeVisible();
      await expect(triage.getByText(/Choose Library scores/)).toBeVisible();
    }
    await window.getByRole('button', { name: 'Browse' }).click();
    await window.getByRole('button', { name: 'Start Triage' }).click();
    await expect(window.getByText('Triage Complete')).toBeVisible({ timeout: 15000 });
    await expect(window.getByText('1 of 1 selected')).toBeVisible();
    await expect(window.getByRole('button', { name: 'In favorites' })).toBeDisabled();
    await window.screenshot({ path: info.outputPath('triage-single.png'), scale: 'css' });
    const destination = info.outputPath('keepers');
    await fs.mkdir(destination);
    await app.evaluate(({ dialog }, selected) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [selected] });
    }, destination);
    window.once('dialog', (dialog) => dialog.dismiss());
    await window.getByRole('button', { name: 'Copy to Folder' }).click();
    await expect.poll(() => fs.readdir(destination)).toEqual(['test.webp']);
    expect(await fs.readFile(path.join(folder, 'test.webp'))).toEqual(
      await fs.readFile(path.join(destination, 'test.webp')),
    );
    // At 5 of 22, stop after one more frame before offering a two-photo
    // batch outside the budget. No new job or suggestion changes the picks.
    const series = info.outputPath('series');
    await fs.mkdir(series);
    const original = await fs.readFile(path.join(folder, 'test.webp'));
    for (let i = 0; i < 22; i++) {
      await fs.writeFile(
        path.join(series, i + '.webp'),
        Buffer.concat([original, Buffer.from([i])]),
      );
    }
    await app.evaluate(({ dialog }, selected) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [selected] });
    }, series);
    await triage.getByRole('button', { name: 'New Triage' }).click();
    await triage.getByLabel('Triage mode').selectOption('quick');
    await triage.getByRole('button', { name: 'Browse' }).click();
    await triage.getByLabel('Number or percentage to keep').fill('5');
    await triage.getByRole('button', { name: 'Start Triage' }).click();
    await expect(triage.getByText('5 of 5 selected')).toBeVisible({ timeout: 15000 });
    await expect(triage.getByText(/Extends review to 6 of 22/)).not.toContainText('Would exceed');
    await triage.getByRole('button', { name: 'Review 1 more photo' }).click();
    await expect(triage.getByText(/Extends review to 8 of 22/)).toContainText('Would exceed');
    await triage.getByRole('button', { name: 'Review 2 more photos' }).click();
    await expect(triage.getByRole('status')).toContainText('8 of 22');
    await expect(triage.getByText('5 of 5 selected')).toBeVisible();
    await expect(triage.getByTitle(/^Inspect /)).toHaveCount(8);
    expect(rendererErrors).toEqual([]);
  } finally {
    await app.close();
  }
});

test('the 91-trip replay holds rankings fixed when the editor changes', async () => {
  const app = await launchDesktop(test.info());
  try {
    const window = await app.firstWindow();
    await window.getByRole('button', { name: 'Selection benchmarks' }).click({ timeout: 30000 });
    const report = window.frameLocator('iframe[title="Selection results"]');
    await report.getByRole('button', { name: 'Replay 91 trips' }).click();
    await expect(report.locator('#context')).toContainText('Historical replay');
    await expect(report.locator('#method')).toHaveValue('Scene coverage');
    await expect(report.locator('#hits')).toHaveText('770 of 910 found · 140 missed');
    await expect(report.locator('#tripSummary')).toHaveText('19 with all ten · 27 with nine · 45 below nine');
    await expect(report.locator('#needed')).toContainText('87 of 100');
    await expect(report.locator('#collections tr')).toHaveCount(91);
    await expect(report.locator('#verdict')).toContainText('46 of 91');
    await window.screenshot({ path: test.info().outputPath('ai-edits-history.png'), scale: 'css' });
    await report.getByRole('button', { name: /Saved edit · Same order/ }).click();
    await expect(report.locator('#hits')).toContainText('759 of 910');
    await expect(report.locator('#verdict')).toContainText('48 of 91');
    await report.getByRole('button', { name: /Saved edit · Shuffled/ }).click();
    await expect(report.locator('#hits')).toContainText('752 of 910');
    await expect(report.locator('#verdict')).toContainText('39 of 91');
    await expect(report.locator('#method')).toHaveValue('Scene coverage');
    await report.locator('#group').check();
    await expect(report.locator('#hits')).toContainText('749 of 910');
    await report.locator('#group').uncheck();
    await report.locator('#album').selectOption('recent');
    await expect(report.locator('#hits')).toContainText('131 of 150');
    await report.getByRole('button', { name: /Original picks/ }).click();
    await expect(report.locator('#hits')).toContainText('126 of 150');
    await report.locator('#collections').getByRole('button', { name: 'Trip 78' }).click();
    await expect(report.locator('#album')).toHaveValue('z078');
    await expect(report.locator('#hits')).toContainText('6 of 10');
    await report.getByRole('button', { name: 'AI travel edits' }).click();
    await expect(report.locator('#edits')).toBeHidden();
    await expect(report.locator('#album')).toHaveValue('coverage');
  } finally {
    await app.close();
  }
});

test('AI travel edits compare the opening photos and keep earlier studies separate', async () => {
  const app = await launchDesktop(test.info());
  try {
    const window = await app.firstWindow();
    await window.getByRole('button', { name: 'Selection benchmarks' }).click({ timeout: 30000 });
    const report = window.frameLocator('iframe[title="Selection results"]');
    await expect(report.locator('#album option:checked')).toHaveText('All 12 trips');
    await expect(report.locator('#method')).toHaveValue('Five together');
    await expect(report.locator('#hits')).toHaveText('102 of 120 found · 18 missed');
    await report.getByRole('button', { name: 'AI travel edits' }).click();
    await expect(report.locator('#album')).toHaveValue('coverage');
    await expect(report.locator('#album option:checked')).toHaveText('0.6.7 · Trips 69–83');
    await expect(report.locator('#album optgroup[label="Earlier studies"] option')).toHaveText([
      '0.6.5 · Trips 46–68', '0.6.3 · Trips 33–45', '0.6.2 · Trips 17–32',
      '0.6.1 · Trips 1–16', '0.6.0 · All 8 trips',
    ]);
    await expect(report.locator('#method')).toHaveValue('Scene coverage');
    await expect(report.locator('#other')).toHaveValue('SigLIP + Qwen');
    await expect(report.locator('#recall')).toHaveText('84%');
    await expect(report.locator('#hits')).toHaveText('126 of 150 found · 24 missed');
    await expect(report.locator('#reviewed')).toContainText('450 of 1,500');
    await expect(report.locator('#verdict')).toContainText('8 of 15 collections');
    await expect(report.locator('#rankings td')).toHaveText([
      '30/75', '77/150', '126/150', '84%',
      '30/75', '77/150', '123/150', '82%',
      '23/75', '69/150', '116/150', '77.33%',
      '2/75', '19/150', '52/150', '34.67%',
    ]);
    await window.screenshot({ path: test.info().outputPath('ai-edits-latest.png'), scale: 'css' });
    await report.locator('#album').selectOption('z078');
    await expect(report.locator('#hits')).toContainText('6 of 10 found');
    await report.locator('#album').selectOption('opening');
    await expect(report.locator('#method option:checked')).toHaveText('SigLIP + Qwen · 0.6.5');
    await expect(report.locator('#other')).toHaveValue('SigLIP + Qwen · 0.6.4');
    await expect(report.locator('#group')).not.toBeChecked();
    await expect(report.locator('#recall')).toHaveText('80%');
    await expect(report.locator('#hits')).toHaveText('184 of 230 found · 46 missed');
    await expect(report.locator('#reviewed')).toContainText('690 of 2,300');
    await expect(report.locator('#verdict')).toContainText('7 of 23 collections');
    await expect(report.locator('#collections tr')).toHaveCount(23);
    await expect(report.locator('#rankings td')).toHaveText([
      '49/115', '111/230', '184/230', '80%',
      '48/115', '107/230', '184/230', '80%',
      '41/115', '104/230', '173/230', '75.22%',
    ]);
    await window.screenshot({ path: test.info().outputPath('ai-edits-opening.png'), scale: 'css' });
    await report.locator('#pair summary').click();
    await expect(report.locator('#pairCommon')).toHaveText('184');
    await expect(report.locator('#pairCost')).toContainText('share 690 photos');
    await report.locator('#budget').fill('5');
    await expect(report.locator('#hits')).toContainText('66 of 230 found');
    await expect(report.locator('#fivePicks')).toContainText('49 of 115');
    await expect(report.locator('#equalPicks')).toContainText('111 of 230');
    await report.locator('#method').selectOption('SigLIP + Qwen · 0.6.4');
    await expect(report.locator('#hits')).toContainText('65 of 230 found');
    await expect(report.locator('#fivePicks')).toContainText('48 of 115');
    await report.locator('#budget').fill('10');
    await expect(report.locator('#hits')).toContainText('107 of 230 found');
    await expect(report.locator('#pairCommon')).toHaveText('101');
    await expect(report.locator('#secondLabel')).toHaveText('SigLIP + Qwen · 0.6.5 only');
    await report.locator('#pair summary').click();
    await report.locator('#budget').fill('20');
    await expect(report.locator('#hits')).toContainText('158 of 230 found');
    await report.locator('#group').check();
    await expect(report.locator('#hits')).toContainText('157 of 230 found');
    await report.locator('#reset').click();
    await expect(report.locator('#hits')).toContainText('184 of 230 found');
    await report.locator('#method').selectOption('SigLIP · 0.6.2');
    await expect(report.locator('#hits')).toContainText('172 of 230 found');
    await expect(report.locator('#verdict')).toContainText('6 of 23 collections');
    await report.locator('#album').selectOption('z068');
    await expect(report.locator('#hits')).toContainText('7 of 10 found');
    await report.locator('#album').selectOption('visual');
    await expect(report.locator('#group')).not.toBeChecked();
    await expect(report.locator('#context')).toContainText('Earlier study');
    await expect(report.locator('#album option:checked')).toHaveText('0.6.3 · Trips 33–45');
    await expect(report.locator('#method')).toHaveValue('SigLIP + Qwen');
    await expect(report.locator('#other')).toHaveValue('SigLIP · 0.6.2');
    await expect(report.locator('#hits')).toContainText('106 of 130 found');
    await expect(report.locator('#equalPicks')).toContainText('65 of 130');
    await expect(report.locator('#fivePicks')).toContainText('33 of 65');
    await expect(report.locator('#reviewed')).toContainText('390 of 1,300');
    await expect(report.locator('#verdict')).toContainText('4 of 13 collections');
    await window.screenshot({ path: test.info().outputPath('ai-edits-visual.png'), scale: 'css' });
    await report.locator('#budget').fill('5');
    await expect(report.locator('#hits')).toContainText('39 of 130 found');
    await expect(report.locator('#fivePicks')).toContainText('any of the editor’s ten picks');
    await report.locator('#method').selectOption('SigLIP · 0.6.2');
    await expect(report.locator('#hits')).toContainText('40 of 130 found');
    await expect(report.locator('#fivePicks')).toContainText('32 of 65');
    await report.locator('#budget').fill('30');
    await expect(report.locator('#hits')).toContainText('104 of 130 found');
    await report.locator('#method').selectOption('Apple Vision');
    await expect(report.locator('#hits')).toContainText('55 of 130 found');
    await report.locator('#album').selectOption('contenders');
    await expect(report.locator('#method')).toHaveValue('SigLIP · Second pass');
    await expect(report.locator('#other')).toHaveValue('SigLIP · 0.6.1');
    await expect(report.locator('#hits')).toContainText('128 of 160 found');
    await expect(report.locator('#equalPicks')).toContainText('74 of 160');
    await expect(report.locator('#verdict')).toContainText('7 of 16 collections');
    await window.screenshot({ path: test.info().outputPath('ai-edits-contenders.png'), scale: 'css' });
    await report.locator('#album').selectOption('z027');
    await expect(report.locator('#hits')).toContainText('4 of 10 found');
    await report.locator('#album').selectOption('z032');
    await expect(report.locator('#hits')).toContainText('10 of 10 found');
    await report.locator('#album').selectOption('contenders');
    await report.locator('#method').selectOption('SigLIP · 0.6.1');
    await expect(report.locator('#hits')).toContainText('126 of 160 found');
    await report.locator('#method').selectOption('Apple Vision');
    await expect(report.locator('#hits')).toContainText('70 of 160 found');
    await report.locator('#album').selectOption('reserve');
    await expect(report.locator('#method')).toHaveValue('SigLIP · Expanded training');
    await expect(report.locator('#hits')).toContainText('126 of 160 found');
    await expect(report.locator('#equalPicks')).toContainText('69 of 160');
    await expect(report.locator('#verdict')).toContainText('4 of 16 collections');
    await window.screenshot({ path: test.info().outputPath('ai-edits-new.png'), scale: 'css' });
    await report.locator('#method').selectOption('SigLIP · 0.6.0');
    await expect(report.locator('#hits')).toContainText('123 of 160 found');
    await report.locator('#method').selectOption('Apple Vision');
    await expect(report.locator('#hits')).toContainText('67 of 160 found');
    await report.locator('#album').selectOption('z007');
    await report.locator('#method').selectOption('SigLIP · Expanded training');
    await expect(report.locator('#hits')).toContainText('10 of 10 found');
    await report.locator('#album').selectOption({ value: '' });
    await expect(report.locator('#method')).toHaveValue('Travel editor · SigLIP');
    await expect(report.locator('#hits')).toContainText('64 of 80 found');
    await expect(report.locator('#verdict')).toContainText('3 of 8 collections');
    await window.screenshot({ path: test.info().outputPath('ai-edits.png'), scale: 'css' });
    await report.locator('#album').selectOption('audit');
    await expect(report.locator('#hits')).toContainText('46 of 60 found');
    await expect(report.locator('#verdict')).toContainText('1 of 6 collections');
    await report.locator('#album').selectOption('original');
    await expect(report.locator('#hits')).toContainText('18 of 20 found');
    await expect(report.locator('#verdict')).toContainText('2 of 2 collections');
    await expect(report.locator('#collections')).toContainText('Istanbul');
    await expect(report.locator('#collections')).toContainText('New York');
    await report.locator('#album').selectOption('nyc');
    await report.locator('#method').selectOption('Apple Vision');
    await expect(report.locator('#hits')).toContainText('2 of 10 found');
    await report.locator('#method').selectOption('Travel editor · SigLIP');
    await report.locator('#budget').fill('10');
    await expect(report.locator('#hits')).toContainText('5 of 10 found');
    await report.getByRole('button', { name: 'Photographer picks' }).click();
    await expect(report.locator('#shortEdits')).toBeHidden();
    await expect(report.locator('#rankings tr.current td')).toHaveCount(2);
    await expect(report.locator('#method')).toHaveValue('Apple Vision + Curator');
    await expect(report.locator('#method option')).toHaveCount(8);
  } finally {
    await app.close();
  }
});
