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
    expect(errors).toEqual([]);
  } finally {
    await app.close();
  }
});
