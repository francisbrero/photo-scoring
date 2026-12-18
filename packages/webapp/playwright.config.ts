import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  use: { baseURL: 'http://127.0.0.1:5186', viewport: { width: 1440, height: 900 } },
  // Test a clean install separately from configured account pages. Blank
  // variables also prevent inheriting a developer's account from the root .env.
  webServer: [5186, 5187].map((port) => ({
    env: {
      VITE_SUPABASE_URL: port === 5187 ? 'http://127.0.0.1:54999' : '',
      VITE_SUPABASE_ANON_KEY: port === 5187 ? 'test-public-key' : '',
      VITE_API_URL: '',
    },
    command: `npm run dev -- --host 127.0.0.1 --port ${port} --strictPort`,
    url: `http://127.0.0.1:${port}`,
  })),
});
