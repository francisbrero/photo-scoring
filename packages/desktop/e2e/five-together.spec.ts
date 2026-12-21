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
