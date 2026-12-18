# PhotoScore API

Only the account features need this service. The [browser studio](../webapp/README.md), CLI and desktop local estimates work independently.

## Local setup

Use Python 3.11+, uv, the Supabase CLI and a running Docker engine. From the repository root, start the local Supabase project.

```sh
supabase start
supabase status
```

A fresh database applies the SQL files in `supabase/migrations` in timestamp order. The backfilled `20260109000000_photo_pipeline.sql` creates missing tables used by the later triage trigger. The migration `20261215000000_private_storage.sql` creates the private photos bucket if absent and keeps existing bucket settings.

### Upgrading an existing project

Back up the project, compare its migration history and schema with the repository and verify bucket visibility. Resetting an existing database deletes data. Apply [the credit migration](../../supabase/migrations/20261215010000_credit_changes.sql) before rolling out this API version. The service uses its `apply_credit_change` function for trials, purchases, charges and credit refunds. The migration also enforces one purchase per Stripe Checkout session. Check for historical duplicates first.

```sql
select stripe_payment_id, count(*)
from public.transactions
where type = 'purchase' and stripe_payment_id is not null
group by stripe_payment_id
having count(*) > 1;
```

Reconcile any returned rows with the ledger before applying the index. The migration leaves earlier purchase records intact. Apply [the review migration](../../supabase/migrations/20261215020000_photo_reviews.sql) next. It requires the credit function and the existing user and image hash uniqueness constraints on the three cache tables. Finally apply [the queue migration](../../supabase/migrations/20261215030000_queued_reviews.sql). It preserves the input order for contact sheets, restricts job writes to the API and commits reservations and refunds with their queue changes. Check for unfinished jobs before upgrading the API and optional workers together. Older workers sent a key in the URL. Replace that configuration with the header described below. Keep all service credentials out of client builds.

### Server configuration

Create an ignored `packages/api/.env.local` with server values from your local project. Existing shell variables take precedence. The API also reads the root `.env` and the working directory's `.env`.

```dotenv
SUPABASE_URL=http://127.0.0.1:54321
SUPABASE_SERVICE_KEY=replace_with_local_service_role_key
SUPABASE_JWT_SECRET=replace_with_local_jwt_secret
OPENROUTER_API_KEY=replace_with_server_openrouter_key
```

The secret is required for HS256 user tokens. ES256 and RS256 tokens are validated through Supabase Auth. Keep the service key, signing secret and OpenRouter key on the server. A new review can incur provider charges even with a local database.

```sh
cd packages/api
uv sync --frozen --dev
uv run --frozen uvicorn api.main:app --host 127.0.0.1 --port 8080
```

