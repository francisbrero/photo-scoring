# Testing the hosted API

Use an isolated development database. The suite creates users, stores small generated images, changes test balances and exercises expiration cleanup across the local project. No paid service is needed. See [server setup](README.md) for installing the API and configuring a local account.

## Run the suite

Run these commands from `packages/api`.

```sh
uv sync --frozen --dev
OPENROUTER_API_KEY=test-key uv run --frozen pytest -q -rs
uvx ruff check .
uvx ruff format --check .
```

Tests using [the integration fixtures](tests/conftest_integration.py) skip when the local Supabase endpoint is unavailable. The default local port is 54321. To test PostgreSQL, storage, credits, migrations and signed-in routes, start Docker and run `supabase start` at the repository root before pytest. Use `PHOTO_SCORE_TEST_SUPABASE_PORT` to target another disposable local instance with the standard development keys. A fresh project runs the canonical SQL under [supabase/migrations](../../supabase/migrations).

Unit tests use dummy credentials and injected dependencies. Integration tests connect to loopback, use temporary accounts and upload images generated in memory. `mock_openrouter` replaces the provider transport. The actual validation, formatting, database calls and scoring code still run. Triage tests replace the two calls that judge a contact sheet. The checkout tests simulate Stripe and sign synthetic webhook payloads.

## Choose a test

| Concern | Coverage |
| --- | --- |
| Query ownership, first login, signed URLs and storage | [Account integration](tests/test_integration.py), [user journey](tests/test_e2e_user_journey.py) |
| Default weights, incomplete historical scores, cache sharing and concurrent reviews | [Review integration](tests/test_review_integration.py), [model contract](tests/test_review.py) |
| Duplicate queue entries, worker races and refunds | [Queue integration](tests/test_queue_integration.py) |
| Direct upload, contact sheets, ZIP contents and permanent selections | [Triage scoring](tests/test_triage_scoring_integration.py), [expired jobs](tests/test_triage_cleanup_integration.py) |
| Billing availability, signatures and duplicate delivery | [Billing](tests/test_billing.py), [credit operations](tests/test_credits.py) |
| Sync conflict resolution and paging | [Sync](tests/test_sync.py) |
| Migrations and column names | [Schema compatibility](tests/test_e2e_upload_score.py) |

Run one set by passing its path to pytest, for example `uv run --frozen pytest tests/test_review_integration.py -q -rs`. When adding an integration test, use `requires_supabase`, `integration_client` and `auth_headers`. Open `/api/auth/me` to grant a new user's trial balance. Include `cleanup_storage` when writing library photos. Remove any temporary triage objects your test creates.

## Check a running process

Start [the API](README.md#server-configuration), then run

```sh
uv run --frozen python tests/ux_smoke_test.py --url http://127.0.0.1:8080
```

This checks both health routes, the generated API docs and access control. Add `--token-env PHOTO_SCORE_TEST_TOKEN` to use a test user's access token from the environment. This also checks the balance, photo listing and sorting, previews of default and custom weights, a missing photo and request validation. The script prints which checks ran. `--image` sends the specified photo to the API for direct scoring, which can use a credit and incur provider charges. Leave that option out during routine checks.

The [manual checklist](tests/ux_test_checklist.md) covers the account UI. [Browser automation](../webapp/README.md#checks) uses local fixtures for auth, API responses, provider calls and checkout.
