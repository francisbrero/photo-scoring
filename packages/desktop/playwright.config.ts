import { defineConfig } from '@playwright/test';

process.env.PHOTO_SCORE_TEST_HIDDEN ??= '1';
const packaged = process.env.PHOTO_SCORE_TEST_PACKAGED === '1';

export default defineConfig({
  testDir: './e2e',
  timeout: 60000,
  retries: 0,
  workers: 1, // Run tests serially for Electron
  projects: packaged ? [{ name: 'packaged' }] : [{ name: 'build' }, { name: 'development' }],
  webServer: packaged
    ? undefined
    : {
        command: 'npm run dev:renderer -- --host 127.0.0.1 --strictPort',
        url: 'http://127.0.0.1:5174',
      },
  reporter: [['html', { open: 'never' }], ['list']],
  use: {
    trace: 'on-first-retry',
  },
});
