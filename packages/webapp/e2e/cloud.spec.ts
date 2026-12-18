import { test, expect, type Page } from '@playwright/test';
import { readFile } from 'node:fs/promises';

test.use({ baseURL: 'http://127.0.0.1:5187' });

async function login(page: Page) {
  await page.route('http://127.0.0.1:54999/auth/v1/**', (route) =>
    route.fulfill({
      json: {
        access_token: 'test-access-token',
        refresh_token: 'test-refresh-token',
        expires_in: 3600,
        token_type: 'bearer',
        user: {
          id: 'local-tester',
          email: 'tester@example.com',
          app_metadata: {},
          user_metadata: {},
        },
      },
    }),
  );
  await page.route('**/api/auth/me', (route) => route.fulfill({ json: { credit_balance: 5 } }));
  await page.goto('/upload');
  await page.locator('input[type=email]').fill('tester@example.com');
  await page.locator('input[type=password]').fill('test-password');
  await page.locator('button[type=submit]').click();
  await expect(page.getByRole('heading', { name: 'Upload photos' })).toBeVisible();
}

test('hosted upload finishes without a queue worker and reuses earlier scores', async ({
  page,
}) => {
  const calls: string[] = [];
  let uploaded = 0;
  await page.route('**/api/photos/**', (route) => {
    const request = route.request();
    expect(request.headers().authorization).toBe('Bearer test-access-token');
    const path = new URL(request.url()).pathname;
    calls.push(path);
    if (path === '/api/photos/upload') {
      uploaded++;
      return route.fulfill({ json: { id: String(uploaded), already_scored: uploaded === 2 } });
    }
    return route.fulfill({ json: { id: '1', final_score: 76 } });
  });
  await login(page);
  await page
    .locator('input[type=file]')
    .setInputFiles(['public/samples/1.webp', 'public/samples/2.webp', 'public/samples/1.webp']);
  await expect(page.getByRole('status')).toContainText('Already selected');
  await page.getByRole('button', { name: 'Upload & score 2 photos' }).click();
  await expect(page.getByRole('heading', { name: '2 of 2 reviewed' })).toBeVisible();
  await expect(page.getByText('Already scored · no charge')).toBeVisible();
  await expect(page.getByRole('link', { name: 'View results' })).toHaveAttribute(
    'href',
    '/dashboard',
  );
  expect(calls).toEqual(['/api/photos/upload', '/api/photos/1/score', '/api/photos/upload']);
});

test('hosted scoring keeps successful photos when retrying a failed review', async ({ page }) => {
  let scores = 0;
  let uploads = 0;
  await page.route('**/api/photos/upload', (route) =>
    route.fulfill({ json: { id: String(++uploads) } }),
  );
  await page.route('**/api/photos/*/score', (route) => {
    scores++;
    return scores === 2
      ? route.fulfill({ status: 503, json: { detail: 'Try again in a minute' } })
      : route.fulfill({ json: { final_score: 60 } });
  });
  await login(page);
  await page
    .locator('input[type=file]')
    .setInputFiles(['public/samples/1.webp', 'public/samples/2.webp']);
  await page.getByRole('button', { name: 'Upload & score 2 photos' }).click();
  await expect(page.getByText('Try again in a minute')).toBeVisible();
  await page.getByRole('button', { name: 'Upload & score 1 photo' }).click();
  await expect(page.getByRole('heading', { name: '2 of 2 reviewed' })).toBeVisible();
  expect(scores).toBe(3);
  expect(uploads).toBe(3);
});

