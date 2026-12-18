import { expect, test, type Page } from '@playwright/test';
import { readFile } from 'node:fs/promises';

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
async function upload(page: Page, files: string[]) {
  await button(page, 'Import photos').click();
  const chooser = page.waitForEvent('filechooser');
  await button(page, 'Choose photos').click();
  await (await chooser).setFiles(files);
  await expect(page.getByRole('status')).toContainText('imported');
}

test.beforeEach(async ({ page }) => {
  await page.goto('/');
  await expect(page.getByText('Mountain escapes')).toBeVisible();
});

test('a fresh installation keeps account routes private and usable', async ({ page }) => {
  const external: string[] = [];
  page.on('request', (req) => {
    if (new URL(req.url()).hostname !== '127.0.0.1') external.push(req.url());
  });
  await page.goto('/login');
  await expect(
    page.getByText('This installation has no cloud account service configured.', { exact: false }),
  ).toBeVisible();
  await page.getByRole('link', { name: 'Use private workspace' }).click();
  await expect(page.getByText('Mountain escapes')).toBeVisible();
  await button(page, 'Settings').click();
  await expect(page.getByRole('link', { name: 'Open cloud account' })).toHaveCount(0);
  expect(external).toEqual([]);
});

test('sample review, navigation, favorites, reset and rescore', async ({ page }, info) => {
  await expect(page.getByRole('heading', { name: '10 photos' })).toBeVisible();
  await page
    .locator('.strip img')
    .evaluateAll((nodes) => Promise.all(nodes.map((img) => (img as HTMLImageElement).decode())));
  await page.screenshot({ path: info.outputPath('desktop.png') });
  await button(page, 'Favorite').click();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByText('Emerald Lake.webp')).toBeVisible();
  await button(page, 'Favorites').click();
  await expect(page.getByText('Alpine Glow.webp')).toBeVisible();
  await page.keyboard.press('f');
  await expect(page.getByText('No favorites yet')).toBeVisible();
  await button(page, 'Browse all photos').click();
  await button(page, 'Grid view').click();
  await button(page, 'View After Dark.webp').click();
  const score = page.locator('.dial strong');
  const original = await score.innerText();
  await button(page, 'Adjust scoring weights').click();
  await page.getByRole('slider').press('Home');
  await expect(score).not.toHaveText(original);
  await button(page, 'Reset weights').click();
  await button(page, 'Done').click();
  await expect(score).toHaveText(original);
  await button(page, 'Expand photo').click();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('local import, duplicates, corrupt file, persistence, CSV and clearing', async ({ page }) => {
  const external: string[] = [];
  page.on('request', (r) => {
    if (r.url().startsWith('https:')) external.push(r.url());
  });
  await upload(page, ['public/samples/1.webp', 'public/samples/2.webp']);
  await button(page, 'Favorite').click();
  await upload(page, ['public/samples/1.webp', 'index.html']);
  await expect(page.getByRole('status')).toContainText('1 duplicate(s) skipped · 1 unreadable');
  await page.reload();
  await button(page, 'Favorites').click();
  await expect(page.getByRole('heading', { name: '1 photo' })).toBeVisible();
  const event = page.waitForEvent('download');
  await button(page, 'Export CSV').click();
  const text = await readFile(await (await event).path(), 'utf8');
  expect(text.split('\r\n')).toHaveLength(2);
  expect(text).toContain('Local estimate');
  expect(external).toEqual([]);
  await button(page, 'Settings').click();
  await button(page, 'Clear library').click();
  await button(page, 'Remove all 2 photos').click();
  await expect(page.getByText('Mountain escapes')).toBeVisible();
  await page.reload();
  await expect(page.getByText('Mountain escapes')).toBeVisible();
});

test('previews survive reload when IndexedDB accepts bytes but rejects blobs', async ({ page }) => {
  await page.addInitScript(() => {
    const put = IDBObjectStore.prototype.put;
    IDBObjectStore.prototype.put = function (value, ...args) {
      if (value?.src instanceof Blob) throw new DOMException('No blobs', 'DataCloneError');
      return put.call(this, value, ...args);
    };
  });
  await page.reload();
  await upload(page, ['public/samples/1.webp', 'public/samples/2.webp']);
  await expect(page.getByRole('alert')).toHaveCount(0);
  await button(page, 'View 1.webp').click();
  await button(page, 'Favorite').click();
  await expect(button(page, 'Favorite')).toHaveAttribute('aria-pressed', 'true');
  await page.reload();
  await button(page, 'Favorites').click();
  await expect(page.getByText('1.webp', { exact: true })).toBeVisible();
  for (const selector of ['.stage img', '.strip img']) {
    await page.locator(selector).evaluate((img) => (img as HTMLImageElement).decode());
  }
  await button(page, 'Remove from library').click();
  await button(page, 'Remove photo').click();
  await expect(page.getByText('No favorites yet')).toBeVisible();
  await page.reload();
  await expect(page.getByText('2.webp', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'View 1.webp' })).toHaveCount(0);
});

