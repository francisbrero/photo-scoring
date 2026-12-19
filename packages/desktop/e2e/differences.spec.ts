import * as fs from 'fs/promises';
import * as path from 'path';
import { test, expect } from '@playwright/test';
import { launchDesktop } from './desktop';

async function setupAlbum() {
  const info = test.info();
  const album = info.outputPath('album');
  const keepers = info.outputPath('keepers');
  const copies = info.outputPath('copies');
  for (const dir of [album, keepers, copies]) await fs.mkdir(dir, { recursive: true });

  // Technical and Standout each pick two of these four exact originals
  // at 30%. The two sets of keepers are disjoint.
  for (let i = 1; i <= 10; i++) {
    const source = await fs.readFile(path.resolve('../webapp/public/samples', i + '.webp'));
    for (const variant of ['a', 'b']) {
      const file = i + variant + '.webp';
      const data = variant === 'a' ? source : Buffer.concat([source, Buffer.from('1')]);
      await fs.writeFile(path.join(album, file), data);
      if ([2, 4].includes(i)) await fs.writeFile(path.join(keepers, file), data);
    }
  }

  return { info, album, keepers, copies };
}

test('inspect omitted photos in library order and count each view once', async () => {
  const { info, album, keepers, copies } = await setupAlbum();
  const app = await launchDesktop(info);
  const choose = (dir: string) =>
    app.evaluate(({ dialog }, folder) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, dir);
  try {
    const window = await app.firstWindow();
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    const preview = window.getByRole('dialog', { name: 'Inspect photo' });
    const comparison = dialog.getByRole('region', { name: 'Library comparison' });
    const inspect = comparison.getByRole('button', { name: /^Inspect/ });
    const report = dialog.getByRole('region', { name: 'Keeper test' });
    const show = comparison.getByRole('button', { name: 'Show library ranks' });
    const opened = new Set<string>();
    window.on('request', (request) => {
      const url = new URL(request.url());
      if (url.pathname.endsWith('/photos/preview') && url.searchParams.get('size') === '2400') {
        opened.add(path.basename(url.searchParams.get('path')!));
      }
    });
    await choose(album);
    await window.getByTitle('Add folder').click({ timeout: 20000 });
    await window.getByRole('button', { name: 'Score All (20)' }).click();
    await expect(window.getByText('20/20 scored')).toBeVisible({ timeout: 20000 });
    const top = await window.locator('main button[title]:has(img)').evaluateAll((buttons) =>
      buttons.slice(0, 6).map((b, i) => ({
        name: b.getAttribute('title')!,
        rank: i + 1,
        score: b.querySelector('data')!.textContent!,
      })),
    );
    await window.getByRole('banner').getByRole('button', { name: 'Check my picks' }).click();
    await choose(keepers);
    await dialog.getByRole('button', { name: 'Choose keeper folder' }).click();
    await dialog.getByLabel('Triage mode').selectOption('quick');
    await dialog.getByRole('button', { name: /Technical quality/ }).click();
    await dialog.getByRole('button', { name: 'Start Triage' }).click();
    await expect(report).toContainText('2 of 4 keepers found', { timeout: 20000 });
    const initial = await dialog
      .locator('button[aria-pressed][aria-label$=".webp"]')
      .evaluateAll((buttons) => buttons.map((b) => b.getAttribute('aria-label')));
    const missing = top.filter((photo) => !initial.includes(photo.name));
    expect(initial).toHaveLength(6);
    expect(missing.length).toBeGreaterThanOrEqual(2);
    await show.click();
    await expect(inspect).toContainText(`Inspect ${missing.length} top photos`);
    await expect(comparison).toContainText('New views exceed the 30% budget');
    expect(opened.size).toBe(0);
    await inspect.click();
    for (const [i, count, key] of [[0, 7, 'ArrowRight'], [1, 8, 'ArrowLeft'], [0, 8, null]] as const) {
      const { name, rank, score } = missing[i];
      await expect(preview.getByRole('img', { name })).toBeVisible();
      await expect(preview).toContainText(`Library #${rank} · Score ${score} · Triage #`);
      await expect(preview).toContainText('Cutoff #6');
      await expect(preview.getByRole('status')).toContainText(
        `${count} of 20 shown · Over 30% budget`,
      );
      expect(opened.size).toBe(count - 6);
      if (key) await window.keyboard.press(key);
    }
    await window.keyboard.press('Space');
    await window.keyboard.press('Escape');
    await expect(dialog.getByText('7 selected · 1 extra')).toBeVisible();
    await window.reload();
    await show.click({ timeout: 15000 });
    await expect(comparison).toContainText('8 of 20 shown');
    await expect(report).toContainText('2 of 4 keepers found');
    await inspect.click();
    await expect(preview.getByRole('status')).toContainText('8 of 20 shown');
    await window.keyboard.press('Escape');
    await choose(copies);
    await dialog.getByRole('button', { name: 'Copy to Folder' }).click();
    await expect.poll(async () => (await fs.readdir(copies)).length).toBe(7);
    expect(await fs.readFile(path.join(copies, missing[0].name))).toEqual(
      await fs.readFile(path.join(album, missing[0].name)),
    );

    // The sample pairs have identical pixels and different content IDs.
    // For a grouped library ranking, identify the actual representative.
    await dialog.getByRole('button', { name: 'New Triage' }).click();
    await dialog.getByLabel('Triage mode').selectOption('library');
    await dialog.getByLabel('Show one per burst first').check();
    await dialog.getByRole('button', { name: 'Start Triage' }).click();
    await show.click({ timeout: 15000 });
    await inspect.click();
    await expect(preview).toContainText(`Similar to pick #1 · ${top[0].name}`);
    await expect(preview.getByRole('img', { name: top[1].name })).toBeVisible();
    await expect(preview.getByRole('status')).toContainText('7 of 20 shown');
  } finally {
    await app.close();
  }
});

