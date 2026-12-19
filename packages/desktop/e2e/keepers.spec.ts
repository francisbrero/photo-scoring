import { createHash } from 'crypto';
import * as fs from 'fs/promises';
import * as path from 'path';
import { test, expect } from '@playwright/test';
import { launchDesktop } from './desktop';

test('a blind pass survives reload and is checked against the initial shortlist', async () => {
  const info = test.info();
  const folder = info.outputPath('album');
  const keepers = info.outputPath('previous-picks');
  for (const dir of [folder, keepers]) await fs.mkdir(dir, { recursive: true });
  for (let i = 1; i <= 5; i++) {
    const source = await fs.readFile(path.resolve('../webapp/public/samples', i + '.webp'));
    await fs.writeFile(path.join(folder, i + 'a.webp'), source);
    // Different bytes, identical decoded scene. Only the exact original is a true copy.
    await fs.writeFile(
      path.join(folder, i + 'b.webp'),
      Buffer.concat([source, Buffer.from('tail')]),
    );
    if (i === 1) {
      await fs.writeFile(path.join(folder, 'exact.webp'), source);
      await fs.writeFile(path.join(keepers, 'renamed.webp'), source);
    }
  }

  const app = await launchDesktop(info);
  const errors: string[] = [];
  let loggedPhotoRequest = false;
  for (const stream of [app.process().stdout, app.process().stderr]) {
    stream?.on('data', (data) => {
      if (/\/api\/photos\/(preview|detail)\?|1a\.webp|1b\.webp/.test(String(data))) {
        loggedPhotoRequest = true;
      }
    });
  }
  try {
    const window = await app.firstWindow();
    window.on('pageerror', (err) => errors.push(err.message));
    await app.evaluate(({ dialog }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
    }, folder);
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    async function openReview(fromWelcome = false) {
      if (fromWelcome) await window.getByRole('button', { name: 'Check my picks' }).click();
      else await window.getByTitle('Triage Photos').click();
      await dialog.getByLabel('Triage mode').selectOption('quick');
      await dialog.getByRole('button', { name: 'Browse' }).click();
      await expect(dialog.getByText('10 distinct photos')).toBeVisible();
      const start = dialog.getByRole('button', { name: 'Start Triage' });
      if (fromWelcome) {
        await expect(start).toBeDisabled();
        await expect(dialog.getByText('Add your picks before ranking.')).toBeVisible();
        await window.screenshot({ path: info.outputPath('keeper-setup.png'), scale: 'css' });
        await dialog.getByRole('button', { name: 'Skip test' }).click();
      }
      await expect(start).toBeEnabled();
      await dialog.getByText('Check my picks', { exact: true }).click();
      await expect(start).toBeDisabled();
      await dialog.getByRole('button', { name: 'Blind review' }).click();
    }
    await expect(window.getByText('Library', { exact: true })).toBeVisible({ timeout: 20000 });
    const report = window.getByRole('dialog', { name: 'Offline selection report' });
    const frame = report.frameLocator('iframe[title="Selection results"]');
    await window.getByRole('button', { name: 'Selection benchmarks' }).click();
    await expect(
      frame.getByRole('heading', { name: 'Which photos make the shortlist?' }),
    ).toBeVisible();
    await expect(frame.locator('#personal')).toBeHidden();
    await frame.getByRole('button', { name: 'Photographer picks' }).click();
    await expect(frame.locator('#album option:checked')).toHaveText('All 16 collections');
    await expect(frame.locator('#overlap')).toContainText('at least 27 more picks from outside');
    await expect(frame.locator('#random')).toHaveText(
      'Random shortlists average 45.1 of 153. At least 95% find 35–56.',
    );
    await frame.getByRole('button', { name: 'New shoots' }).click();
    await expect(frame.locator('#album option:checked')).toHaveText('All 4 collections');
    await expect(frame.locator('#reviewed')).toContainText('299 of 1,002');
    await expect(frame.locator('#editorScore')).toHaveText(
      'The editor found 27 of 38 submissions. Apple Vision + Curator found 14 of 38.',
    );
    await frame.locator('#budget').press('Home');
    await frame.locator('#editorFocus').click();
    await expect(frame.locator('#budget')).toHaveValue('30');
    await expect(frame.locator('#hits')).toContainText('14 of 38 found');
    await frame.getByRole('button', { name: 'Photographer picks' }).click();
    await frame.locator('#pair summary').click();
    await expect(frame.locator('#pairCommon')).toHaveText('30');
    await expect(frame.locator('#pairNeither')).toHaveText('66');
    await expect(frame.locator('#firstOnly')).toHaveText('36');
    await expect(frame.locator('#secondOnly')).toHaveText('21');
    await frame.locator('#other').selectOption({ label: 'Curator' });
    await expect(frame.locator('#pairCommon')).toHaveText('43');
    await expect(frame.locator('#pairCost')).toContainText('459 photos');
    await frame.locator('#method').selectOption({ label: 'Curator' });
    await expect(frame.locator('#other')).toHaveValue('Apple Vision + Curator');
    await expect(frame.locator('#firstOnly')).toHaveText('26');
    await expect(frame.locator('#secondOnly')).toHaveText('23');
    await frame.locator('#group').check();
    await expect(frame.locator('#pairCommon')).toHaveText('39');
    await frame.locator('#budget').press('End');
    await expect(frame.locator('#overlap')).not.toContainText('from outside');
    await expect(frame.locator('#pairCommon')).toHaveText('153');
    await expect(frame.locator('#pairNeither')).toHaveText('0');
    await frame.locator('#reset').click();
    await frame.locator('#pair summary').click();
    expect(
      await frame.locator('body').evaluate(() => {
        try {
          void window.parent.document;
          return false;
        } catch {
          return !('electron' in window);
        }
      }),
    ).toBe(true);
    await window.screenshot({ path: info.outputPath('benchmarks.png'), scale: 'css' });
    await report.getByRole('button', { name: 'Close report' }).click();
    await expect(report).toHaveCount(0);
    await openReview(true);
    const keep = dialog.getByRole('button', { name: 'Keep', exact: true });
    const pass = dialog.getByRole('button', { name: 'Pass', exact: true });
    await expect(keep).toBeEnabled();
    await expect(dialog.getByText('Start Triage')).toHaveCount(0);
    const nextPhoto = dialog.locator('img[hidden]');
    await expect(nextPhoto).toHaveCount(1);
    await expect(nextPhoto).toBeHidden();
    await nextPhoto.evaluate((image: HTMLImageElement) => image.decode());
    const preloaded = await nextPhoto.elementHandle();
    await window.screenshot({ path: info.outputPath('blind.png'), scale: 'css' });
    await window.keyboard.press('z');
    const zoomed = dialog.getByAltText('Original detail');
    await expect(dialog.getByText('Original detail · Z to fit')).toBeVisible();
    await expect(zoomed).toHaveAttribute('src', /x=0\.5&y=0\.5/);
    await window.screenshot({ path: info.outputPath('zoomed.png'), scale: 'css' });
    await window.keyboard.press('Escape');
    await expect(zoomed).toHaveCount(0);
    await expect(dialog.getByText('Photo 1 of 10')).toBeVisible();
    await dialog.getByRole('button', { name: 'Inspect detail' }).click();
    await expect(dialog.getByText('Original detail · Z to fit')).toBeVisible();
    await window.keyboard.press('k');
    await expect(zoomed).toHaveCount(0);
    await expect(dialog.getByText('1 kept')).toBeVisible();
    expect(await preloaded?.isVisible()).toBe(true);
    await window.reload();
    await expect(window.getByText('Library', { exact: true })).toBeVisible({ timeout: 20000 });
    await openReview();
    await expect(dialog.getByText('Photo 2 of 10')).toBeVisible();
    await pass.click();
    await window.keyboard.press('Backspace');
    await keep.click();
    for (let i = 3; i <= 10; i++) {
      await expect(dialog.getByText(`Photo ${i} of 10`)).toBeVisible();
      await expect(pass).toBeEnabled();
      await window.keyboard.press('p');
    }
    const choices = dialog.getByRole('group', { name: 'Your choices' });
    await expect(choices.getByRole('button')).toHaveCount(2);
    await dialog.getByLabel('Include passed photos').check();
    await expect(choices.getByRole('button')).toHaveCount(10);
    await choices.getByRole('button', { name: 'Reconsider 3a.webp, passed' }).click();
    await expect(dialog.getByText('Photo 5 of 10')).toBeVisible();
    await keep.click();
    await expect(dialog.getByText('3 kept')).toBeVisible();
    await choices.getByRole('button', { name: 'Reconsider 3a.webp, kept' }).click();
    await pass.click();
    await expect(dialog.getByText('2 kept')).toBeVisible();
    await expect(choices.locator('img')).toHaveCount(10);
    await choices
      .locator('img')
      .evaluateAll((images) =>
        Promise.all(images.map((image) => (image as HTMLImageElement).decode())),
      );
    await window.screenshot({ path: info.outputPath('decisions.png'), scale: 'css' });
    await dialog.getByRole('button', { name: 'Seal choices' }).click();
    await expect(dialog.getByText('Testing against 2 sealed keepers')).toBeVisible();
    await dialog.getByRole('button', { name: 'Top 10%' }).click();
    await expect(dialog.getByRole('status')).toContainText('90% recall needs at least 2 keepers');
    await dialog.getByRole('button', { name: 'Top 30%' }).click();
    await expect(dialog.getByText(/90% recall needs/)).toHaveCount(0);
    const copyKeepers = dialog.getByRole('button', { name: 'Copy my keepers' });
    await copyKeepers.click();
    await expect(dialog.getByRole('alert')).toContainText('separate');
    async function checkExport(name: string) {
      const target = info.outputPath(name);
      await app.evaluate(({ dialog }, dir) => {
        dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
      }, target);
      await copyKeepers.click();
      await expect(dialog.getByText('Copied 2 keepers to ', { exact: false })).toBeVisible();
      expect((await fs.readdir(target)).sort()).toEqual(['1a.webp', '1b.webp']);
      for (const file of ['1a.webp', '1b.webp']) {
        const original = await fs.readFile(path.join(folder, file));
        expect(original.equals(await fs.readFile(path.join(target, file)))).toBe(true);
      }
    }
    await checkExport('before-ranking');
    await dialog.getByLabel(/Show one per burst/).check();
    await expect(dialog.getByText(/Grouping can move a keeper/)).toBeVisible();
    const vision = (await dialog.locator('option[value="apple"]').count()) > 0;
    const extra = dialog.getByLabel(/Compare with Apple Vision/);
    if (vision) {
      await expect(extra).toBeChecked();
      await extra.uncheck();
    } else {
      await expect(extra).toHaveCount(0);
    }
    const changed = path.join(folder, 'added.webp');
    await fs.copyFile(path.resolve('../webapp/public/samples/6.webp'), changed);
    await dialog.getByRole('button', { name: 'Start Triage' }).click();
    await expect(dialog.getByRole('alert')).toContainText('The folder changed');
    await fs.unlink(changed);
    let starts = 0;
    window.on('request', (request) => {
      if (request.url().endsWith('/api/triage/start')) starts++;
    });
    let release!: () => void;
    const readingResults = new Promise<void>((ready) => {
      release = ready;
    });
    await window.route(
      /\/api\/triage\/[^/]+\/results\?/,
      async (route) => {
        await readingResults;
        await route.continue();
      },
      { times: 1 },
    );
    try {
      await dialog.getByRole('button', { name: 'Start Triage' }).click();
      await expect(dialog.getByText('Preparing shortlist…')).toBeVisible({ timeout: 15000 });
      await expect(dialog.getByRole('button', { name: 'Cancel' })).toBeDisabled();
      await window.keyboard.press('Escape');
      await expect(dialog.getByText('Preparing shortlist…')).toBeVisible();
      // Reload before the first results request reaches the sidecar.
      // The window must reconnect to that job, without starting a second one.
      await window.reload();
      await expect(dialog.getByText('3 of 3 selected')).toBeVisible({ timeout: 15000 });
      expect(starts).toBe(1);
    } finally {
      release();
    }
    const comparison = dialog.getByRole('region', { name: 'Keeper test' });
    await expect(comparison).toContainText('30% to review', { timeout: 15000 });
    await expect(comparison).toContainText('Below 90% recall');
    await expect(dialog.getByText('3 of 3 selected')).toBeVisible();
    const saved = comparison.getByRole('button', { name: 'Compare saved rankings' });
    await saved.click();
    const table = comparison.getByRole('table', { name: 'Saved rankings' });
    await expect(table.getByRole('row')).toHaveCount(4);
    await expect(table).toContainText('Quick · Portfolio');
    await expect(table).toContainText('Technical quality');
    await expect(table).not.toContainText('Qwen');
    await expect(comparison).toContainText(
      /Combining all 3 lists at 30% would show \d of 10 photos and find 0 of 2 keepers/,
    );
    await expect(comparison).toContainText('One per burst first.');
    const benchmark = comparison.getByLabel('Keepers gained and lost at 30% compared with');
    await expect(benchmark).toHaveValue('Quick · Standout');
    const standoutRow = table.getByRole('row', { name: /Quick · Standout/ });
    await expect(standoutRow).toContainText('Reference');
    await benchmark.selectOption({ label: 'Technical quality' });
    await expect(standoutRow).toContainText('Both missed all');
    await expect(table.getByRole('row', { name: /Technical quality/ })).toContainText('Reference');
    // The overlap control must never change the ranking under evaluation.
    await comparison.getByRole('button', { name: 'Explore results' }).click();
    await expect(frame.locator('#personalResults')).toBeVisible();
    await expect(frame.locator('#personalMethod')).toHaveText('Quick · Standout');
    await expect(frame.locator('#personalHits')).toHaveText('0 of 2 found · 2 missed');
    await expect(frame.locator('#personalScope')).toHaveText('Current test · 10 photos');
    await expect(frame.locator('#personalRankings button')).toHaveCount(3);
    await expect(frame.locator('#personalTotal')).toHaveText('3 of 10 photos to review');
    await expect(frame.locator('#personalRandom')).toContainText(
      'Random shortlists average 0.6 of 2.',
    );
    await expect(frame.locator('#groupMode')).toHaveText('One per detected group first');
    await expect(frame.locator('#personalPlot')).toBeVisible();
    await expect(frame.locator('#personalBudget')).toBeHidden();
    await window.screenshot({ path: info.outputPath('inline.png'), scale: 'css' });
    const budget = frame.locator('#testBudget');
    await budget.press('ArrowRight');
    await expect(frame.locator('#testBudgetLabel')).toHaveText('35%');
    await expect(frame.locator('#personalTotal')).toHaveText('3 of 10 photos to review');
    await expect(frame.locator('#personalVerdict')).toHaveText('Below 90% recall');
    await budget.press('ArrowRight');
    await expect(frame.locator('#personalHits')).toHaveText('1 of 2 found · 1 missed');
    await expect(frame.locator('#personalPlot')).toHaveAttribute(
      'aria-label',
      /^50% recall with a 40%/,
    );
    await expect(frame.locator('#personalVerdict')).toHaveText('Over the 30% limit');
    await budget.press('End');
    await expect(frame.locator('#personalHits')).toHaveText('2 of 2 found · 0 missed');
    await frame.getByRole('button', { name: 'Reset to 30%' }).click();
    await expect(frame.locator('#personalHits')).toHaveText('0 of 2 found · 2 missed');
    await frame.getByRole('button', { name: 'Photographer picks' }).click();
    await frame.getByRole('button', { name: 'Your tests' }).click();
    await expect(frame.locator('#personalResults')).toBeVisible();
    await window.keyboard.press('Escape');
    await expect(report).toHaveCount(0);
    await expect(table).toBeVisible();
    const summary = info.outputPath('keeper-comparison.csv');
    await app.evaluate(({ session }, file) => {
      session.defaultSession.once('will-download', (_event, item) => item.setSavePath(file));
    }, summary);
    await comparison.getByRole('button', { name: 'Export comparison' }).click();
    await expect.poll(() => fs.readFile(summary, 'utf8').catch(() => '')).toContain('"hits_at_30"');
    const csv = (await fs.readFile(summary, 'utf8')).trim().split(/\r?\n/);
    expect(csv).toHaveLength(4);
    expect(csv[0]).toBe(
      '"total_input","keeper_count","group_similar","exploratory","budget_at_10","budget_at_20","budget_at_30","method","hits_at_10","hits_at_20","hits_at_30","min_review_for_90","budget_at_5","hits_at_5"',
    );
    for (const row of csv.slice(1)) {
      expect(row).toMatch(
        /^"10","2","1","0","1","2","3","(Quick · (Portfolio|Standout)|Technical quality)","\d","\d","\d","\d+","0","0"$/,
      );
    }
    await window.screenshot({ path: info.outputPath('rankings.png'), scale: 'css' });
    await comparison.getByRole('button', { name: 'Hide saved rankings' }).click();
    await expect(table).toHaveCount(0);
    await expect(dialog.getByRole('status')).toHaveCount(0);
    const inspect = dialog.getByTitle(/^Inspect /);
    await expect(inspect).toHaveCount(3);
    await inspect.first().click();
    const detail = window.getByRole('dialog', { name: 'Inspect photo' });
    await expect(detail.getByText('1 of 3')).toBeVisible();
    await expect(detail.getByRole('button', { name: 'Compare ranks' })).toHaveCount(0);
    await expect(detail.locator('img')).toHaveJSProperty('complete', true);
    await expect
      .poll(() => detail.locator('img').evaluate((img: HTMLImageElement) => img.naturalWidth))
      .toBeGreaterThan(0);
    await detail.locator('img').click({ position: { x: 120, y: 120 } });
    await expect(detail.getByText('Original detail · Z to fit')).toBeVisible();
    const first = new URL((await zoomed.getAttribute('src'))!);
    expect(Number(first.searchParams.get('x'))).toBeLessThan(0.5);
    const originalSize = await window.evaluate(() => ({ width: innerWidth, height: innerHeight }));
    await window.setViewportSize({
      width: originalSize.width - 130,
      height: originalSize.height - 70,
    });
    await expect
      .poll(async () => new URL((await zoomed.getAttribute('src'))!).searchParams.get('width'))
      .not.toBe(first.searchParams.get('width'));
    const resized = new URL((await zoomed.getAttribute('src'))!);
    expect(resized.searchParams.get('x')).toBe(first.searchParams.get('x'));
    expect(resized.searchParams.get('y')).toBe(first.searchParams.get('y'));
    await window.keyboard.press('ArrowRight');
    await expect(detail.getByText('2 of 3')).toBeVisible();
    await expect(detail.getByText('Original detail · Z to fit')).toBeVisible();
    const second = new URL((await zoomed.getAttribute('src'))!);
    expect(first.searchParams.get('image_id')).not.toBe(second.searchParams.get('image_id'));
    expect(first.searchParams.get('x')).toBe(second.searchParams.get('x'));
    await zoomed.click();
    await expect(zoomed).toHaveCount(0);
    await window.keyboard.press('ArrowLeft');
    await expect(detail.getByText('1 of 3')).toBeVisible();
    await window.keyboard.press('z');
    await expect(zoomed).toBeVisible();
    await window.keyboard.press('Escape');
    await expect(zoomed).toHaveCount(0);
    await expect(detail).toBeVisible();
    await detail.getByRole('button', { name: 'Next photo' }).click();
    await detail.getByRole('button', { name: 'Next photo' }).click();
    await expect(detail.getByText('3 of 3')).toBeVisible();
    await window.keyboard.press('ArrowLeft');
    await expect(detail.getByText('2 of 3')).toBeVisible();
    await window.keyboard.press('Space');
    await window.keyboard.press('Escape');
    await expect(detail).toHaveCount(0);
    await window.setViewportSize(originalSize);
    await expect(dialog.getByText('2 of 3 selected')).toBeVisible();
    await dialog.locator('button[aria-pressed="false"]').first().click();
    await expect(dialog.getByText('3 of 3 selected')).toBeVisible();
    await window.screenshot({ path: info.outputPath('tested.png'), scale: 'css' });
    const more = dialog.getByRole('button', { name: 'Review 1 more photo' });
    const continuation = dialog.getByRole('region', { name: 'Beyond the shortlist' });
    await expect(continuation).toHaveCount(0);
    await expect(dialog.getByText(/Extends review to 4 of 10/)).toContainText('Would exceed');
    await more.click();
    await expect(continuation.locator('img')).toHaveCount(1);
    const fourth = continuation.locator('button[aria-pressed]').first();
    await expect(fourth).toBeFocused();
    await expect(fourth).toHaveAttribute('aria-pressed', 'false');
    await expect(dialog.getByText('3 of 3 selected')).toBeVisible();
    await expect(comparison).toContainText('30% to review');
    await expect(comparison).toContainText('Over 30% budget');
    await fourth.click();
    await more.click();
    await expect(continuation).toContainText('5 of 10 shown');
    await expect(fourth).toHaveAttribute('aria-pressed', 'true');
    await expect(dialog.getByText('4 selected · 1 extra')).toBeVisible();
    await continuation
      .getByTitle(/^Inspect /)
      .first()
      .click();
    await expect(detail.getByText('1 of 2')).toBeVisible();
    await window.keyboard.press('ArrowRight');
    await expect(detail.getByText('2 of 2')).toBeVisible();
    await window.keyboard.press('Escape');
    await window.screenshot({ path: info.outputPath('more.png'), scale: 'css' });
    await dialog.getByRole('button', { name: /See .* missed/ }).click();
    await expect(dialog.getByRole('status')).toContainText('Over 30% budget');
    const extras = dialog.getByRole('region', { name: 'Extra photos' });
    const badges = extras.getByText(/^Missed · Rank /);
    await expect(badges).toHaveCount(2);
    const positions = await badges.allTextContents();
    const missedRanks = positions.map((text) => Number(text.split(' ').pop()));
    expect(missedRanks).toHaveLength(2);
    expect(missedRanks[0]).toBeGreaterThan(3);
    expect(missedRanks[1]).toBeGreaterThan(missedRanks[0]);
    await expect(extras.locator('img')).toHaveCount(2);
    await extras.locator('img').evaluateAll(async (images: HTMLImageElement[]) => {
      await Promise.all(images.map((image) => image.decode()));
    });
    await window.screenshot({ path: info.outputPath('misses.png'), scale: 'css' });
    await extras
      .getByTitle(/^Inspect /)
      .first()
      .click();
    const enlarged = dialog.getByRole('dialog', { name: 'Inspect photo' });
    await expect(enlarged.getByText(positions[0])).toBeVisible();
    await enlarged.getByRole('button', { name: 'Compare ranks' }).click();
    const ranks = enlarged.getByRole('region', { name: 'Ranks for this keeper' });
    await expect(ranks.getByRole('listitem')).toHaveCount(3);
    await expect(ranks).toContainText('Found by 0 of 3 at 30% · 3 photos per ranking');
    const standout = ranks.getByRole('listitem').filter({ hasText: 'Quick · Standout' });
    await expect(standout).toContainText(`Rank ${missedRanks[0]}`);
    await window.screenshot({ path: info.outputPath('keeper-ranks.png'), scale: 'css' });
    await window.keyboard.press('ArrowRight');
    await expect(enlarged.getByText(positions[1])).toBeVisible();
    await expect(standout).toContainText(`Rank ${missedRanks[1]}`);
    await enlarged.getByRole('button', { name: 'Hide ranks' }).click();
    await expect(ranks).toHaveCount(0);
    await window.keyboard.press('Escape');
    await dialog.getByRole('button', { name: 'Close comparison' }).click();
    const alreadySeen = await dialog.getByRole('status').textContent();
    await saved.click();
    await comparison.getByRole('button', { name: 'Inspect 2 missed by all' }).click();
    await expect(enlarged).toContainText('Every complete ranking missed this keeper at 30%.');
    await expect(ranks).toContainText('Found by 0 of 3 at 30%');
    await window.keyboard.press('ArrowRight');
    await expect(enlarged.getByText('2 of 2')).toBeVisible();
    await window.keyboard.press('Escape');
    await expect(dialog.getByRole('status')).toHaveText(alreadySeen!);
    await comparison.getByRole('button', { name: 'Hide saved rankings' }).click();
    await dialog.getByRole('button', { name: '1 similar frame' }).first().click();
    await expect(dialog.getByText('Compare similar frames')).toBeVisible();
    await dialog
      .getByRole('region', { name: 'Extra photos' })
      .locator('img')
      .last()
      .evaluate((img) => (img as HTMLImageElement).decode());
    await window.screenshot({ path: info.outputPath('compare.png'), scale: 'css' });
    for (let i = 0; i < 5 && (await more.count()); i++) {
      const progress = dialog.getByRole('status');
      const previous = await progress.textContent();
      await more.click();
      await expect(progress).not.toHaveText(previous!);
    }
    await expect(more).toHaveCount(0);
    await expect(dialog.getByRole('status')).toContainText('10 of 10');
    await expect(dialog.getByText('4 selected · 1 extra')).toBeVisible();
    await window.reload();
    await expect(dialog.getByText('4 selected · 1 extra')).toBeVisible({ timeout: 15000 });
    await expect(dialog.getByRole('status')).toContainText('10 of 10');
    await expect(more).toHaveCount(0);
    expect(starts).toBe(1);
    await expect(comparison).toContainText('30% to review');
    await checkExport('after-ranking');
    await dialog.getByRole('button', { name: 'New Triage' }).click();
    // Resuming a test must preserve its offline-only choices until removed.
    const paid = dialog.locator('optgroup[label="Paid cloud review"]');
    await expect(paid).toHaveJSProperty('disabled', true);
    await dialog.getByTitle('Remove comparison').click();
    await expect(paid).toHaveJSProperty('disabled', false);
    await dialog.getByText('Check my picks', { exact: true }).click();
    await dialog.getByRole('button', { name: 'Blind review' }).click();
    await expect(dialog.getByText('Testing against 2 sealed keepers')).toBeVisible();
    await dialog.getByTitle('Remove comparison').click();
    await app.evaluate(({ dialog }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
    }, keepers);
    await dialog.getByText('Check my picks', { exact: true }).click();
    await dialog.getByRole('button', { name: 'Choose keeper folder' }).click();
    await expect(dialog.getByText('Testing against previous-picks')).toBeVisible();
    await expect(copyKeepers).toHaveCount(0);
    if (vision) await extra.check();
    await dialog.getByRole('button', { name: 'Start Triage' }).click();
    await expect(comparison).toContainText(/of 1 keeper/);
    await expect(comparison).toContainText('Exploratory comparison');
    await expect(comparison).not.toContainText('Target met');
    if (vision) {
      await saved.click();
      await expect(table.getByRole('row')).toHaveCount(5);
      await expect(table).toContainText('Apple Vision');
      await expect(table).toContainText('Quick · Standout');
      await expect(table).not.toContainText('Qwen');
    }
    // On a fresh collection the only decodable photo is the keeper. Even a
    // mathematically perfect shortlist requires a working preview.
    // Use a disjoint scene. Reusing the earlier keeper would correctly
    // mark this comparison exploratory even with a different folder.
    const fresh = info.outputPath('fresh');
    const freshPicks = info.outputPath('fresh-picks');
    await fs.mkdir(fresh);
    await fs.mkdir(freshPicks);
    const scene = path.resolve('../webapp/public/samples/6.webp');
    await fs.copyFile(scene, path.join(fresh, 'scene.webp'));
    await fs.copyFile(scene, path.join(freshPicks, 'keeper.webp'));
    for (let i = 0; i < 3; i++) {
      await fs.writeFile(path.join(fresh, i + '.webp'), Buffer.from([i]));
    }
    await dialog.getByRole('button', { name: 'New Triage' }).click();
    await app.evaluate(({ dialog }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
    }, fresh);
    await dialog.getByRole('button', { name: 'Browse' }).click();
    await expect(dialog.getByText('4 distinct photos')).toBeVisible();
    await app.evaluate(({ dialog }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
    }, freshPicks);
    await expect(dialog.getByRole('button', { name: 'Start Triage' })).toBeDisabled();
    await dialog.getByRole('button', { name: 'Choose keeper folder' }).click();
    await expect(dialog.getByText('Testing against fresh-picks')).toBeVisible();
    await window.route('**/api/photos/preview?**', (route) => route.fulfill({ status: 409 }), {
      times: 1,
    });
    await dialog.getByRole('button', { name: 'Start Triage' }).click();
    await expect(comparison).toContainText('Previews unavailable');
    await expect(comparison).not.toContainText('Target met');
    await dialog.getByRole('button', { name: 'New Triage' }).click();
    await dialog.getByRole('button', { name: 'Start Triage' }).click();
    await expect(comparison).toContainText('Target met');
    await expect(comparison).toContainText('1 of 1 keeper found');
    await expect(dialog.getByText('Matched · Rank 1')).toBeVisible();
    await dialog.getByTitle('Inspect scene.webp').click();
    await expect(enlarged.getByText('Matched · Rank 1')).toBeVisible();
    await window.keyboard.press('Escape');
    const inspectSkipped = dialog.getByRole('button', { name: 'Inspect 3 skipped photos' });
    await inspectSkipped.click();
    await expect(comparison).toContainText('Over 30% budget');
    await expect(comparison).not.toContainText('Target met');
    await expect(dialog.getByText(/Including extra frames opened/)).toContainText('4 of 4');
    await expect(extras.getByText(/Preview unavailable/)).toHaveCount(3);
    await extras.getByRole('button', { name: '0.webp', exact: true }).click();
    await expect(dialog.getByText('2 selected · 1 extra')).toBeVisible();
    await extras.getByRole('button', { name: 'Close comparison' }).click();
    await inspectSkipped.click();
    await expect(dialog.getByText(/Including extra frames opened/)).toContainText('4 of 4');
    const damaged = info.outputPath('damaged');
    await fs.mkdir(damaged);
    await fs.writeFile(path.join(damaged, 'unreadable.webp'), Buffer.from([9]));
    await dialog.getByRole('button', { name: 'New Triage' }).click();
    await dialog.getByTitle('Remove comparison').click();
    await app.evaluate(({ dialog }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
    }, damaged);
    await dialog.getByRole('button', { name: 'Browse' }).click();
    await expect(dialog.getByText('1 distinct photo', { exact: true })).toBeVisible();
    await dialog.getByRole('button', { name: 'Start Triage' }).click();
    await expect(dialog.getByRole('alert')).toContainText('No photos could be scored');
    await expect(dialog.getByRole('button', { name: 'Copy to Folder' })).toBeDisabled();
    await dialog.getByRole('button', { name: 'Inspect 1 skipped photo' }).click();
    await expect(extras.getByText('unreadable.webp')).toBeVisible();
    expect(errors).toEqual([]);
    expect(loggedPhotoRequest).toBe(false);
  } finally {
    await app.close();
  }
});

