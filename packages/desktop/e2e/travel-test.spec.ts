import { createHash } from 'crypto';
import * as fs from 'fs/promises';
import * as path from 'path';
import { test, expect } from '@playwright/test';
import { launchDesktop } from './desktop';

async function createTravelTest(root: string) {
  // Identical pixels rank in digest order. One unanimous pick lies outside the second shortlist.
  for (const name of ['AI picks', 'Second edit', 'Shuffled edit']) {
    await fs.mkdir(path.join(root, name), { recursive: true });
  }
  const inputs: string[] = [];
  const keepers: string[] = [];
  const strongest: string[] = [];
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
    for (const [i, { name, hash }] of files.entries()) {
      inputs.push(hash);
      // 18/20 overall still leaves one folder below the goal.
      const primary = n === 1 ? i < 10 : i < 8 || i === 45 || i === 46;
      if (primary) keepers.push(hash);
      if (n === 1 ? i < 5 : [2, 5, 6, 45, 46].includes(i)) strongest.push(hash);
      const picks = [
        primary && 'AI picks',
        (i < 6 || [20, 21, 45, 46].includes(i)) && 'Second edit',
        (i < 4 || (i >= 40 && i <= 45)) && 'Shuffled edit',
      ];
      for (const edit of picks) {
        if (edit) await fs.copyFile(path.join(folder, name), path.join(root, edit, name));
      }
    }
  }

  const digest = (ids: string[]) => createHash('sha256').update(ids.sort().join('\n')).digest('hex');
  await fs.writeFile(
    path.join(root, 'AI picks', '.photo-score-strongest.json'),
    JSON.stringify({ collection: digest(inputs), edit: digest(keepers), strongest: strongest.sort() }),
  );
}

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

    await createTravelTest(root);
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
    const all = results.getByRole('group', { name: 'All folders' });
    await expect(all).toContainText('1 of 2 folders reached 90% recall within budget');
    await expect(all).toContainText('18 of 20 (90% overall)');
    const agreement = all.getByRole('group', { name: 'Editor agreement' });
    await expect(agreement).toContainText('Top 5 overlap · 6/10 (60%)');
    await expect(agreement).toContainText('Top 10 overlap · 18/20 (90%)');
    await expect(agreement).toContainText('Strongest 5 in shortlist · 8/10 (80%)');
    await expect(all).toContainText('Previews loaded in 1 of 2');
    await all.getByRole('button', { name: 'Next folder below 90%' }).click();
    await expect(trip(2)).toHaveAttribute('aria-pressed', 'true');
    await expect(trip(2)).toContainText('Below 90% recall');
    await expect(modal.getByRole('region', { name: 'Keeper test' })).toContainText('8 of 10');
    const selected = modal.getByRole('region', { name: 'Keeper test' });
    await expect(selected).toContainText('Top 5 overlap · 1/5');
    await expect(selected).toContainText('Top 10 overlap · 8/10');
    await expect(selected).toContainText('Strongest 5 in shortlist · 3/5');
    await expect(all).toContainText('Previews loaded in 2 of 2');
    await expect(all).toContainText('1 of 2 folders reached 90% recall within budget');
    await selected.getByRole('button', { name: 'Compare edits' }).click();
    const compare = win.getByRole('dialog', { name: 'Compare edits' });
    const appRow = compare.getByRole('region', { name: 'Photo Scorer' });
    const reference = compare.getByRole('region', { name: /Reference/ });
    await expect(compare).toContainText('1 of 5 in both edits');
    await expect(compare).toContainText('Revealing another photo would exceed the budget');
    await expect(appRow.locator('img')).toHaveCount(5);
    await expect(reference.locator('img')).toHaveCount(3);
    await expect(reference.getByRole('button', { name: /Reveal/ })).toHaveCount(2);
    await expect(compare.getByRole('button', { name: 'Reveal page · +2 reviews' })).toBeVisible();
    await compare.getByRole('checkbox', { name: 'Differences only' }).check();
    await expect(appRow.getByRole('button')).toHaveCount(4);
    await expect(reference.getByRole('button')).toHaveCount(4);
    await reference.getByRole('button', { name: /Inspect .*Rank 7$/ }).click();
    const preview = win.getByRole('dialog', { name: 'Inspect photo' });
    await expect(preview).toContainText('2 of 2');
    await expect(preview.getByRole('button', { name: 'Next photo' })).toBeDisabled();
    await win.keyboard.press('Escape');
    await expect(compare).toBeVisible();
    await compare.getByRole('button', { name: 'Top 10' }).click();
    await expect(compare).toContainText('8 of 10 in both edits');
    await compare.getByRole('button', { name: 'Next picks' }).click();
    await expect(compare).toContainText('6–10 of 10');
    await expect(compare).toContainText('30 of 100 reviewed');
    await reference.getByRole('button', { name: /Reveal Rank 46/ }).click();
    await expect(compare).toContainText('31 of 100 reviewed');
    await expect(reference.locator('img')).toHaveCount(4);
    await expect(compare.getByRole('button', { name: /Reveal page/ })).toHaveCount(0);
    await expect(reference.getByRole('button', { name: /Reveal Rank 47/ })).toBeVisible();
    await compare.getByRole('button', { name: 'Top 5' }).click();
    await expect(reference.locator('img')).toHaveCount(4);
    await expect(compare).toContainText('1 of 5 in both edits');
    await win.keyboard.press('Escape');
    await expect(compare).not.toBeVisible();
    await expect(selected).toContainText('8 of 10');
    await expect(selected).toContainText('Over 30% budget');
    await trip(1).click();
    await selected.getByRole('button', { name: 'Compare edits' }).click();
    await expect(compare).toContainText('5 of 5 in both edits');
    await expect(compare).not.toContainText('Revealing another photo');
    await expect(compare.getByRole('button', { name: /Reveal page/ })).toHaveCount(0);
    await expect(compare.getByRole('checkbox', { name: 'Differences only' })).toBeDisabled();
    await expect(compare).toContainText('30 of 100 reviewed');
    await compare.getByRole('button', { name: 'Close comparison' }).click();
    await trip(2).click();
    await selected.getByRole('button', { name: 'Compare edits' }).click();
    await expect(compare).toContainText('31 of 100 reviewed');
    await expect(reference.locator('img')).toHaveCount(4);
    expect(errors).toEqual([]);
  } finally {
    await app.close();
  }
});

