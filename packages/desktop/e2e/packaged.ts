import { expect, test, type ElectronApplication, type Page } from '@playwright/test';
import * as fs from 'fs/promises';
import * as path from 'path';

export function packagedPath() {
  if (process.env.PHOTO_SCORE_TEST_APP) return process.env.PHOTO_SCORE_TEST_APP;
  if (process.platform === 'darwin') {
    return path.resolve('release/mac-arm64/Photo Scorer.app/Contents/MacOS/Photo Scorer');
  }
  if (process.platform === 'win32') return path.resolve('release/win-unpacked/Photo Scorer.exe');
  return path.resolve('release/linux-unpacked/photo-scorer-desktop');
}

// Use the just-installed worker as a secondary comparison on the same inputs.
export async function compareInstalled(
  app: ElectronApplication,
  window: Page,
  folder: string,
  model: 'Curator' | 'Qwen',
) {
  const keepers = test.info().outputPath('keepers');
  await fs.mkdir(keepers);
  await fs.copyFile(path.join(folder, '1.webp'), path.join(keepers, 'keeper.webp'));
  await app.evaluate(({ dialog }, dir) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
  }, keepers);
  const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
  const primary = dialog.getByLabel('Triage mode');
  const original = await primary.inputValue();
  await primary.selectOption('quick');
  const extra = dialog.getByLabel(
    model === 'Qwen' ? 'Compare with Qwen critiques' : 'Compare with Curator',
    { exact: true },
  );
  await expect(extra).toHaveCount(0);
  await dialog.getByText('Check my picks', { exact: true }).click();
  await dialog.getByRole('button', { name: 'Choose keeper folder' }).click();
  await expect(extra).not.toBeChecked();
  await extra.check();
  await window.screenshot({ path: test.info().outputPath('compare-setup.png'), scale: 'css' });
  await dialog.getByRole('button', { name: 'Start Triage' }).click();
  const saved = dialog.getByRole('button', { name: 'Compare saved rankings' });
  const table = dialog.getByRole('table', { name: 'Saved rankings' });
  if (model === 'Qwen') {
    // Two photos still need real inference. Keep the primary shortlist and
    // reuse the completed reviews when we rerun the same comparison.
    await expect(dialog.getByRole('status').filter({ hasText: 'Comparing Qwen' })).toBeVisible({
      timeout: 120000,
    });
    await dialog.getByRole('button', { name: 'Skip extra comparisons' }).click();
    await expect(dialog.getByText(/stopped extra comparisons/)).toBeVisible({ timeout: 1200000 });
    await saved.click();
    await expect(table.getByText('Quick · Standout')).toBeVisible();
    await dialog.getByRole('button', { name: 'New Triage' }).click();
    await expect(extra).toBeChecked();
    await dialog.getByRole('button', { name: 'Start Triage' }).click();
  }
  await saved.click({ timeout: 1200000 });
  await expect(table.getByText('Quick · Standout')).toBeVisible();
  await expect(
    table.getByText(model === 'Curator' ? model : 'Qwen · Standout', { exact: true }),
  ).toBeVisible();
  await window.screenshot({ path: test.info().outputPath('comparison.png'), scale: 'css' });
  await dialog.getByRole('button', { name: 'New Triage' }).click();
  await dialog.getByTitle('Remove comparison').click();
  await primary.selectOption(original);
  await app.evaluate(({ dialog }, dir) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
  }, folder);
}
