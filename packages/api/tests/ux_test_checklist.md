# Account workflow checks

Use a test account and a disposable project. [API setup](../README.md) covers local ports, migrations and test configuration. [Automated checks](../TESTING.md) cover cache, billing and storage behavior. Real scoring and triage requests use the configured vision provider and can incur charges.

## Sign in and review

- [ ] With the cloud configuration unset, open the private workspace at `/` and import a sample. Confirm there is no sign-in requirement.
- [ ] With a test account configured, open `/upload` while signed out. Sign in and verify the browser returns to the upload page.
- [ ] Add a duplicate, a readable photo and an invalid file. Confirm there is an explanation for each skipped file.
- [ ] Review the cost disclosure. Upload a test photo and verify the resulting image, score, critique, suggested edit and credit balance.
- [ ] Upload the same photo again. Check that the library still has one record and the balance stays the same.
- [ ] Reopen the dashboard, change the ranking weights, export a CSV, then restore the saved scores. Check that previewing the ranking has no effect on the balance.
- [ ] Add a zero rating and a personal note. Reload and verify the JSON export. Sign in as another user and confirm no earlier notes are visible.

## Shortlist a batch

- [ ] Open `/triage`, set the target percentage and check the credit estimate.
- [ ] Run a small batch. Leave the page and reopen the completed selection from recent jobs.
- [ ] Download the full shortlist. Check the ZIP against the originals, including files with duplicate names.
- [ ] Deselect one photo and score the others. Verify only the chosen photos join the permanent library.
- [ ] Check that an interrupted review resumes without a second charge for completed photos.
- [ ] After temporary cleanup, reopen the saved library photos and verify the full reviews.

## Check optional services

- [ ] With Stripe disabled, confirm that no purchase actions are available. With a test-mode configuration, check explicit prices, cancellation, delayed confirmation and one ledger entry per purchase.
- [ ] Check the private bucket settings, trusted browser origins and session expiry. A signed image link should open for its intended lifetime.
- [ ] Verify the production build at desktop and phone sizes. Check direct navigation to each account route, including the SPA fallback.
