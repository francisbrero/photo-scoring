import { test, expect, _electron as electron, type Locator } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import * as fs from 'fs/promises';
import * as path from 'path';
import { packagedPath } from './packaged';

// Installation and removal must only touch private copies in a throwaway home.
export async function exerciseTravelEditor(mode: 'apple-siglip' | 'apple-siglip-qwen' | 'apple-scenes' | 'apple-five') {
  const combined = mode !== 'apple-siglip';
  const joint = mode === 'apple-five';
  const scenes = mode === 'apple-scenes' || joint;
  const size = joint ? 24 : 10;
  const count = Math.floor(size * 0.3);
  test.setTimeout((scenes ? 75 : combined ? 50 : 30) * 60 * 1000);
  const title = {
    'apple-siglip': 'Travel editor · SigLIP',
    'apple-siglip-qwen': 'Travel editor · SigLIP + Qwen',
    'apple-scenes': 'Travel editor · Scene coverage',
    'apple-five': 'Travel editor · Five together',
  }[mode];
  const info = test.info();
  const home = info.outputPath('profile');
  const folder = info.outputPath('album');
  const models = [
    {
      name: 'SigLIP',
      directory: path.join(home, '.photo_score/models/siglip-v1'),
      source: process.env.PHOTO_SCORE_TEST_SIGLIP_DIR,
      filenames: ['best.pt'],
    },
  ];
  if (combined) {
    models.push({
      name: 'Qwen Vision',
      directory: path.join(home, '.photo_score/models/qwen3-vl-embedding-288-v1'),
      source: process.env.PHOTO_SCORE_TEST_QWEN_VISION_DIR,
      filenames: ['model.safetensors'],
    });
  }
  if (scenes) {
    models.push({
      name: 'Scene models',
      directory: path.join(home, '.photo_score/models/scene-models-v1'),
      source: process.env.PHOTO_SCORE_TEST_SCENE_MODELS_DIR,
      filenames: ['model.safetensors', 'FGAesQ.pt'],
    });
  }
  await fs.mkdir(home, { recursive: true });
  await fs.mkdir(folder);
  for (const { source, directory, filenames } of models) {
    if (!source) continue;
    await fs.mkdir(directory, { recursive: true });
    for (const filename of filenames) {
      await fs.copyFile(
        path.join(source, filename),
        path.join(directory, filename),
        fs.constants.COPYFILE_FICLONE,
      );
    }
  }
  // The set search needs at least 20 distinct photos. Use a public study
  // album supplied outside git for that opt-in test.
  const source = joint ? process.env.PHOTO_SCORE_TEST_FIVE_DIR : '../webapp/public/samples';
  if (!source) throw new Error('Provide a 100-photo study album for Five together.');
  for (let n = 1; n <= size; n++) {
    const file = joint ? String(n).padStart(3, '0') + '.jpg' : n + '.webp';
    await fs.copyFile(path.resolve(source, file), path.join(folder, file));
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
  const panel = (dialog: Locator, name: string) =>
    dialog.getByRole('region', { name: name + ' setup', exact: true });
  const ready = (dialog: Locator, name: string) =>
    panel(dialog, name).getByText('Ready · Apple GPU · No uploads');

  async function openReview() {
    const window = await app.firstWindow();
    await app.evaluate(({ dialog }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
    }, folder);
    await window.getByTitle('Triage Photos').click({ timeout: 30000 });
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    await dialog.getByRole('button', { name: 'Browse' }).click();
    await expect(dialog.getByText(size + ' distinct photos')).toBeVisible();
    const picker = dialog.getByLabel('Triage mode');
    await expect(picker).toHaveValue('apple-highlights');
    await picker.selectOption(mode);
    await expect(picker.locator('option:checked')).toHaveText(title);
    await expect(dialog.getByLabel('Number or percentage to keep')).toHaveValue('30%');
    await expect(dialog.getByLabel(/Show one per burst first/)).not.toBeChecked();
    await expect(dialog.getByLabel('Rank each folder separately')).not.toBeChecked();
    await expect(dialog.getByText('Choose by')).toHaveCount(0);
    return { window, dialog, start: dialog.getByRole('button', { name: 'Start Triage' }) };
  }

  async function blindReview(dialog: Locator, reuse = false) {
    await dialog.getByText('Check my picks', { exact: true }).click();
    const button = (name: string) => dialog.getByRole('button', { name, exact: true });
    await button('Blind review').click();
    if (!reuse) {
      await button('Keep').click();
      for (let i = 1; i < size; i++) await button('Pass').click();
      await button('Seal choices').click();
    }
    await expect(dialog.getByText('Testing against 1 sealed keeper')).toBeVisible();
  }

  async function shortlist(dialog: Locator, timeout: number) {
    await expect(dialog.getByText(title + ' · ' + count + ' of ' + size + ' shortlisted')).toBeVisible({ timeout });
    const suffix = joint ? '.jpg' : '.webp';
    const picks = dialog.locator(`button[aria-pressed="true"][aria-label$="${suffix}"]`);
    await expect(picks).toHaveCount(count);
    await expect(picks.locator('data')).toHaveCount(0);
    return picks.evaluateAll((items) => items.map((item) => item.getAttribute('aria-label')));
  }

  async function replaySaved({ window, dialog }: Awaited<ReturnType<typeof openReview>>) {
    const [request] = await Promise.all([
      window.waitForRequest(
        (req) => req.method() === 'POST' && req.url().endsWith('/api/triage/start'),
      ),
      dialog.getByRole('button', { name: 'Use saved reviews' }).click(),
    ]);
    expect(request.postDataJSON()).toMatchObject({
      mode,
      saved_only: true,
      include_builtins: false,
      include_curator: false,
      include_qwen: false,
      check_blind: combined,
    });
  }

  try {
    const { window, dialog, start } = await openReview();
    if (combined) {
      await expect(dialog.getByText('Experimental', { exact: true })).toBeVisible();
      await expect(panel(dialog, 'Local AI')).toHaveCount(0);
      await window.screenshot({ path: info.outputPath('setup.png'), scale: 'css' });
    }
    for (const [index, { name, source }] of models.entries()) {
      if (index > 0) {
        await expect(start).toBeEnabled();
        const missing = models.slice(index).map((model) => model.name).join(' and ');
        await expect(dialog.getByText(`needs saved reviews from ${missing}`)).toBeVisible();
      } else {
        await expect(start).toBeDisabled();
      }
      const setup = panel(dialog, name);
      await setup.getByRole('button', { name: (source ? 'Set up ' : 'Download ') + name }).click();
      await expect(ready(dialog, name).or(setup.getByRole('alert'))).toBeVisible({
        timeout: 20 * 60 * 1000,
      });
      await expect(ready(dialog, name)).toBeVisible();
    }
    await expect(start).toBeEnabled();
    await window.screenshot({ path: info.outputPath('ready.png'), scale: 'css' });
    if (combined) {
      await blindReview(dialog);
      await expect(dialog.getByLabel(/Compare with Quick estimates and Apple Vision/)).toBeChecked();
    }
    await start.click();
    const first = await shortlist(dialog, models.length * 90000);
    await window.screenshot({
      path: info.outputPath(scenes ? 'scene-models.png' : combined ? 'qwen-vision.png' : 'siglip.png'),
      scale: 'css',
    });
    if (combined) {
      await dialog.getByRole('button', { name: 'Compare saved rankings' }).click();
      const table = dialog.getByRole('table', { name: 'Saved rankings' });
      await expect(table.getByText(title, { exact: true })).toBeVisible();
      await expect(table.getByText('Travel editor · SigLIP', { exact: true })).toBeVisible();
      if (scenes) {
        await expect(table.getByText('Travel editor · SigLIP + Qwen', { exact: true })).toBeVisible();
      }
      if (joint) {
        await expect(table.getByText('Travel editor · Scene coverage', { exact: true })).toBeVisible();
      }
      await window.screenshot({ path: info.outputPath('comparison.png'), scale: 'css' });
      await dialog.getByRole('button', { name: 'Explore results' }).click();
      const report = window.frameLocator('iframe[title="Selection results"]');
      await expect(report.locator('#personalMethod')).toHaveText(title);
      await window.keyboard.press('Escape');
    }

    await app.close();
    app = await launch();
    const next = await openReview();
    for (const { name } of models) await expect(ready(next.dialog, name)).toBeVisible();
    await expect(next.start).toBeEnabled();
    if (combined) await blindReview(next.dialog, true);
    await replaySaved(next);
    expect(await shortlist(next.dialog, 10000)).toEqual(first);
    await next.window.keyboard.press('Escape');

    if (combined) {
      // Hide each model in turn, retaining all its saved reviews. Remove one
      // review of the installed model from this test's private cache.
      for (const [index, missing] of models.entries()) {
        const installed = models[(index + 1) % models.length];
        const parked = missing.directory + '-parked';
        await fs.rename(missing.directory, parked);
        try {
          await next.window.reload();
          const partial = await openReview();
          await expect(ready(partial.dialog, installed.name)).toBeVisible();
          await expect(partial.dialog.getByText(`needs saved reviews from ${missing.name}`)).toBeVisible();
          await expect(partial.start).toBeEnabled();
          await blindReview(partial.dialog, true);
          await expect(partial.dialog.getByLabel(/Compare with Quick estimates/)).toBeChecked();
          await replaySaved(partial);
          expect(await shortlist(partial.dialog, 10000)).toEqual(first);
          await partial.dialog.getByRole('button', { name: 'New Triage' }).click();

          const revision = joint && installed.name === 'Scene models'
            ? 'scene-stages-v1' : path.basename(installed.directory);
          const changes = execFileSync('/usr/bin/sqlite3', [
            path.join(home, '.photo_score/cache.db'),
            `DELETE FROM inference_results WHERE rowid = (
               SELECT rowid FROM inference_results WHERE model_version = '${revision}' LIMIT 1
             ); SELECT changes();`,
          ]);
          expect(changes.toString().trim()).toBe('1');
          await replaySaved(partial);
          await expect(partial.dialog.getByRole('alert')).toContainText('Some saved reviews are missing');
          await partial.start.click();
          expect(await shortlist(partial.dialog, 90000)).toEqual(first);
          await partial.window.keyboard.press('Escape');
          await expect(partial.dialog).toHaveCount(0);
        } finally {
          await fs.rename(parked, missing.directory);
        }
      }
      await next.window.reload();
    }

    // Replay after removing each setup, down to a completely model-free profile.
    for (const { name, directory } of [...models].reverse()) {
      await next.window.getByTitle('Settings').click();
      const settings = next.window.getByRole('dialog', { name: 'Settings' });
      await expect(ready(settings, name)).toBeVisible();
      await expect(settings.getByRole('button', { name: 'Download Local AI' })).toBeVisible();
      await expect(settings.getByRole('button', { name: 'Download Curator' })).toBeVisible();
      await settings.getByTitle('Remove ' + name).click();
      await settings.getByRole('button', { name: `Remove ${name} download` }).click();
      await expect(settings.getByRole('button', { name: 'Download ' + name })).toBeVisible({
        timeout: 60000,
      });
      await expect(fs.access(directory)).rejects.toThrow();
      if (name === 'Qwen Vision') {
        await expect(ready(settings, 'SigLIP')).toBeVisible();
        await fs.access(path.join(models[0].directory, models[0].filenames[0]));
        await next.window.screenshot({ path: info.outputPath('settings.png'), scale: 'css' });
      }
      await next.window.keyboard.press('Escape');
      const saved = await openReview();
      if (name !== 'SigLIP') await expect(saved.start).toBeEnabled();
      else await expect(saved.start).toBeDisabled();
      if (combined) await blindReview(saved.dialog, true);
      await replaySaved(saved);
      expect(await shortlist(saved.dialog, 10000)).toEqual(first);
      await expect(fs.access(directory)).rejects.toThrow();
      await saved.window.keyboard.press('Escape');
    }
  } finally {
    await app.close();
  }
}
