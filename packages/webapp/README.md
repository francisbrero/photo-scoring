# PhotoScore web app

Run the following from `packages/webapp` using Node.js 22.12+.

```sh
npm ci
npm run dev
```

Open the local URL printed by Vite. At `/` the private workspace works with no account or environment variables. Localhost or HTTPS is required for Web Crypto. The bundled examples run offline once served. Vite serves files locally during development.

- `src/studio/Studio.tsx` owns selection, sorting, view state and shortcuts.
- `analyze.ts` decodes photos, computes local estimates and handles optional OpenRouter requests. HEIC conversion loads on demand if native decoding fails.
- `scoring.ts` chooses between saved CSV scores and the current weights. [Shared review code](../shared/review.ts) applies the defaults, persists the slider preference and exports visible rows.
- `useLibrary.ts` handles import, cancellation, duplicates, favorites and review state. `importFiles.ts` walks dropped folders, including nested directories and multiple batches. `storage.ts` stores JPEG previews, thumbnails and scores by SHA256 in IndexedDB. Browsers that reject stored Blob objects can save the same JPEGs as bytes. A quota warning means some results may only be in memory.
- `/downloads` checks the project's latest GitHub release for published installers. This request runs when the downloads page opens. The browser workspace still runs when release assets or the network are unavailable.
- `../../serve_viewer.py` serves the production build with a CSV library. This mode avoids IndexedDB and disables new imports and online critique.

## Optional account pages

`/cloud` loads the hosted client separately. Set `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` in the repository root `.env`. Only use the project’s public client key here. With either value missing, account links lead to an explanation and a link back to the private workspace. The Vite dev server proxies `/api` and `/photos` to port 8080. For a separate backend origin, set `VITE_API_URL`. See the [API instructions](../api/README.md).

Never put OpenRouter or Supabase service keys in `VITE_*` variables. Account uploads and cloud triage store originals remotely. The private workspace only sends a resized preview when a user explicitly requests AI review.

The dashboard loads all result pages, sorts the collection and lets you add a personal assessment on each card. Use **Weights** to preview a new ranking and export it to CSV. **Restore saved scores** or a reload returns to your account ratings. Older entries without six measurements retain their original score. These corrections live in browser storage by account. Export a JSON file for the assessments or a CSV for the collection in the current order. The cloud scores remain unchanged. The login page checks which social sign-in providers are enabled. Set `VITE_SUPPORT_EMAIL` to a public contact address to show an email link on the help page.

Use **Triage** to compare up to 2,000 photos as contact sheets. The originals are uploaded to temporary cloud storage. Recent jobs stay available for 24 hours. Download the full shortlist as a ZIP or select individual photos for full reviews. Only those chosen for scoring are copied to the permanent cloud library. HEIF images become JPEGs in that library. The scoring screen shows the maximum credit cost, skips finished items on retry and allows stopping after the current photo.

The pricing page and account settings read the same list from `/api/billing/plans`. Installations without Stripe configuration hide purchase actions. The account page refreshes its balance from the API and treats a checkout return as pending until the server confirms the transaction.

## Checks

```sh
npm run build
npm run lint
npx playwright install chromium --only-shell
npm test
npx playwright install webkit firefox
npm test -- --browser webkit
npm test -- --browser firefox
```

Run `uv sync --frozen` at the repository root to enable the CLI and HEIC browser tests. Finish the web build before running the browser suites. The viewer reads the built files. Run one suite at a time. Tests serve Vite on loopback ports 5186 and 5187 for private and account workflows. Temporary profiles and fixtures isolate the tests from real accounts, GitHub, OpenRouter and checkout. The desktop and phone screenshots are under the ignored `test-results` directory. Deploy the contents of `dist` with SPA fallback to `index.html` if hosting the app.
