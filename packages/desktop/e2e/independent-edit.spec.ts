import { createHash } from 'crypto';
import * as fs from 'fs/promises';
import * as path from 'path';
import { expect, test } from '@playwright/test';
import { launchDesktop } from './desktop';

test('independent AI edit is verified before ranking and survives reopening', async () => {
  const info = test.info();
  const folder = info.outputPath('originals');
  const output = info.outputPath('editor');
  for (const dir of [folder, output]) await fs.mkdir(dir, { recursive: true });
  const originals: Buffer[] = [];
  for (let i = 1; i <= 8; i++) {
    const source = await fs.readFile(path.resolve('../webapp/public/samples', i + '.webp'));
    for (const letter of ['a', 'b']) {
      const file = Buffer.concat([source, Buffer.from(letter)]);
      await fs.writeFile(path.join(folder, i + letter + '.webp'), file);
      originals.push(file);
    }
  }
  const digest = (file: Buffer) => createHash('sha256').update(file).digest('hex');
  originals.sort((a, b) => digest(a).localeCompare(digest(b)));
  const app = await launchDesktop(info);
  try {
    const window = await app.firstWindow();
    const errors: string[] = [];
    window.on('pageerror', (err) => errors.push(err.message));
    const select = (directory: string) => app.evaluate(({ dialog, shell }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
      shell.showItemInFolder = (name) => {
        if (!name.endsWith('BRIEF.md')) throw Error('Expected the editor’s brief.');
      };
    }, directory);
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    const button = (name: string) => dialog.getByRole('button', { name, exact: true });
    const start = button('Start Triage');
    await select(folder);
    await window.getByRole('button', { name: 'Check my picks' }).click();
    await dialog.getByLabel('Triage mode').selectOption('quick');
    await button('AI edit').click();
    await expect(button('Create sheets')).not.toBeVisible();
    await button('Browse').click();
    await expect(dialog.getByText('16 distinct photos')).toBeVisible();
    await expect(start).toBeDisabled();
    await window.screenshot({ path: info.outputPath('editor-setup.png'), scale: 'css' });
    await select(output);
    await button('Create sheets').click();
    await expect(button('Show sheets')).toBeEnabled();
    await button('Show sheets').click();
    const [root] = await fs.readdir(output);
    const packet = path.join(output, root);
    const sheets = path.join(packet, 'sheets');
    expect((await fs.readdir(sheets)).sort()).toEqual(['00001.jpg', 'BRIEF.md']);
    const brief = await fs.readFile(path.join(sheets, 'BRIEF.md'), 'utf8');
    const code = brief.match(/Reply with ([a-f0-9]{12}) /)?.[1];
    expect(code).toBeTruthy();
    expect(brief).not.toContain(folder);
    const reply = dialog.getByLabel('Editor’s reply');
    const save = button('Save and use reply');
    await expect(save).toBeDisabled();
    await window.screenshot({ path: info.outputPath('editor-reply.png'), scale: 'css' });
    await reply.fill('bad-code 3 12');
    await save.click();
    await expect(dialog.getByRole('alert')).toContainText('do not match');
    await expect(start).toBeDisabled();
    await expect(fs.stat(path.join(packet, 'edit'))).rejects.toThrow();
    await button('Close triage').click();

    await select(folder);
    await window.getByRole('button', { name: 'Check my picks' }).click();
    await dialog.getByLabel('Triage mode').selectOption('quick');
    await button('Browse').click();
    await expect(dialog.getByText('16 distinct photos')).toBeVisible();
    await button('AI edit').click();
    await select(packet);
    await button('Open existing test').click();
    await reply.fill(code + '\n3 12');
    await save.click();
    await expect(dialog.getByText('2 matched keepers')).toBeVisible();
    const keepers = path.join(packet, 'edit', 'keepers');
    const [note, ...files] = (await fs.readdir(keepers)).sort();
    expect(note).toBe('.photo-score-strongest.json');
    const opening = JSON.parse(await fs.readFile(path.join(keepers, note), 'utf8'));
    expect(opening.strongest).toEqual([digest(originals[2])]);
    expect(files).toHaveLength(2);
    for (const [i, id] of [3, 12].entries()) {
      expect(digest(await fs.readFile(path.join(keepers, files[i])))).toBe(digest(originals[id - 1]));
    }
    await start.click();
    const comparison = dialog.getByRole('region', { name: 'Keeper test' });
    await expect(comparison).toContainText('25% to review', { timeout: 15000 });
    await expect(comparison).toContainText(/Top 2 overlap · [0-2]\/2/);
    await expect(comparison).toContainText(/First pick · [01]\/1/);
    await expect(comparison).toContainText(/First pick in shortlist · [01]\/1/);
    await expect(comparison).toContainText(/\d of 2 keepers found/);
    await expect(dialog.getByText('4 of 4 selected')).toBeVisible();
    await window.screenshot({ path: info.outputPath('editor-results.png'), scale: 'css' });
    await comparison.getByRole('button', { name: 'Compare edits' }).click();
    const edits = window.getByRole('dialog', { name: 'Compare edits' });
    await expect(edits.getByRole('button', { name: 'First pick' })).toHaveAttribute('aria-pressed', 'true');
    await expect(edits.getByRole('region', { name: /Reference/ }).getByRole('button')).toHaveCount(1);
    await edits.getByRole('button', { name: 'Top 2' }).click();
    await expect(edits.getByRole('region', { name: /Reference/ }).getByRole('button')).toHaveCount(2);
    await expect(edits).toContainText('4 of 16 reviewed');
    await window.keyboard.press('Escape');
    await expect(comparison).toBeVisible();
    expect(errors).toEqual([]);
  } finally {
    await app.close();
  }
});