test('hosted library pages through results, preserves corrections and safely exports in rank order', async ({
  page,
}) => {
  const offsets = new Set<number>();
  const first = {
    id: 'a',
    image_path: 'u/a.webp',
    original_filename: 'a.webp',
    image_url: '/samples/1.webp',
    final_score: 83,
    aesthetic_score: 0.85,
    technical_score: 0.8,
    composition: 0.8,
    subject_strength: 0.9,
    visual_appeal: 0.8,
    sharpness: 0.7,
    exposure_balance: 0.64,
    noise_level: 0.9,
    features_json: JSON.stringify({ color_palette: 'Warm earthy tones' }),
    explanation: '**Trees** <em>literal</em>',
    improvements: '**Crop** edges',
  };
  const second = {
    ...first,
    id: 'b',
    image_path: 'u/b.webp',
    original_filename: 'b.webp',
    image_url: '/samples/2.webp',
    final_score: 91,
    features_json: 'null',
  };
  await page.route(/\/api\/photos\?/, (route) => {
    const url = new URL(route.request().url());
    const offset = Number(url.searchParams.get('offset'));
    offsets.add(offset);
    return route.fulfill({
      json: { photos: [offset === 0 ? first : second], has_more: offset === 0 },
    });
  });
  await login(page);
  await page.evaluate(() => {
    localStorage.setItem(
      'photo_corrections',
      JSON.stringify({ 'other/file': { image_path: 'other/file', notes: 'private note' } }),
    );
    localStorage.setItem(
      'photo_corrections:other',
      JSON.stringify({ 'u/b.webp': { image_path: 'u/b.webp', notes: 'other user' } }),
    );
  });
  await page.goto('/dashboard');
  await expect(page.getByText('Warm earthy tones')).toBeVisible();
  await expect(page.getByRole('button', { name: /^Review .*webp/ }).first()).toHaveAccessibleName(
    'Review b.webp',
  );
  expect([...offsets]).toEqual([0, 1]);
  await page
    .getByRole('button', { name: /Critique/ })
    .first()
    .click();
  await expect(page.getByText('<em>literal</em>').first()).toBeVisible();
  await expect(page.locator('em')).toHaveCount(0);
  const assess = page.getByRole('button', { name: /Your assessment/ }).first();
  await assess.click();
  const score = page.getByRole('spinbutton', { name: 'Score (0-100) value' }).first();
  const notes = page.getByLabel('Notes', { exact: true }).first();
  await expect(notes).toHaveValue('');
  await score.fill('0');
  await notes.fill('=SUM(1,2)');
  await page.reload();
  await assess.click();
  await expect(score).toHaveValue('0');
  await expect(notes).toHaveValue('=SUM(1,2)');
  await expect(page.getByText('1 correction made')).toBeVisible();
  await assess.click();
  await page.getByRole('combobox', { name: 'Sort photos' }).selectOption('score_asc');
  await expect(page.getByRole('button', { name: /^Review .*webp/ }).first()).toHaveAccessibleName(
    'Review a.webp',
  );
  await page.getByRole('combobox', { name: 'Sort photos' }).selectOption('score_desc');
  await page.screenshot({ path: test.info().outputPath('dashboard.png') });
  const exported = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export corrections as JSON' }).click();
  const corrections = JSON.parse(await readFile(await (await exported).path(), 'utf8'));
  expect(corrections.corrections).toEqual([
    expect.objectContaining({ image_path: 'u/b.webp', score: 0, notes: '=SUM(1,2)' }),
  ]);
  await page.setViewportSize({ width: 375, height: 812 });
  await expect(page.getByRole('button', { name: 'Export updated CSV' })).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  await page.screenshot({ path: test.info().outputPath('dashboard-phone.png') });
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export Updated CSV' }).click();
  const csv = await readFile(await (await download).path(), 'utf8');
  const [, top, next] = csv.split('\r\n');
  expect(top).toContain('"u/b.webp","91"');
  expect(top).toContain('"0"');
  expect(top).toContain("'=SUM(1,2)");
  expect(next).toContain('"u/a.webp","83"');
  expect(next).toContain('"0.64"');
  expect(csv).not.toContain('private note');
  expect(csv).not.toContain('other user');
});