test('AI is opt-in, rejects bad responses, caches valid ratings on reload', async ({ page }) => {
  let calls = 0;
  await page.route('https://openrouter.ai/**', async (route) => {
    calls++;
    const body = route.request().postDataJSON();
    expect(body.messages[0].content[1].image_url.url).toMatch(/^data:image\/jpeg;base64,/);
    const result =
      calls === 1
        ? {}
        : {
            composition: 0.8,
            subject_strength: 0.7,
            visual_appeal: 0.8,
            sharpness: 0.9,
            exposure_balance: 0.8,
            noise_level: 0.9,
            critique: 'Distinct ridge.',
            tip: 'Boost shadows.',
          };
    await route.fulfill({ json: { choices: [{ message: { content: JSON.stringify(result) } }] } });
  });
  await upload(page, ['public/samples/1.webp']);
  expect(calls).toBe(0);
  async function submit() {
    await button(page, 'Get AI critique').click();
    await expect(page.getByRole('link', { name: 'desktop app' })).toHaveAttribute(
      'href',
      '/downloads',
    );
    await page.getByLabel('OpenRouter API key').fill('test-key');
    await button(page, 'Send for review').click();
  }
  await submit();
  await expect(page.getByRole('status')).toContainText('Incomplete model response');
  await submit();
  await expect(page.getByText('Distinct ridge.')).toBeVisible();
  await page.reload();
  await expect(page.getByText('Distinct ridge.')).toBeVisible();
  expect(calls).toBe(2);
});

test('a failed AI batch resumes without sending the first review again', async ({ page }) => {
  const calls: string[] = [];
  await page.route('https://openrouter.ai/**', async (route) => {
    const request = route.request();
    expect(request.headers().authorization).toBe('Bearer dummy');
    const body = request.postDataJSON();
    expect(body.model).toBe('google/gemini-3.1-flash-lite');
    calls.push(body.messages[0].content[1].image_url.url);
    if (calls.length === 2) return route.fulfill({ status: 402, json: {} });
    const result = {
      composition: 0.7,
      subject_strength: 0.7,
      visual_appeal: 0.8,
      sharpness: 0.8,
      exposure_balance: 0.8,
      noise_level: 0.9,
      critique: 'Saved review ' + calls.length,
      tip: 'Try a closer crop.',
    };
    await route.fulfill({ json: { choices: [{ message: { content: JSON.stringify(result) } }] } });
  });
  await upload(page, ['public/samples/1.webp', 'public/samples/2.webp', 'public/samples/3.webp']);
  async function reviewBatch(count: number) {
    await page.getByLabel('Sort photos').selectOption('File name');
    await button(page, 'View 2.webp').click();
    await button(page, 'Get AI critique').click();
    const input = page.getByLabel('OpenRouter API key');
    await expect(input).toHaveValue('');
    await input.fill('dummy');
    await page
      .getByLabel('Photos to review')
      .selectOption({ label: 'All ' + count + ' unreviewed photos in this view' });
    await button(page, 'Send for review').click();
  }
  await reviewBatch(3);
  await expect(page.getByRole('status')).toContainText('Insufficient OpenRouter credits.');
  await page.reload();
  await reviewBatch(2);
  await expect(page.getByText('Saved review 3')).toBeVisible();
  await expect(page.getByText('Reviewing 2 of 2')).toHaveCount(0);
  await button(page, 'View 1.webp').click();
  await expect(page.getByText('Saved review 1')).toBeVisible();
  expect(calls).toHaveLength(4);
  expect(calls[1] === calls[2]).toBe(true);
  expect(new Set(calls).size).toBe(3);
});