test('a renamed file cannot put a completed decision back into a blind pass', async () => {
  const info = test.info();
  const folder = info.outputPath('draft');
  await fs.mkdir(folder);
  for (const name of ['1.webp', '2.webp', '3.webp']) {
    await fs.copyFile(path.resolve('../webapp/public/samples', name), path.join(folder, name));
  }
  const app = await launchDesktop(info);
  try {
    const window = await app.firstWindow();
    await app.evaluate(({ dialog }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
    }, folder);
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    const button = (name: string) => dialog.getByRole('button', { name, exact: true });
    async function resume() {
      await window.getByRole('button', { name: 'Check my picks' }).click({ timeout: 20000 });
      await button('Browse').click();
      await expect(dialog.getByText('3 distinct photos')).toBeVisible();
      await button('Blind review').click();
      await expect(button('Keep')).toBeEnabled();
    }
    await resume();
    await button('Keep').click();
    await button('Pass').click();
    await expect(dialog.getByText('3.webp', { exact: true })).toBeVisible();
    await window.reload();
    await fs.rename(path.join(folder, '1.webp'), path.join(folder, 'last.webp'));
    await fs.rename(path.join(folder, '3.webp'), path.join(folder, '0.webp'));
    await resume();
    await expect(dialog.getByText('0.webp', { exact: true })).toBeVisible();
    await expect(dialog.getByText('Photo 3 of 3')).toBeVisible();
    await window.keyboard.press('Backspace');
    await expect(dialog.getByText('2.webp', { exact: true })).toBeVisible();
    await button('Pass').click();
    await button('Keep').click();
    const choices = dialog.getByRole('group', { name: 'Your choices' });
    await expect(choices.getByRole('button')).toHaveCount(2);
    await expect(button('Reconsider last.webp, kept')).toBeVisible();
    await expect(button('Reconsider 0.webp, kept')).toBeVisible();
  } finally {
    await app.close();
  }
});

