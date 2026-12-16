import { test, expect } from '@playwright/test';
import { spawn, execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { copyFile, mkdir, writeFile, readFile } from 'node:fs/promises';
import { resolve } from 'node:path';

const python = resolve('../../.venv/bin/python');
const root = resolve('../..');

async function withViewer(
  input: string,
  csv: string,
  check: (url: string) => Promise<void>,
  extra: string[] = [],
) {
  const server = spawn(
    python,
    ['serve_viewer.py', '--no-open', '--port', '0', '--csv', csv, '--photos', input, ...extra],
    { cwd: root },
  );
  try {
    const url = await new Promise<string>((done, fail) => {
      server.stderr.on('data', (data) => {
        const match = data.toString().match(/http:\/\/127\.0\.0\.1:\d+/);
        if (match) done(match[0]);
      });
      server.once('error', fail);
      server.once('exit', () => fail(Error('Viewer stopped')));
    });
    await check(url);
  } finally {
    server.kill();
  }
}

test('CLI output opens in the built viewer and honors saved scores', async ({ page }, info) => {
  test.skip(
    !existsSync(python) || !existsSync('dist/index.html'),
    'Requires CLI environment and web build',
  );
  const input = resolve('public/samples');
  const csv = info.outputPath('scores.csv');
  const options = { cwd: root, env: { ...process.env, HOME: info.outputPath('home') } };
  execFileSync(
    python,
    ['-m', 'photo_score.cli', 'run', '--input', input, '--output', csv, '--backend', 'quick'],
    options,
  );
  await withViewer(input, csv, async (url) => {
    await page.goto(url);
    await expect(page.getByText('CSV review')).toBeVisible();
    await expect(page.getByText('10 photos')).toBeVisible();
    await expect(page.getByText('Saved review')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Import photos' })).toHaveCount(0);
    await page.locator('.stage img').evaluate((img) => (img as HTMLImageElement).decode());
    const original = await page.locator('.dial strong').innerText();
    await page.getByRole('button', { name: 'Settings', exact: true }).click();
    await page.getByRole('slider').press('Home');
    await page.getByRole('button', { name: 'Restore CSV scores' }).click();
    await expect(page.locator('.dial strong')).toHaveText(original);
    expect((await page.request.get(url + '/.env')).status()).toBe(404);
  });
});

test('browser and Python estimates agree on detail, blur, grain and clipping', async ({
  page,
}, info) => {
  test.skip(!existsSync(python), 'Requires the CLI test environment');
  const dir = info.outputPath('checks');
  await mkdir(dir);
  const expected: Record<string, Record<string, number>> = JSON.parse(
    execFileSync(
      python,
      [
        '-c',
        `
import json, random, sys
from pathlib import Path
from PIL import Image, ImageFilter
from photo_score.inference.image_utils import load_and_preprocess_image
from photo_score.inference.quick import measure

folder = Path(sys.argv[1])
photo = load_and_preprocess_image(Path("packages/webapp/public/samples/1.webp"), 512)
frames = {
    "sharp.png": photo,
    "blur.png": photo.filter(ImageFilter.GaussianBlur(5)),
    "noise.png": Image.frombytes("L", photo.size, random.Random(42).randbytes(photo.width * photo.height)),
    "blank.png": Image.new("RGBA", (16, 16), (90, 40, 100, 0)),
}
for name, image in frames.items():
    image.save(folder / name)
print(json.dumps({name: measure(load_and_preprocess_image(folder / name, 512)) for name in frames}))
`,
        dir,
      ],
      { cwd: root, encoding: 'utf8' },
    ),
  );
  await page.goto('/');
  await page.getByRole('button', { name: 'Import photos', exact: true }).click();
  await page
    .locator('input[accept]')
    .setInputFiles(Object.keys(expected).map((name) => resolve(dir, name)));
  await expect(page.getByRole('status')).toContainText('4 imported');
  const event = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export CSV', exact: true }).click();
  const rows = JSON.parse(
    execFileSync(
      python,
      [
        '-c',
        'import csv,json,sys; print(json.dumps({row["image_path"]:row for row in csv.DictReader(open(sys.argv[1]))}))',
        await (await event).path(),
      ],
      { encoding: 'utf8' },
    ),
  );
  for (const [name, attributes] of Object.entries(expected)) {
    for (const [field, value] of Object.entries(attributes)) {
      expect(Number(rows[name][field]), name + ' ' + field).toBeCloseTo(value, 1);
    }
  }
  const score = (name: string) => Number(rows[name].final_score);
  expect(score('sharp.png')).toBeGreaterThan(score('blur.png'));
  expect(score('blur.png')).toBeGreaterThan(score('noise.png'));
  expect(score('noise.png')).toBeLessThan(20);
  expect(rows['noise.png'].critique).toContain('Grain');
  expect(rows['blank.png'].critique).toContain('single tone');
});

test('HEIC and rotated JPEG imports work without a server-side decoder', async ({ page }, info) => {
  test.skip(!existsSync(python), 'Requires the CLI test environment');
  const heic = info.outputPath('photo.heic');
  const jpg = info.outputPath('rotated.jpg');
  execFileSync(python, [
    '-c',
    `
import sys
import pillow_heif
from PIL import Image
pillow_heif.register_heif_opener()
img = Image.new("RGB",(162,108),"teal")
img.save(sys.argv[1],format="HEIF")
exif = Image.Exif()
exif[274] = 6
img.save(sys.argv[2],exif=exif)
`,
    heic,
    jpg,
  ]);
  await page.goto('/');
  await page.getByRole('button', { name: 'Import photos', exact: true }).click();
  await page.locator('input[accept]').setInputFiles([heic, jpg]);
  await expect(page.getByRole('status')).toContainText('2 imported', { timeout: 15000 });
  await page.getByRole('button', { name: 'View rotated.jpg' }).click();
  await expect(page.getByText('108 × 162')).toBeVisible();
  await page.getByRole('button', { name: 'View photo.heic' }).click();
  await expect(page.getByText('162 × 108')).toBeVisible();
});

test('legacy corrections survive quoted filenames and a zero rating', async ({ page }, info) => {
  test.skip(!existsSync(python), 'Requires the CLI test environment');
  const input = info.outputPath('input');
  await mkdir(input);
  const name = "Jim's lake, 1.webp";
  await copyFile('public/samples/1.webp', resolve(input, name));
  await copyFile('public/samples/2.webp', resolve(input, 'private.webp'));
  const csv = info.outputPath('quoted.csv');
  await writeFile(csv, `image_path,final_score,description\n"${name}",74,"A <b>lake</b>"\n`);
  await withViewer(
    input,
    csv,
    async (url) => {
      await page.goto(url);
      await expect(page.getByText('A <b>lake</b>')).toBeVisible();
      await page.locator('.card img').evaluate((img) => (img as HTMLImageElement).decode());
      expect((await page.request.get(url + '/photos/private.webp')).status()).toBe(404);
      const rating = page.getByRole('spinbutton').first();
      await rating.fill('0');
      await rating.blur();
      const notes = page.getByRole('textbox').first();
      await notes.fill('With a comma, and "quotes".');
      await notes.blur();
      await page.reload();
      await expect(rating).toHaveValue('0');
      const event = page.waitForEvent('download');
      await page.getByRole('button', { name: 'Export Updated CSV' }).click();
      const result = await readFile(await (await event).path(), 'utf8');
      expect(result).toContain('"' + name + '"');
      expect(result).toContain('"0","","","","With a comma, and ""quotes""."');
    },
    ['--legacy'],
  );
});