test('compare three AI edits without increasing the budget until a missed pick is revealed', async () => {
  const info = test.info();
  const root = info.outputPath('profile', '.photo_score', 'examples', 'travel-15');
  await createTravelTest(root);
  const app = await launchDesktop(info);
  try {
    const win = await app.firstWindow();
    await win.getByRole('button', { name: 'Check my picks' }).click({ timeout: 20000 });
    const modal = win.getByRole('dialog', { name: 'Photo Triage' });
    await modal.getByLabel('Travel reference').selectOption('all');
    await expect(modal.getByText(/The first edit sets the target/)).toBeVisible();
    await modal.getByRole('button', { name: 'Load sample trips' }).click();
    await expect(modal.getByText('All three AI edits · First edit sets the target')).toBeVisible();
    await modal.getByLabel('Triage mode').selectOption('quick');
    await modal.getByRole('button', { name: 'Start Triage' }).click();

    const totals = modal.getByRole('group', { name: 'All folders' });
    await expect(totals).toContainText('1 of 2 folders reached 90% recall', { timeout: 30000 });
    const counts = totals.getByRole('group', { name: 'AI picks in initial shortlist' });
    await expect(counts).toContainText('First edit (target) · 18/20');
    await expect(counts).toContainText('Second edit · 16/20');
    await expect(counts).toContainText('Shuffled edit · 8/20');
    await expect(counts).toContainText('Unanimous picks found · 8/9');

    const selected = modal.getByRole('region', { name: 'Keeper test' });
    await expect(selected).toContainText('Unanimous picks found · 4/4');
    await totals.getByRole('button', { name: 'Next trip with a missed unanimous pick' }).click();
    await expect(selected).toContainText('Unanimous picks found · 4/5');
    const reveal = selected.getByRole('button', { name: /Show 1 missed unanimous pick/ });
    await expect(reveal).toContainText('+1 review (over budget)');
    await selected.getByRole('button', { name: 'Compare edits' }).click();
    const compare = win.getByRole('dialog', { name: 'Compare edits' });
    const common = compare.getByRole('button', { name: /Reveal Rank 46, one extra review, picked in all three AI edits/ });
    await expect(common).toContainText('3/3');
    await expect(common.locator('img')).toHaveCount(0);
    await expect(compare).toContainText('30 of 100 reviewed');
    await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setContentSize(800, 600));
    await expect.poll(() => win.evaluate(() => window.innerWidth)).toBeLessThanOrEqual(820);
    const bottom = await compare.evaluate(el => {
      const last = el.querySelectorAll('section')[1];
      return last.getBoundingClientRect().bottom - el.querySelector('footer')!.getBoundingClientRect().top;
    });
    expect(bottom).toBeLessThanOrEqual(0);
    await win.keyboard.press('Escape');
    await reveal.click();
    const extras = modal.getByRole('region', { name: 'Extra photos' });
    await expect(extras).toContainText('Missed unanimous picks');
    await expect(extras.locator('img')).toHaveCount(1);
    await expect(selected).toContainText('Over 30% budget');
    await extras.getByRole('button', { name: 'Close comparison' }).click();
    await expect(reveal).not.toContainText('+1 review');
    await selected.getByRole('button', { name: 'Compare edits' }).click();
    await expect(compare).toContainText('31 of 100 reviewed');
    await expect(common).toHaveCount(0);
    await expect(compare.getByRole('button', { name: /Reveal Rank 47/ })).toBeVisible();
    await expect(counts).toContainText('Unanimous picks found · 8/9');
    await win.screenshot({ path: info.outputPath('unanimous.png'), scale: 'css' });
    await win.keyboard.press('Escape');
    await win.reload();
    await expect(selected).toContainText('Unanimous picks found · 4/5', { timeout: 15000 });
    await expect(selected).toContainText('Over 30% budget');
    await expect(reveal).not.toContainText('+1 review');
    const snapshot = info.outputPath('three-edits.txt');
    await app.evaluate(({ session }, file) => {
      session.defaultSession.once('will-download', (_event, item) => item.setSavePath(file));
    }, snapshot);
    await modal.getByRole('button', { name: 'Save test summary' }).click();
    await expect.poll(() => fs.readFile(snapshot, 'utf8').catch(() => '')).toContain(
      'First (target) 18/20. Second 16/20. Shuffled 8/20. Unanimous picks found 8/9.',
    );
    expect(await fs.readFile(snapshot, 'utf8')).toContain('Review  31/100 photos (31.0%).');
  } finally {
    await app.close();
  }
});