test('reveal page counts a hidden photo shared by both edits only once', async () => {
  const info = test.info();
  const inputs = info.outputPath('originals');
  const keepers = info.outputPath('keepers');
  for (const dir of [inputs, keepers]) await fs.mkdir(dir, { recursive: true });
  const image = await fs.readFile(path.resolve('../webapp/public/samples/1.webp'));
  const photos = Array.from({ length: 16 }, (_, i) => Buffer.concat([image, Buffer.from([i])]));
  const digest = (photo: Buffer) => createHash('sha256').update(photo).digest('hex');
  // Visually identical inputs sort by digest. Ranks 2 and 3 occur in both rows.
  photos.sort((a, b) => digest(a).localeCompare(digest(b)));
  for (const [i, photo] of photos.entries()) {
    const name = String(i + 1) + '.webp';
    await fs.writeFile(path.join(inputs, name), photo);
    if ([1, 2, 3, 7].includes(i + 1)) await fs.writeFile(path.join(keepers, name), photo);
  }
  const app = await launchDesktop(info);
  try {
    const win = await app.firstWindow();
    const choose = (folder: string) => app.evaluate(({ dialog }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
    }, folder);
    await win.getByRole('button', { name: 'Check my picks' }).click();
    const modal = win.getByRole('dialog', { name: 'Photo Triage' });
    const button = (name: string) => modal.getByRole('button', { name, exact: true });
    await choose(inputs);
    await button('Browse').click();
    await expect(modal.getByText('16 distinct photos')).toBeVisible();
    await modal.getByLabel('Triage mode').selectOption('quick');
    await button('Top 5%').click();
    await choose(keepers);
    await button('Choose keeper folder').click();
    await expect(modal.getByText('4 matched keepers')).toBeVisible();
    await button('Start Triage').click();
    const report = modal.getByRole('region', { name: 'Keeper test' });
    await report.getByRole('button', { name: 'Compare edits' }).click({ timeout: 30000 });
    const compare = win.getByRole('dialog', { name: 'Compare edits' });
    const batch = compare.getByRole('button', { name: /Reveal page/ });
    const differences = compare.getByLabel('Differences only');
    await expect(compare).toContainText('3 of 4 in both edits');
    await expect(compare.locator('img')).toHaveCount(2);
    await expect(batch).toHaveText('Reveal page · +4 reviews');
    await expect(compare).toContainText('Revealing this page would exceed the budget');
    await differences.check();
    await expect(batch).toHaveText('Reveal page · +2 reviews');
    await expect(compare).not.toContainText('exceed the budget');
    await differences.uncheck();
    await batch.click();
    await expect(compare).toContainText('5 of 16 reviewed');
    await expect(compare.locator('img')).toHaveCount(8);
    await expect(batch).toHaveCount(0);
    await expect(compare).toContainText('Over budget');
    await win.keyboard.press('Escape');
    await expect(report).toContainText('1 of 4 keepers found');
    await expect(report).toContainText('Over 30% budget');
  } finally {
    await app.close();
  }
});
