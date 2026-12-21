import { expect, test } from '@playwright/test';
import { launchDesktop } from './desktop';

test('Five together keeps the travel test and lets the user choose five photos explicitly', async () => {
  const app = await launchDesktop(test.info());
  try {
    const window = await app.firstWindow();
    const check = window.getByRole('banner').getByRole('button', { name: 'Check my picks' });
    await expect(check).toBeEnabled({ timeout: 20000 });
    // Exercise the Mac selector on every platform without models or sample photos.
    await window.route('**/health', (route) => route.fulfill({ json: { apple_vision: true } }));
    await window.route(/\/api\/(siglip|qwen-vision|scene-models)$/, (route) =>
      route.fulfill({ json: { state: 'missing', downloaded: 0, total: 1 } }),
    );
    await window.route('**/api/triage/reference/travel', (route) =>
      route.fulfill({
        json: {
          directory: 'Photos', trips: 1, total_input: 100, layout_id: 'trip',
          keeper_folder: 'AI picks', keeper_folder_id: 'edit', keeper_count: 10,
        },
      }),
    );
    await window.route('**/api/triage/folders?**', (route) =>
      route.fulfill({ json: { layout_id: 'trip', folders: [{ name: 'Trip', total: 100 }] } }),
    );
    await window.route('**/api/triage/start', (route) =>
      route.fulfill({ status: 409, json: { detail: 'Some saved reviews are missing' } }),
    );
    await window.reload();
    await check.click();
    const dialog = window.getByRole('dialog', { name: 'Photo Triage' });
    const button = (name: string) => dialog.getByRole('button', { name, exact: true });
    const mode = dialog.getByLabel('Triage mode');
    const target = dialog.getByLabel('Number or percentage to keep');
    await expect(mode).toHaveValue('apple');
    await expect(mode.locator('option[value="apple-scenes"] + option')).toHaveText(
      'Travel editor · Five together',
    );
    await button('Load sample trips').click();
    await expect(mode).toHaveValue('apple-scenes');
    await expect(target).toHaveValue('30%');
    await target.fill('12');
    await button('try Five together').click();
    await expect(mode).toHaveValue('apple-five');
    await expect(target).toHaveValue('12');
    await expect(button('Replay 91 trips')).toHaveCount(0);
    await button('Replay 12 trips').click();
    const report = window.frameLocator('iframe[title="Selection results"]');
    await expect(report.locator('#hits')).toContainText('102 of 120');
    await window.getByRole('button', { name: 'Close report' }).click();
    await expect(mode).toHaveValue('apple-five');
    await expect(target).toHaveValue('12');
    await expect(dialog.getByRole('button', { name: /^Download / })).toHaveCount(3);
    await expect(button('Start Triage')).toBeDisabled();
    await button('Top 5%').click();
    await expect(target).toHaveValue('5%');
    await button('5 photos').click();
    await expect(target).toHaveValue('5');
    const [request] = await Promise.all([
      window.waitForRequest(
        (req) => req.method() === 'POST' && req.url().endsWith('/api/triage/start'),
      ),
      button('Use saved reviews').click(),
    ]);
    expect(request.postDataJSON()).toMatchObject({
      mode: 'apple-five', criteria: 'keepers', target: '5', saved_only: true,
      keeper_folder_id: 'edit', per_folder: true, group_similar: false, include_builtins: false,
    });
    await expect(dialog.getByRole('alert')).toContainText('Some saved reviews are missing');
    await button('Switch to Scene coverage').click();
    await expect(mode).toHaveValue('apple-scenes');
    await expect(target).toHaveValue('5');
    await expect(dialog.getByRole('alert')).toHaveCount(0);
    await expect(button('Replay 91 trips')).toBeVisible();
    await expect(button('Use saved reviews')).toBeEnabled();
  } finally {
    await app.close();
  }
});

test('fixed 12-trip comparison needs no sample files, cache, requests or downloads', async () => {
  const app = await launchDesktop(test.info());
  try {
    const window = await app.firstWindow();
    const errors: string[] = [];
    window.on('pageerror', error => errors.push(error.message));
    const check = window.getByRole('banner').getByRole('button', { name: 'Check my picks' });
    await expect(check).toBeEnabled({ timeout: 20000 });
    const unexpected: string[] = [];
    window.on('request', request => {
      if (request.method() === 'POST' || request.url().includes('/api/triage/reference/travel')) {
        unexpected.push(request.url());
      }
    });
    await check.click();
    const triage = window.getByRole('dialog', { name: 'Photo Triage' });
    const button = triage.getByRole('button', { name: 'Replay 12 trips' });
    await expect(triage.getByText('Saved results · No downloads')).toBeVisible();
    const top = triage.getByLabel('Number or percentage to keep');
    const before = await top.inputValue();
    await button.click();
    const report = window.frameLocator('iframe[title="Selection results"]');
    await expect(report.locator('#context')).toContainText('without photos');
    await expect(report.locator('#method')).toHaveValue('Five together');
    await expect(report.locator('#other')).toHaveValue('Scene coverage');
    await expect(report.locator('#group')).toBeHidden();
    await expect(report.locator('#album option')).toHaveCount(13);
    await expect(report.locator('#hits')).toHaveText('102 of 120 found · 18 missed');
    await expect(report.locator('#verdict')).toContainText('8 of 12');
    await expect(report.locator('#needed')).toContainText('48 of 100');
    await expect(report.locator('#pairCost')).toContainText('360 photos');
    await expect(report.locator('#rankings tr')).toHaveCount(5);
    await report.locator('#budget').fill('5');
    await expect(report.locator('#hits')).toContainText('37 of 120');
    await expect(report.locator('#fivePicks')).toContainText('30 of 60');
    await report.getByRole('button', { name: /Saved edit · Shuffled/ }).click();
    await expect(report.locator('#hits')).toContainText('34 of 120');
    await expect(report.locator('#fivePicks')).toContainText('28 of 60');
    await expect(report.locator('#method')).toHaveValue('Five together');
    await report.locator('#budget').fill('10');
    await expect(report.locator('#hits')).toContainText('59 of 120');
    await report.getByRole('button', { name: /Saved edit · Same order/ }).click();
    await expect(report.locator('#hits')).toContainText('67 of 120');
    await report.locator('#method').selectOption('Apple Vision');
    await expect(report.locator('#hits')).toContainText('15 of 120');
    await report.getByRole('button', { name: 'Replay 91 trips' }).click();
    await expect(report.locator('#group')).toBeVisible();
    await report.locator('#group').check();
    await report.getByRole('button', { name: 'Replay 12 trips' }).click();
    await expect(report.locator('#method')).toHaveValue('Five together');
    await expect(report.locator('#hits')).toContainText('62 of 120');
    await report.getByRole('button', { name: 'Reset to 30%' }).click();
    await report.locator('#collections').getByRole('button', { name: 'Trip 87' }).click();
    await expect(report.locator('#hits')).toContainText('6 of 10');
    await expect(report.locator('#needed')).toContainText('46 of 100');
    await window.keyboard.press('Escape');
    await expect(window.locator('iframe[title="Selection results"]')).toHaveCount(0);
    await expect(button).toBeFocused();
    await expect(top).toHaveValue(before);
    expect(unexpected).toEqual([]);
    expect(errors).toEqual([]);
  } finally {
    await app.close();
  }
});