test('compare similar picks only within the visible trip and keep the original budget', async () => {
  test.skip(process.platform !== 'darwin', 'Apple Vision requires macOS.');
  test.setTimeout(120000);
  const info = test.info();
  await createTravelTest(info.outputPath('profile', '.photo_score', 'examples', 'travel-15'));
  const app = await launchDesktop(info);
  try {
    const win = await app.firstWindow();
    const errors: string[] = [];
    const requests: string[] = [];
    win.on('pageerror', error => errors.push(error.message));
    win.on('request', request => {
      if (/\/(similar-picks|extras)\b/.test(request.url())) {
        requests.push(request.method() + ' ' + request.url().split('/').pop());
      }
    });
    await win.getByRole('button', { name: 'Check my picks' }).click({ timeout: 20000 });
    const modal = win.getByRole('dialog', { name: 'Photo Triage' });
    await modal.getByRole('button', { name: 'Load sample trips' }).click();
    await expect(modal.getByText('Testing against AI picks')).toBeVisible();
    test.skip(!await modal.locator('option[value="apple"]').count(), 'Apple Vision unavailable.');
    await modal.getByLabel('Triage mode').selectOption('apple');
    await modal.getByRole('button', { name: 'Start Triage' }).click();
    const section = modal.getByRole('region', { name: 'Possible repeats' });
    const open = section.getByRole('button', { name: 'Compare similar picks' });
    await expect(open).toBeVisible({ timeout: 60000 });
    const report = modal.getByRole('region', { name: 'Keeper test' });
    await expect(report).toContainText('30% to review');
    // Let all 30 previews finish before comparing the full verdict text.
    // The pending verdict can change while a pair is open.
    await modal.locator('button[aria-pressed][aria-label$=".webp"] img').last().scrollIntoViewIfNeeded();
    await expect(report).toContainText('Target met', { timeout: 15000 });
    const before = await report.textContent();
    expect(requests).toEqual([]);
    await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].setContentSize(800, 600));
    await open.click();
    await expect(section).toContainText('Pair 1 of 5', { timeout: 15000 });
    await expect(section.getByRole('button', { name: 'Previous pair' })).toBeDisabled();
    await expect(section.locator('img')).toHaveCount(2);
    const keep = section.getByRole('button', { name: /^Keep rank 1 · 1-/ });
    await expect(keep).toHaveAttribute('aria-pressed', 'true');
    const name = (await keep.getAttribute('aria-label'))!.split(' · ')[1];
    const card = modal.getByRole('button', { name, exact: true });
    await expect(card).toHaveAttribute('aria-pressed', 'true');
    await win.screenshot({ path: info.outputPath('pairs.png'), scale: 'css' });
    const fits = await section.evaluate(el => {
      const area = el.getBoundingClientRect();
      return area.top >= 0 && area.bottom <= window.innerHeight && el.scrollWidth <= el.clientWidth &&
        [...el.querySelectorAll('button')].every(button => {
          const {x, y, width, height} = button.getBoundingClientRect();
          return button.contains(document.elementFromPoint(x + width / 2, y + height / 2));
        });
    });
    expect(fits).toBe(true);
    await keep.click();
    await expect(card).toHaveAttribute('aria-pressed', 'false');
    await expect(modal).toContainText('59 of 60 selected');
    await section.getByRole('button', { name: /^Inspect rank 1 ·/ }).click();
    const detail = win.getByRole('dialog', { name: 'Inspect photo' });
    await expect(detail.getByRole('img', { name })).toBeVisible();
    await expect(detail.getByText('1 of 2', { exact: true })).toBeVisible();
    await win.keyboard.press('Space');
    await expect(detail.getByRole('button', { name: 'Selected · Space' })).toHaveAttribute('aria-pressed', 'true');
    await win.keyboard.press('ArrowRight');
    await expect(detail.getByRole('button', { name: 'Next photo' })).toBeDisabled();
    await win.keyboard.press('Escape');
    await expect(keep).toHaveAttribute('aria-pressed', 'true');
    await expect(modal).toContainText('60 of 60 selected');
    const next = section.getByRole('button', { name: 'Next pair' });
    for (let i = 2; i <= 5; i++) {
      await next.click();
      await expect(section).toContainText(`Pair ${i} of 5`);
    }
    await expect(next).toBeDisabled();
    await section.getByRole('button', { name: 'Close pairs' }).click();
    await open.click();
    await expect(section).toContainText('Pair 5 of 5');
    expect(await report.textContent()).toBe(before);
    await modal.getByRole('button', { name: /^Trip 2/ }).click();
    await expect(section.locator('img')).toHaveCount(0);
    await open.click();
    await expect(section).toContainText('Pair 1 of 5', { timeout: 15000 });
    await expect(section.getByRole('button', { name: /^Keep rank 1 · 2-/ })).toBeVisible();
    expect(requests).toEqual(['POST similar-picks?folder=0', 'POST similar-picks?folder=1']);
    expect(errors).toEqual([]);
  } finally {
    await app.close();
  }
});