test('a projection cannot confirm a shortlist with missing previews', async () => {
  const info = test.info();
  const album = info.outputPath('album');
  const keepers = info.outputPath('keepers');
  for (const dir of [album, keepers]) await fs.mkdir(dir, { recursive: true });

  // Equal Quick scores break ties by content hash. Pick the first one before ranking.
  const source = await fs.readFile(path.resolve('../webapp/public/samples/1.webp'));
  const copies = new Map<string, Buffer>();
  for (let i = 0; i < 4; i++) {
    const data = Buffer.concat([source, Buffer.from(String(i))]);
    copies.set(createHash('sha256').update(data).digest('hex'), data);
    await fs.writeFile(path.join(album, i + '.webp'), data);
  }
  await fs.writeFile(path.join(keepers, 'chosen'), copies.get([...copies.keys()].sort()[0])!);
  const app = await launchDesktop(info);
  const choose = (dir: string) =>
    app.evaluate(({ dialog }, folder) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [folder] });
    }, dir);
  let release!: () => void;
  const delayed = new Promise<void>((resolve) => (release = resolve));
  try {
    const window = await app.firstWindow();
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    const comparison = dialog.getByRole('region', { name: 'Keeper test' });
    const button = (name: string) => dialog.getByRole('button', { name, exact: true });
    const frame = window.frameLocator('iframe[title="Selection results"]');
    async function checkReport(status: string) {
      await expect(comparison).toContainText(status, { timeout: 15000 });
      await expect(comparison).toContainText('1 of 1 keeper found');
      await button('Explore results').click();
      await expect(frame.locator('#original')).toContainText(status);
      if (status !== 'Target met')
        await expect(frame.locator('#original')).not.toContainText('Target met');
      await expect(frame.locator('#personalVerdict')).toHaveText('Projected to reach 90%');
      await expect(frame.locator('#personalVerdict')).not.toHaveClass(/pass/);
      await window.getByRole('button', { name: 'Close report' }).click();
    }

    await choose(album);
    await window.getByRole('button', { name: 'Check my picks' }).click({ timeout: 20000 });
    await dialog.getByLabel('Triage mode').selectOption('quick');
    await button('Browse').click();
    await expect(dialog.getByText('4 distinct photos')).toBeVisible();
    await choose(keepers);
    await button('Choose keeper folder').click();
    await expect(dialog.getByText('1 matched keeper')).toBeVisible();
    await window.route(
      '**/api/photos/preview?**',
      async (route) => {
        await delayed;
        await route.fulfill({ status: 409 });
      },
      { times: 1 },
    );
    await button('Start Triage').click();
    await button('Compare saved rankings').click({ timeout: 15000 });
    await checkReport('Check all previews to confirm');
    release();
    await checkReport('Previews unavailable');
    await button('New Triage').click();
    await button('Start Triage').click();
    await button('Compare saved rankings').click();
    await checkReport('Target met');
    // Same exact hits and choices, but we have already seen the other settings.
    await button('New Triage').click();
    await dialog.getByLabel(/Show one per burst/).check();
    await button('Start Triage').click();
    await expect(comparison).toContainText('The first test used a different ranking');
    await button('Compare saved rankings').click();
    await checkReport('Exploratory comparison');
  } finally {
    release();
    await app.close();
  }
});

