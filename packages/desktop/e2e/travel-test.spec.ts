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
        if (primary || i >= 90) {
          const answers = primary ? 'AI picks' : 'Shuffled edit';
          await fs.copyFile(path.join(folder, name), path.join(root, answers, name));
        }
      }
    }

    const digest = (ids: string[]) => createHash('sha256').update(ids.sort().join('\n')).digest('hex');
    await fs.writeFile(
      path.join(root, 'AI picks', '.photo-score-strongest.json'),
      JSON.stringify({ collection: digest(inputs), edit: digest(keepers), strongest: strongest.sort() }),
    );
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