test('phone layout keeps filmstrip and controls within screen', async ({ page }, info) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByText('Analysis')).toBeInViewport();
  await page.screenshot({ path: info.outputPath('phone.png'), fullPage: true });
  expect(await page.locator('body').evaluate((n) => n.scrollWidth)).toBe(390);
  await button(page, 'Grid view').click();
  await button(page, 'View Open Road.webp').click();
  await expect(page.getByText('Open Road.webp')).toBeVisible();
});

test('folder import replaces samples and permits keyboard review', async ({ page }) => {
  await button(page, 'Import photos').click();
  const chooser = page.waitForEvent('filechooser');
  await button(page, 'Choose folder').click();
  await (await chooser).setFiles('public/samples');
  await expect(page.getByRole('status')).toContainText('10 imported', { timeout: 15000 });
  await expect(page.getByText('Local analysis')).toBeVisible();
  await page.getByLabel('Sort photos').selectOption('File name');
  await page.keyboard.press('Tab');
  await button(page, 'View samples/1.webp').click();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByText('samples/2.webp')).toBeVisible();
});

test('a dropped folder keeps paths across directory batches and nested folders', async ({
  page,
}) => {
  await page.locator('.studio').evaluate(async (element) => {
    const makeFile = async (name: string, number: number) => {
      const blob = await (await fetch('/samples/' + number + '.webp')).blob();
      const file = new File([blob], 'photo.webp', { type: 'image/webp' });
      return { isFile: true, fullPath: name, file: (done: (file: File) => void) => done(file) };
    };
    const makeDirectory = (batches: unknown[][]) => ({
      isDirectory: true,
      createReader: () => ({
        readEntries: (done: (batch: unknown[]) => void) => done(batches.shift() ?? []),
      }),
    });
    const first = await makeFile('/Trip/photo.webp', 1);
    const second = await makeFile('/Trip/Day 2/photo.webp', 2);
    const directory = makeDirectory([[first], [makeDirectory([[second]])]]);
    // Synthetic drag events cannot carry real directory handles in Chromium.
    const event = new DragEvent('drop', { bubbles: true, cancelable: true });
    Object.defineProperty(event, 'dataTransfer', {
      value: {
        items: [{ kind: 'file', webkitGetAsEntry: () => directory }],
        files: [],
      },
    });
    element.dispatchEvent(event);
  });
  await expect(page.getByRole('status')).toContainText('2 imported');
  await button(page, 'View Trip/photo.webp').click();
  await button(page, 'View Trip/Day 2/photo.webp').click();
  await expect(page.getByText('Trip/Day 2/photo.webp', { exact: true })).toBeVisible();
});