test('a tied comparison can reveal different keepers one photo at a time', async () => {
  const { info, album, keepers, copies } = await setupAlbum();
  const app = await launchDesktop(info);
  const choose = (dir: string) =>
    app.evaluate(({ dialog }, folder) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, dir);
  try {
    const window = await app.firstWindow();
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    const keeperTest = dialog.getByRole('region', { name: 'Keeper test' });
    const preview = window.getByRole('dialog', { name: 'Inspect photo' });
    const button = (name: string) => dialog.getByRole('button', { name, exact: true });
    const seen = new Set<string>();
    window.on('request', (request) => {
      const url = new URL(request.url());
      if (url.pathname.endsWith('/photos/preview') && url.searchParams.get('size') === '2400') {
        seen.add(url.href);
      }
    });
    await choose(album);
    await window.getByRole('button', { name: 'Check my picks' }).click({ timeout: 20000 });
    await dialog.getByLabel('Triage mode').selectOption('quick');
    await button('Browse').click();
    await expect(dialog.getByText('20 distinct photos')).toBeVisible();
    await choose(keepers);
    await button('Choose keeper folder').click();
    await button('Start Triage').click();
    await expect(keeperTest).toContainText('2 of 4 keepers found', { timeout: 20000 });
    await expect(keeperTest).toContainText('at least 4 keepers in at most 6 photos');
    await button('Compare saved rankings').click();
    // Supported Macs add Apple Vision to the three Quick orders.
    const methods = (await keeperTest.getByRole('row').count()) - 1;
    expect([3, 4]).toContain(methods);
    await expect(keeperTest).toContainText(`Combining all ${methods} lists at 30%`);
    await expect(keeperTest).toContainText(
      /would show (?:[89]|1\d|20) of 20 photos and find 4 of 4 keepers/,
    );
    await expect(keeperTest.getByRole('button', { name: /missed by all/ })).toHaveCount(0);
    const technical = keeperTest.getByRole('row', { name: /^Technical quality/ });
    const gain = technical.getByRole('button', {
      name: /Show 2 keepers found by Technical quality/,
    });
    const loss = technical.getByRole('button', {
      name: /Show 2 keepers found by Quick · Standout/,
    });
    await expect(gain).toHaveText('+2');
    await expect(loss).toHaveText('−2');
    // The top frame is a keeper. Changing the comparison must not rerank,
    // open the other suggestions or alter the original six-photo test.
    const cutoff = keeperTest.getByLabel('Review cutoff');
    await expect(cutoff).toHaveValue('30%');
    await cutoff.selectOption('5%');
    await expect(keeperTest).toContainText('Recall at 1 photo');
    await expect(keeperTest).not.toContainText('Combining all');
    await expect(keeperTest.getByRole('row', { name: /^Quick · Standout/ })).toContainText('25%');
    const lostOne = technical.getByRole('button', {
      name: /Show 1 keeper found by Quick · Standout and missed by Technical quality at 5%/,
    });
    await expect(lostOne).toHaveText('−1');
    expect(seen.size).toBe(0);
    await button('Explore results').click();
    const report = window.frameLocator('iframe[title="Selection results"]');
    await expect(report.locator('#testBudgetLabel')).toHaveText('5%');
    await expect(report.locator('#personalHits')).toContainText('1 of 4 found');
    await expect(report.locator('#original')).toContainText('2 of 4 found in 6');
    await window.getByRole('button', { name: 'Close report' }).click();
    await lostOne.click();
    await expect(preview).toContainText('At 5%, Quick · Standout found this keeper.');
    await expect(preview).toContainText('at 5% · 1 photo per ranking');
    await expect(preview.getByRole('status')).toContainText('6 of 20 shown');
    await window.keyboard.press('Escape');
    await cutoff.selectOption('30%');
    await expect(keeperTest).toContainText('2 of 4 keepers found');
    await expect(loss).toHaveText('−2');
    seen.clear();
    await dialog.locator('img').evaluateAll(async (images: HTMLImageElement[]) => {
      await Promise.all(images.map((image) => image.decode()));
    });
    await window.screenshot({ path: info.outputPath('gains.png'), scale: 'css' });
    await gain.click();
    await expect(preview.getByRole('status')).toContainText('7 of 20 shown · Over 30% budget');
    // The original shortlist can have a different budget or a third ranking.
    await expect(preview.getByText(/^(Matched|Missed) ·/)).toHaveCount(0);
    await expect(preview).toContainText('At 30%, Technical quality found this keeper.');
    await expect(preview.getByRole('region', { name: 'Ranks for this keeper' })).toBeVisible();
    await expect(preview.locator('img')).toHaveAttribute('alt', /^2[ab]\.webp$/);
    const chosen = (await preview.locator('img').getAttribute('alt'))!;
    await preview.locator('img').evaluate((img: HTMLImageElement) => img.decode());
    expect(seen.size).toBe(1);
    await window.keyboard.press('Space');
    await window.screenshot({ path: info.outputPath('gain-detail.png'), scale: 'css' });
    await window.keyboard.press('ArrowRight');
    await expect(preview.getByRole('status')).toContainText('8 of 20 shown');
    await expect(preview.locator('img')).not.toHaveAttribute('alt', chosen);
    await window.keyboard.press('ArrowLeft');
    await expect(preview.getByRole('status')).toContainText('8 of 20 shown');
    await window.keyboard.press('Escape');
    await loss.click();
    await expect(preview.locator('img')).toHaveAttribute('alt', /^4[ab]\.webp$/);
    await expect(preview.getByRole('status')).toContainText('8 of 20 shown');
    await window.keyboard.press('Escape');
    await expect(keeperTest).toContainText('2 of 4 keepers found');
    await button('Explore results').click();
    const frame = window.frameLocator('iframe[title="Selection results"]');
    await expect(frame.locator('#original')).toContainText(
      '2 of 4 found in 6 · 2 extra shown · Over 30% budget',
    );
    await frame
      .locator('#personalRankings')
      .getByRole('button', { name: 'Technical quality' })
      .click();
    await expect(frame.locator('#original')).toContainText('Your Quick · Standout shortlist');
    await window.getByRole('button', { name: 'Close report' }).click();

    // Reopening the missed set or an earlier frame must not double count it.
    await window.reload();
    await expect(dialog.getByText('7 selected · 1 extra')).toBeVisible({ timeout: 15000 });
    await button('See 2 missed keepers').click();
    await expect(dialog.getByRole('status')).toContainText('8 of 20');
    await choose(copies);
    await button('Copy to Folder').click();
    await expect.poll(async () => (await fs.readdir(copies)).length).toBe(7);
    expect(await fs.readFile(path.join(copies, chosen))).toEqual(
      await fs.readFile(path.join(album, chosen)),
    );

    // Same exact hits count, different keepers. Opening a newly gained
    // keeper is free within this shortlist. The lost keeper costs one.
    await button('New Triage').click();
    await dialog.getByLabel('Show one per burst first').check();
    await button('Start Triage').click();
    await expect(keeperTest).toContainText('Burst grouping replaced 3 of 6 photos.');
    await expect(keeperTest).toContainText('2 of 4 keepers found');
    await button('Gained 1 keeper').click();
    await expect(preview).toContainText('from rank 7 to 4. The cutoff was rank 6.');
    await expect(preview.getByRole('status')).toContainText('6 of 20 shown');
    await window.keyboard.press('Escape');
    await button('Lost 1 keeper').click();
    await expect(preview).toContainText('from rank 2 to 11. The cutoff was rank 6.');
    await expect(preview.getByRole('status')).toContainText('7 of 20 shown');
    await window.keyboard.press('Escape');
    await button('Lost 1 keeper').click();
    await expect(preview.getByRole('status')).toContainText('7 of 20 shown');
  } finally {
    await app.close();
  }
});