test('an unscored hosted image stays open when scoring changes its rank', async ({ page }) => {
  const photo = {
    id: 'a',
    image_path: 'u/a.webp',
    original_filename: 'a.webp',
    image_url: '/samples/1.webp',
    final_score: null,
  };
  const other = {
    ...photo,
    id: 'b',
    image_path: 'u/b.webp',
    original_filename: 'b.webp',
    final_score: 72,
  };
  const completed = { ...photo, final_score: 90, explanation: 'A strong skyline.' };
  let charged = 0;
  await page.route(/\/api\/photos\?/, (route) =>
    route.fulfill({ json: { photos: [photo, other], has_more: false } }),
  );
  await page.route('**/api/photos/a/score', (route) => {
    charged++;
    return route.fulfill({ json: completed });
  });
  await page.route('**/api/photos/a', (route) => route.fulfill({ json: completed }));
  await login(page);
  await page.goto('/dashboard');
  await page.getByRole('button', { name: 'Review a.webp' }).click();
  await page.getByRole('button', { name: /Analyze photo/ }).click();
  await expect(page.getByText('A strong skyline.').last()).toBeVisible();
  await expect(page.getByRole('button', { name: 'Next photo' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('button', { name: 'Close', exact: true })).toHaveCount(0);
  expect(charged).toBe(1);
});

test('both credit screens use available server prices and wait for confirmation', async ({
  page,
}, info) => {
  let enabled = true;
  let submissions = 0;
  await page.route('**/api/billing/plans', (route) =>
    route.fulfill({
      json: [
        { id: 'credits_100', credits: 100, price_cents: 200, available: enabled },
        { id: 'credits_500', credits: 500, price_cents: 800, available: false },
      ],
    }),
  );
  await page.route('**/api/billing/transactions?**', (route) =>
    route.fulfill({
      json: {
        transactions: [{ id: '1', amount: 5, type: 'trial', created_at: '2026-01-03T05:23:00Z' }],
      },
    }),
  );
  await page.route('**/api/billing/checkout', (route) => {
    submissions++;
    const req = route.request();
    expect(req.headers().authorization).toBe('Bearer test-access-token');
    expect(req.postDataJSON()).toEqual({
      plan_id: 'credits_100',
      success_url: 'http://127.0.0.1:5187/settings?checkout=success',
      cancel_url: 'http://127.0.0.1:5187/settings?checkout=cancel',
    });
    return route.fulfill({ status: 503, json: { detail: 'This checkout price is unavailable.' } });
  });
  await login(page);
  await page.goto('/pricing');
  await expect(page.getByText('$2.00', { exact: true })).toBeVisible();
  await expect(page.getByText('500 credits', { exact: true })).toHaveCount(0);
  await page.getByRole('link', { name: 'Open billing' }).click();
  await expect(page.getByText('$2.00', { exact: true })).toBeVisible();
  await expect(page.getByText('Welcome credits')).toBeVisible();
  await page.getByRole('button', { name: 'Buy 100 credits' }).click();
  await expect(page.getByRole('alert')).toHaveText('This checkout price is unavailable.');
  await page.goto('/settings?checkout=success');
  await expect(page.getByRole('status').filter({ hasText: 'once Stripe confirms' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Buy 100 credits' })).toBeVisible();
  await expect(page.getByText('5', { exact: true })).toBeVisible();
  await expect(page.getByText('Welcome credits')).toBeVisible();
  expect(submissions).toBe(1);
  await page.screenshot({ path: info.outputPath('account.png') });
  enabled = false;
  await page.setViewportSize({ width: 375, height: 800 });
  await page.reload();
  await expect(page.getByText(/Credit purchases are disabled/)).toBeVisible();
  await expect(page.getByRole('button', { name: /Buy/ })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'private workspace', exact: true })).toHaveAttribute(
    'href',
    '/',
  );
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
});

test('signup points to working information links and opens the library when already confirmed', async ({
  page,
}) => {
  await page.goto('/signup');
  await page.getByRole('link', { name: 'Privacy terms' }).click();
  await expect(page.getByRole('heading', { name: '7. Privacy' })).toBeInViewport();
  await page.getByRole('link', { name: 'contact us' }).click();
  await expect(page.getByRole('link', { name: 'Project issues' })).toHaveAttribute(
    'href',
    /photo-scoring\/issues$/,
  );
  await expect(page.getByRole('form')).toHaveCount(0);
  await login(page);
  await page.route(/\/api\/photos\?/, (route) =>
    route.fulfill({ json: { photos: [], has_more: false } }),
  );
  await page.goto('/signup');
  await expect(page.getByText('No photos yet')).toBeVisible();
});

test('triage resumes a shortlist and retries only unfinished, selected photos', async ({
  page,
}, info) => {
  const calls: string[] = [];
  let started = false;
  const job = {
    job_id: 'shoot',
    total_input: 6,
    created_at: '2026-12-08T17:00:00Z',
    status: 'completed',
    progress_percentage: 100,
    phase: 'complete',
  };
  await page.route('http://127.0.0.1:54999/storage/v1/object/**', (route) =>
    route.fulfill({ json: { Key: 'temporary.jpg', Id: 'test' } }),
  );
  await page.route(/\/api\/photos\?/, (route) =>
    route.fulfill({ json: { photos: [], has_more: false } }),
  );
  await page.route('**/api/triage/**', (route) => {
    const request = route.request();
    expect(request.headers().authorization).toBe('Bearer test-access-token');
    const url = new URL(request.url());
    const endpoint = url.pathname.split('/').pop();
    switch (endpoint) {
      case 'active':
        expect(url.searchParams.get('include_completed')).toBe('true');
        return route.fulfill({ json: { jobs: started ? [job] : [] } });
      case 'start-from-storage': {
        const { job_id, files, target, passes } = request.postDataJSON();
        expect(files).toHaveLength(6);
        expect(target).toBe('50%');
        expect(passes).toBe(2);
        expect(files[0].storage_path.startsWith('triage/local-tester/' + job_id + '/')).toBe(true);
        started = true;
        return route.fulfill({ json: { ...job, status: 'processing' } });
      }
      case 'status':
        return route.fulfill({ json: job });
      case 'results':
        return route.fulfill({
          json: {
            ...job,
            selected_photos: ['Alpine lake', 'Summer fields', 'Dawn'].map((name, index) => ({
              id: 'photo-' + index,
              original_filename: name + '.webp',
              thumbnail_url: '/samples/' + (index + 1) + '.webp',
            })),
          },
        });
      case 'proceed': {
        const { photo_ids } = request.postDataJSON();
        expect(photo_ids).toHaveLength(1);
        calls.push(photo_ids[0]);
        if (calls.length === 2)
          return route.fulfill({ status: 503, json: { detail: 'Try the remaining photo again.' } });
        return route.fulfill({ json: { scored_count: 1, credits_deducted: 1 } });
      }
      case 'download':
        return route.fulfill({ status: 502, json: { detail: 'Storage unavailable' } });
      default:
        return route.fulfill({ status: 404 });
    }
  });
  await login(page);
  await page.goto('/triage');
  await page
    .locator('input[type=file]')
    .setInputFiles([1, 2, 3, 4, 5, 6, 6].map((n) => 'public/samples/' + n + '.webp'));
  await expect(page.getByText('6.webp — Already selected')).toBeVisible();
  await page.getByLabel('Keep').selectOption('50%');
  await page.getByRole('button', { name: 'Start triage · 1 credit' }).click();
  await expect(page.getByRole('heading', { name: 'Your shortlist' })).toBeVisible();
  await page.reload();
  await page.getByRole('button', { name: 'View shortlist' }).click();
  await expect(page.getByText(/Up to 3 credits/)).toBeVisible();
  const skipped = page.getByRole('button', { name: 'Summer fields.webp' });
  await skipped.click();
  await expect(skipped).toHaveAttribute('aria-pressed', 'false');
  await expect(page.getByText(/Up to 2 credits/)).toBeVisible();
  await page.screenshot({ path: info.outputPath('shortlist.png') });
  await page.setViewportSize({ width: 375, height: 812 });
  await expect(page.getByRole('button', { name: 'Score selected' })).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  await page.screenshot({ path: info.outputPath('shortlist-phone.png') });
  await page.getByRole('button', { name: 'Download full shortlist' }).click();
  await expect(page.getByRole('alert')).toHaveText('Storage unavailable');
  const score = page.getByRole('button', { name: 'Score selected' });
  await score.click();
  await expect(page.getByRole('alert')).toHaveText('Try the remaining photo again.');
  await expect(page.getByRole('link', { name: '1 in library' })).toBeVisible();
  await expect(page.getByText(/Up to 1 credit /)).toBeVisible();
  await score.click();
  await expect(page).toHaveURL(/\/dashboard$/);
  expect(calls).toEqual(['photo-0', 'photo-2', 'photo-2']);
});

test('triage removes successful uploads from a failed batch before retrying', async ({ page }) => {
  const removed: string[] = [];
  let uploaded = 0;
  let started = false;
  await page.route('**/api/triage/active*', (route) => route.fulfill({ json: { jobs: [] } }));
  await page.route('**/api/triage/start-from-storage', (route) => {
    started = true;
    return route.fulfill({ status: 400 });
  });
  await page.route('http://127.0.0.1:54999/storage/v1/object/**', async (route) => {
    if (route.request().method() === 'DELETE') {
      removed.push(...route.request().postDataJSON().prefixes);
      return route.fulfill({ json: [] });
    }
    if (++uploaded === 2)
      return route.fulfill({ status: 400, json: { error: 'Bad upload', message: 'Too large' } });
    return route.fulfill({ json: { Key: 'test.webp' } });
  });
  await login(page);
  await page.goto('/triage');
  await page
    .locator('input[type=file]')
    .setInputFiles([1, 2, 3].map((n) => 'public/samples/' + n + '.webp'));
  const start = page.getByRole('button', { name: 'Start triage · 1 credit' });
  await start.click();
  await expect(page.getByRole('alert')).toContainText('Could not upload');
  await expect(start).toBeEnabled();
  expect(removed).toHaveLength(2);
  expect(removed.every((path) => path.startsWith('triage/local-tester/'))).toBe(true);
  expect(started).toBe(false);
});

test('cloud weights rerank locally, export the preview and preserve historical reviews', async ({
  page,
}, info) => {
  const photo = {
    id: 'a',
    image_path: 'u/a.webp',
    original_filename: 'a.webp',
    image_url: '/samples/1.webp',
    final_score: 82,
    aesthetic_score: 0.8,
    technical_score: 0.6,
    composition: 1,
    subject_strength: 1,
    visual_appeal: 1,
    sharpness: 0.5,
    exposure_balance: 0.5,
    noise_level: 0.5,
  };
  const photos = [
    photo,
    {
      ...photo,
      id: 'b',
      image_path: 'u/b.webp',
      original_filename: 'b.webp',
      image_url: '/samples/2.webp',
      final_score: 71,
      composition: 0.4,
      subject_strength: 0.4,
      visual_appeal: 0.4,
      sharpness: 1,
      exposure_balance: 1,
      noise_level: 1,
    },
    {
      ...photo,
      id: 'c',
      image_path: 'u/c.webp',
      original_filename: 'c.webp',
      image_url: '/samples/3.webp',
      final_score: 65,
      noise_level: null,
    },
  ];
  const writes: string[] = [];
  await page.route(/\/api\/photos/, (route) => {
    if (route.request().method() !== 'GET') writes.push(route.request().url());
    return route.fulfill({ json: { photos, has_more: false } });
  });
  await login(page);
  await page.goto('/dashboard');
  const first = page.getByRole('button', { name: /Review .*webp/ }).first();
  await expect(first).toHaveAccessibleName('Review a.webp');
  await page.getByRole('button', { name: 'Weights' }).click();
  const weight = page.getByRole('slider', { name: 'Aesthetic weight' });
  await weight.press('Home');
  await expect(first).toHaveAccessibleName('Review b.webp');
  await expect(page.getByText('65.0')).toBeVisible();
  await expect(page.getByText('100.0')).toBeVisible();
  await expect(page.getByText(/Earlier reviews/)).toBeVisible();
  await page.screenshot({ path: info.outputPath('weights.png') });
  const csv = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export updated CSV' }).click();
  expect((await readFile(await (await csv).path(), 'utf8')).split('\r\n')[1]).toContain(
    '"u/b.webp","100"',
  );
  await page
    .getByRole('button', { name: /Your assessment/ })
    .first()
    .click();
  await page.getByLabel('Notes', { exact: true }).first().fill('Good sharpness');
  const saved = await page.evaluate(() =>
    JSON.parse(localStorage.getItem('photo_corrections:local-tester') || '{}'),
  );
  expect(saved['u/b.webp'].original_score).toBe(71);
  await page.setViewportSize({ width: 375, height: 812 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  await page.getByRole('button', { name: 'Restore saved scores' }).click();
  await expect(first).toHaveAccessibleName('Review a.webp');
  await expect(page.getByText('82.0')).toBeVisible();
  expect(writes).toEqual([]);
});