test('a failed blind preview cannot reveal or mark a different original', async () => {
  const info = test.info();
  const folder = info.outputPath('swapped');
  await fs.mkdir(folder);
  const first = path.join(folder, '1.webp');
  const second = path.join(folder, '2.webp');
  for (const name of ['1.webp', '2.webp']) {
    await fs.copyFile(path.resolve('../webapp/public/samples', name), path.join(folder, name));
  }
  const broken = path.join(folder, '3.webp');
  await fs.writeFile(broken, Buffer.from('cannot decode'));
  const app = await launchDesktop(info);
  try {
    const window = await app.firstWindow();
    await app.evaluate(({ dialog, shell }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
      shell.showItemInFolder = (file) => {
        process.env.LAST_REVEALED = file;
      };
    }, folder);
    const revealed = () => app.evaluate(() => process.env.LAST_REVEALED);
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    const button = (name: string) => dialog.getByRole('button', { name, exact: true });
    await window.getByRole('button', { name: 'Check my picks' }).click({ timeout: 20000 });
    await button('Browse').click();
    await expect(dialog.getByText('3 distinct photos')).toBeVisible();
    await window.route(
      '**/api/photos/preview?**',
      async (route) => {
        const temp = path.join(folder, 'temp');
        await fs.rename(first, temp);
        await fs.rename(second, first);
        await fs.rename(temp, second);
        await route.continue();
      },
      { times: 1 },
    );
    await button('Blind review').click();
    await expect(button('Keep')).toBeDisabled();
    await button('Show in folder').click();
    await expect(dialog.getByText('2.webp', { exact: true })).toBeVisible();
    await expect(dialog.getByText(/This photo moved/)).toBeVisible();
    await expect(button('Keep')).toBeEnabled();
    expect(await revealed()).toBeUndefined();
    await button('Keep').click();
    await expect(dialog.getByText('1.webp', { exact: true })).toBeVisible();
    await button('Pass').click();
    await expect(button('Keep')).toBeDisabled();
    // An unchanged but undecodable file still has a manual fallback.
    await button('Show in folder').click();
    await expect(button('Pass')).toBeEnabled();
    await expect.poll(revealed).toBe(await fs.realpath(broken));
    await button('Pass').click();
    await expect(button('Reconsider 2.webp, kept')).toBeVisible();
    await button('Seal choices').click();
    await expect(dialog.getByText('Testing against 1 sealed keeper')).toBeVisible();
  } finally {
    await app.close();
  }
});