test('interrupted folder import can resume without losing the completed photos', async ({
  page,
}) => {
  // Use generated frames and no network or private image files.
  async function dropBatch() {
    await page.locator('.studio').evaluate(async (element) => {
      const transfer = new DataTransfer();
      const canvas = document.createElement('canvas');
      canvas.width = 380;
      canvas.height = 250;
      const ctx = canvas.getContext('2d')!;
      for (let i = 0; i < 80; i++) {
        ctx.fillStyle = 'rgb(' + i + ',100,140)';
        ctx.fillRect(0, 0, 380, 250);
        const blob = await new Promise<Blob>((resolve) => canvas.toBlob((b) => resolve(b!)));
        transfer.items.add(new File([blob], 'frame-' + i + '.png', { type: 'image/png' }));
      }
      element.dispatchEvent(
        new DragEvent('drop', { dataTransfer: transfer, bubbles: true, cancelable: true }),
      );
    });
  }
  await dropBatch();
  await expect(page.getByText('Local analysis')).toBeVisible();
  await button(page, 'Stop').click();
  await expect(page.getByRole('status')).toContainText('Import stopped');
  const completed = await page.locator('.frame').count();
  expect(completed).toBeGreaterThan(0);
  expect(completed).toBeLessThan(80);
  await page.reload();
  await expect(page.locator('.frame')).toHaveCount(completed);
  await dropBatch();
  await expect(page.getByRole('status')).toContainText(completed + ' duplicate(s) skipped', {
    timeout: 15000,
  });
  await expect(page.getByRole('heading', { name: '80 photos' })).toBeVisible();
  await page.reload();
  await expect(page.locator('.frame')).toHaveCount(80);
  await page.keyboard.press('ArrowLeft');
  await page.locator('.stage img').evaluate((img) => (img as HTMLImageElement).decode());
  await expect(page.locator('[aria-current=true]')).toBeInViewport();
});

test('private weights persist, and removing one preview preserves the other review', async ({
  page,
}) => {
  await upload(page, ['public/samples/1.webp', 'public/samples/2.webp']);
  await button(page, 'View 1.webp').click();
  await button(page, 'Favorite').click();
  await button(page, 'Settings').click();
  await page.getByRole('slider').press('Home');
  await button(page, 'Done').click();
  const adjusted = await page.locator('.dial strong').innerText();
  await button(page, 'View 2.webp').click();
  await button(page, 'Remove from library').click();
  await button(page, 'Cancel').click();
  await expect(page.getByText('2 photos', { exact: true })).toBeVisible();
  await button(page, 'Remove from library').click();
  await button(page, 'Remove photo').click();
  await expect(page.getByRole('status')).toContainText('Photo removed');
  await page.reload();
  await expect(page.getByText('1 photo', { exact: true })).toBeVisible();
  await expect(page.locator('.dial strong')).toHaveText(adjusted);
  await expect(button(page, 'Favorite')).toHaveAttribute('aria-pressed', 'true');
  await button(page, 'Settings').click();
  await expect(page.getByRole('slider')).toHaveValue('0');
  await button(page, 'Reset weights').click();
  await expect(page.getByRole('slider')).toHaveValue('60');
});

test('desktop installers are discoverable without a cloud account and unavailable assets have a fallback', async ({
  page,
}) => {
  const repository = 'francisbrero/photo-scoring';
  let released = false;
  await page.route('https://api.github.com/repos/' + repository + '/releases/latest', (route) =>
    released
      ? route.fulfill({
          json: {
            tag_name: 'desktop-test',
            body: 'Test installer notes',
            assets: [
              'Photo.Scorer-arm64.dmg',
              'Photo.Scorer-x64.AppImage',
              'Photo.Scorer-x64.exe',
              'manifest.yml',
            ].map((name) => ({
              name,
              browser_download_url:
                'https://github.com/' + repository + '/releases/download/desktop-test/' + name,
              size: 1024 * 1024,
            })),
          },
        })
      : route.fulfill({ status: 404 }),
  );
  await button(page, 'Settings').click();
  const link = page.getByRole('link', { name: 'Get desktop app' });
  await expect(link).toHaveAttribute('href', '/downloads');
  await page.goto('/downloads');
  await expect(page.getByRole('status')).toContainText('No public desktop release');
  await expect(page.getByRole('link', { name: 'build from source' })).toHaveAttribute(
    'href',
    /packages\/desktop$/,
  );
  released = true;
  await page.reload();
  for (const name of [/macOS · arm64/, /Windows · x64/, /Linux · x64/]) {
    await expect(page.getByRole('link', { name })).toHaveAttribute(
      'href',
      /releases\/download\/desktop-test/,
    );
  }
  await expect(page.getByText('manifest.yml')).toHaveCount(0);
  await page.getByRole('link', { name: 'Private workspace' }).click();
  await expect(page.getByText('Mountain escapes')).toBeVisible();
});
