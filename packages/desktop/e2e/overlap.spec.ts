import { createHash } from 'crypto';
import * as fs from 'fs/promises';
import * as path from 'path';
import { test, expect } from '@playwright/test';
import { launchDesktop } from './desktop';

test('later scores in a batch count when reusing one photo under another name', async () => {
  const info = test.info();
  const album = info.outputPath('album');
  const overlap = info.outputPath('overlap');
  await fs.mkdir(album);
  await fs.mkdir(overlap);
  for (const name of ['1.webp', '2.webp', '3.webp']) {
    await fs.copyFile(path.resolve('../webapp/public/samples', name), path.join(album, name));
  }
  await fs.copyFile(
    path.resolve('../webapp/public/samples/4.webp'),
    path.join(overlap, 'new.webp'),
  );
  const app = await launchDesktop(info);
  const choose = (folder: string) =>
    app.evaluate(({ dialog }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
    }, folder);
  try {
    const window = await app.firstWindow();
    const requests: { image_path: string; image_id: string }[] = [];
    window.on('request', (request) => {
      if (request.url().endsWith('/inference/quick-score')) requests.push(request.postDataJSON());
    });
    await choose(album);
    await window.getByTitle('Add folder').click({ timeout: 20000 });
    await window.getByRole('button', { name: 'Score All (3)' }).click();
    await expect(window.getByText('3/3 scored')).toBeVisible({ timeout: 20000 });
    expect(requests).toHaveLength(3);
    for (const { image_path, image_id } of requests) {
      expect(image_id).toBe(
        createHash('sha256')
          .update(await fs.readFile(image_path))
          .digest('hex'),
      );
    }
    await fs.copyFile(requests[2].image_path, path.join(overlap, 'renamed.webp'));

    // Go straight to a fresh test, without reopening the scored library.
    await window.getByTitle('Triage Photos').click();
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    await choose(overlap);
    await dialog.getByRole('button', { name: 'Browse' }).click();
    await expect(dialog.getByText('2 distinct photos')).toBeVisible();
    await dialog.getByText('Check my picks', { exact: true }).click();
    await dialog.getByRole('button', { name: 'Blind review' }).click();
    await expect(dialog.getByText(/Previously ranked on this device/)).toBeVisible();
    await expect(dialog.getByText(/exploratory/)).toBeVisible();
  } finally {
    await app.close();
  }
});