Check [health](http://127.0.0.1:8080/health) and [API documentation](http://127.0.0.1:8080/docs). The health endpoint checks that the process is up. Exercise authenticated endpoints to check database access.

In the root `.env`, set `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` to the same project's public URL and public client key. Leave `VITE_API_URL` empty to use the development proxy on port 8080. Restart Vite and visit [the account pages](http://localhost:5173/cloud). Set `PHOTO_SCORE_API_URL=http://127.0.0.1:8080` when running the desktop sidecar against this API.

## Data flow

- Account uploads persist files in the photos bucket. HEIC is converted to JPEG. The upload route looks up the signed-in user's image hash and returns the existing ID for a duplicate. The library fetches results in pages. The API signs private storage URLs in batches for one hour.
- The web client calls `POST /api/photos/{id}/score` for unscored images, one at a time. Keep that page open until completion. A failed item can be retried. The separate queue route remains available for earlier clients.
- Desktop cloud scoring uses `/api/inference/analyze`. This route, `/api/inference/metadata`, `/api/photos/score-direct` and the synchronous uploaded-photo route all share a single review by account and image hash. Starting from the metadata endpoint also saves the scores and critique for a new review. Earlier rows can contain only a subset of those fields.
- A new synchronous review costs one credit. The service claims a miss for up to ten minutes, releases the database lock and calls the provider. The cache and debit commit together after validation. A failed model response releases the claim without charging. A retry can reuse a saved review even if updating the library page failed. HTTP 409 means another request holds the photo or the remaining credit. Retry after that request finishes. A crashed worker's claim expires automatically.
- Explicitly refreshing a critique requests new provider feedback. Changing the weights locally or calling `POST /api/photos/rescore` makes no inference requests. The endpoint skips incomplete measurements, normalizes the relative weights in each group and only writes updated scores when `persist` is true. Omit `photo_ids` for the whole library. An empty list selects nothing.
- `POST /api/photos/{id}/score/queue` reserves one credit when a job is created. The API starts background processing. Only one worker can claim a pending job. A cache hit or failed review ends the job and returns its credit in one transaction. Check `GET /api/photos/{id}/status` for completion.

## Hosted triage and workers

Keep the API process running during queued reviews and triage. FastAPI starts the work after sending the initial response. A process restart can interrupt this work. Review pending and processing jobs, cached results and the ledger after an interruption.

The web client uploads temporary originals directly to the private photos bucket. The API can also accept multipart uploads. Triage analyzes contact sheets with two models and charges by batch size. Results are available for 24 hours. `GET /api/triage/active?include_completed=true` lists recent shortlists as well as running jobs.

`POST /api/triage/{job_id}/proceed` takes `{"photo_ids":["…"]}` with the selected triage record IDs. The browser sends one photo at a time. Omitting the body chooses all picks. The API copies the selected files to the account library, then runs the ordinary synchronous scorer. The response includes `scored_count`, `credits_deducted` and the compatibility field `queued_count`. After a failed review the permanent copy remains available for a retry. The full ZIP download preserves the temporary originals, including HEIF files.

For physical cleanup, call `POST /api/triage/internal/cleanup` periodically from a trusted process. Set a dedicated `INTERNAL_API_KEY` on the API and send that value as the `X-Internal-Key` request header. The API removes expired temporary objects before deleting their job records. Expiration alone does not remove stored bytes. Inspect stuck processing jobs separately.

The optional [Edge Functions](../../supabase/functions) need `API_BASE_URL` pointing to your own backend and the same dedicated `INTERNAL_API_KEY`. The queue function also uses the Supabase runtime's project URL and service key for database access. Internal routes reject requests without a matching header. The normal web and desktop clients need no worker credentials.

## Optional checkout

The web pricing and account screens both read `GET /api/billing/plans`. Purchases are unavailable without server-side `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` and a price ID for the selected plan. Use Stripe test mode for development. Checkout verifies that the configured price is active, one-time, in USD and matches the API's plan amount.

| Server variable | Credits | Price in USD |
| --- | ---: | ---: |
| `STRIPE_PRICE_ID_100` | 100 | $2 |
| `STRIPE_PRICE_ID_500` | 500 | $8 |
| `STRIPE_PRICE_ID_2000` | 2,000 | $25 |

Set `CORS_ORIGINS` to a JSON array of trusted web origins, including the exact scheme, host and port used for checkout success and cancellation. The development defaults include `http://localhost:5173` and `http://127.0.0.1:5173`.

Configure the Stripe [webhook endpoint](https://docs.stripe.com/events/manage-webhook-endpoints) at `POST /api/billing/webhook` for `checkout.session.completed` and `checkout.session.async_payment_succeeded`. Use the endpoint's signing secret. The API verifies signatures, waits for a paid session and checks the account, plan, currency and amount before crediting the ledger. Sending the same paid session again reuses its purchase. Returning to the browser alone cannot add credits. See also [Stripe Checkout fulfillment](https://docs.stripe.com/checkout/fulfillment).

## Checks

See the [testing guide](TESTING.md) for running the integration suite and smoke checks. From `packages/api` run

```sh
OPENROUTER_API_KEY=test-key uv run --frozen pytest -q -rs
uvx ruff check .
uvx ruff format --check .
docker build -t photo-score-api:local .
```

The integration suite uses a local Supabase project on port 54321 with the default development test keys. It creates temporary users and storage objects. Set `PHOTO_SCORE_TEST_SUPABASE_PORT` to point it at another disposable local instance. These tests are skipped if local Supabase is unavailable. Model calls use fixtures. The Docker image runs as a non-root user on `PORT` (default 8000). Provide environment variables at runtime.
