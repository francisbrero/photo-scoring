# PhotoScore architecture

The basic unit of work is an image review. It contains six normalized attributes and optional feedback. Sorting, filtering and changing weights use the attributes already available. See the [quick start](README.md) for running examples and the [refresh log](docs/refresh.md) for assumptions and verification.

## Where the photo goes

| Entry point | Processing | Saved data |
| --- | --- | --- |
| Browser studio at `/` | Local pixel measurements. Optional OpenRouter review sends a resized JPEG after explicit confirmation. | IndexedDB on the current origin stores previews, ratings, written reviews and favorites. |
| CLI quick mode | Local Pillow measurements | SQLite and exported CSV |
| CLI local AI | Qwen3-VL for aesthetics and feedback, Pillow for technical measurements | SQLite and exported CSV |
| CLI cloud | Resized JPEG to OpenRouter | SQLite and exported CSV |
| Desktop library | Local estimates by default. Optional offline Qwen for reviews. The OpenRouter key mode sends a resized JPEG directly. Cloud AI sends a resized JPEG and original hash to FastAPI. | SQLite, Electron preferences and favorites, plus account cache for hosted results |
| Offline triage in desktop and CLI | Quick, Qwen, Apple Vision, Curator, or the two aesthetic rankings combined | Local SQLite ratings and optional sealed choices. Electron holds blind drafts. Desktop copies selected originals on request. The CLI writes symbolic links. |
| Account web app at `/cloud` | Hosted upload to Supabase Storage. FastAPI sends a resized image to OpenRouter. | Cloud storage and account-scoped Postgres rows |
| CSV viewer | Python serves listed files and scores on loopback. | In-memory favorites and score adjustments until reload or export |

In the browser, indexed data belongs to the origin and browser profile. It cannot be shared automatically with the SQLite library. The desktop and CLI use the same local database. A CSV can contain filenames, timestamps, inferred places and GPS coordinates. Treat it as private.

## Scoring and identity

All attributes range from 0 to 1. Higher values are better. The default aesthetic group uses composition, subject strength and visual appeal in proportions 40/35/25. The technical group uses sharpness, exposure balance and freedom from noise in the same proportions. The historical field `noise_level` means cleanliness.

The default score is 100 × (0.6 × aesthetic + 0.4 × technical). Sharpness below 0.2 and exposure below 0.1 apply proportional penalties of up to 50% and 30%, multiplied together. [ScoringReducer](photo_score/scoring/reducer.py) reads YAML weights and thresholds. [Shared TypeScript scoring](packages/shared/review.ts) reranks photos in both browser and Electron. The [hosted reducer](packages/api/api/services/scoring.py) uses the same defaults for both new and saved attributes. Pixel measurements use different browser and Pillow primitives, so the two estimators can return different attributes.

[ScoringPipeline](photo_score/scoring/pipeline.py) looks up the SHA256 hash of the original bytes, model identifier and revision. Renaming a file or changing weights leaves this identity intact. Changing the prompt, preprocessing or estimator can change the measurements and requires a new revision. Cached feedback is independent of the user's chosen weights. A missing record in `rescore` is reported and skipped. No inference client is created.

| Python producer | Model | Revision |
| --- | --- | --- |
| Quick CLI and desktop | `local/pillow` | `quick-v3` |
| Local AI CLI and desktop | `local/qwen3-vl-2b-instruct` | `local-review-v5` |
| Apple Vision triage | `apple/vision-aesthetics` | `vision-v1b-` followed by the macOS version and CPU architecture |
| Curator triage | `local/clip-vit-l14-ava` | `curator-v1` |
| Direct OpenRouter CLI and desktop | `google/gemini-3.1-flash-lite` by default | `review-v2` |
| Hosted account and desktop cloud | `google/gemini-3.1-flash-lite` | `cloud-v2` |

[Model defaults](photo_score/models.py) are shared by the Python CLI and desktop. The independently deployed [API](packages/api/api/services/openrouter.py) and [browser client](packages/webapp/src/studio/analyze.ts) hold corresponding defaults. Keep the three entry points aligned when updating models. Historical rows retain their original identities. Desktop sync filters by the desktop cloud identity. Supabase stores paid results by user and image hash, with the producing model inside the attributes.

## Component boundaries

- [Browser](packages/webapp/README.md) uses React and Vite. Its default route avoids initializing authentication. Import hashes before decoding, handles one photo at a time and persists completed results so an interrupted batch can resume. The sample set is separate from imports. A browser OpenRouter key lives in memory for the submitted batch.
- [CLI](photo_score/cli.py) discovers files recursively. A normal AI cache miss requests scores, a description and a critique together, then validates the response. EXIF is read from the local original. Comparative calibration and contact-sheet triage are distinct opt-in workflows.
- [Viewer](serve_viewer.py) serves the built React app in CSV mode, or the original correction editor with `--legacy`. It restricts image access to rows in the selected CSV under the specified photo directory. Exported scores from a custom configuration remain visible until the user changes weights.
- [Desktop](packages/desktop/README.md) starts a Python sidecar on an available loopback port. Electron attaches a session token to the main window's requests to that API. The sidecar reads files, generates previews and uses the Python scoring code. Triage copies checked selections to a separate destination and avoids overwriting existing files.
- [API](packages/api/README.md) verifies Supabase sessions and checks ownership. [Account reviews](packages/api/api/services/reviews.py) share cached attributes, metadata, features and feedback across four synchronous routes. A short-lived [database claim](supabase/migrations/20261215020000_photo_reviews.sql) coordinates concurrent requests without holding a lock during inference. The provider response and debit commit together. The web upload page uses synchronous scoring. Hosted triage starts background processing. [Permanent library storage](packages/api/api/services/library.py) is shared by uploads and selections from temporary contact sheets. The queue endpoint reserves a credit, starts background processing and shares the same review cache. The [queue transaction](supabase/migrations/20261215030000_queued_reviews.sql) prevents duplicate submissions and repeat refunds. Edge workers are optional.
- [Credit service](packages/api/api/services/credits.py) calls a [PostgreSQL function](supabase/migrations/20261215010000_credit_changes.sql) with the service role. Each balance change and its transaction commit together under a row lock. Checkout retries reuse the existing purchase by session ID. An account balance read cannot suppress the initial grant. The API publishes available plans to both web billing screens.

## On-device review and triage

The [desktop installer](packages/desktop/sidecar/handlers/local_ai.py) bundles uv, the root dependency lockfile and the [worker](packages/desktop/sidecar/ai_worker.py). An explicit setup action installs a managed Python 3.11 interpreter and the locked dependencies under `~/.photo_score/local-ai` for Qwen or `~/.photo_score/curator` for Curator. Each runtime reuses the [CLI model directory](photo_score/inference/local/model_manager.py), checks the SHA256 of the pinned weights, tests the processor and records the device and installation identity. The 0.5 lock retains the 0.4 Qwen installation identity because its packages and hashes are unchanged.

The scoring worker starts on the first uncached review and communicates over private pipes. It loads local files with the Hub offline, receives no API credentials and exits after three minutes idle. The sidecar validates reviews, uses the CLI cache identity and handles a bad photo separately from a failed model. No local mode falls back to a hosted review.

[Local triage](photo_score/triage/local.py) reuses the library’s aesthetic, technical or default combined scores for Quick and Qwen. The [original editorial comparison](evals/triage/README.md) preserves its historical file order for exact reproduction. Current desktop and CLI rankings break ties by ascending content hash. Remote contact sheets require choosing a paid backend explicitly.

`quick-v3` measures fine detail relative to coarse edges, the distribution of quiet and detailed regions, tonal spread, noise and clipping. For `local-review-v5`, Qwen supplies three integer ratings from 0 to 100. The client divides each by 100 and averages it with the corresponding aesthetic estimate. Both local backends measure technical attributes on a preview made directly from the oriented original, limited to 512 pixels on the long side. The longer Qwen preview is limited to 768 pixels.

[Apple Vision](photo_score/inference/local/apple.py) uses the system aesthetics request on macOS 15+. [Curator](photo_score/inference/local/curator.py) runs an ONNX image encoder and an aesthetic prediction head on the CPU. These models produce standalone ratings and leave the six library attributes unchanged. The cache also holds Curator embeddings. The [blended ranking](photo_score/triage/selection.py) uses the two models’ average ranks for tied scores, with 75% weight on Vision. It is recomputed for the current photos. Optional [burst grouping](photo_score/triage/groups.py) compares cached visual fingerprints in content order. The best photo in each group keeps its place relative to other representatives. Alternatives move to the end and remain available for inspection.

## Testing a shortlist

The [keeper test](docs/plans/keeper-recall.md) fixes a separate review limit of floor(30% × distinct photos) for each collection. [Reference validation](photo_score/triage/reference.py) matches the bytes of previously chosen originals, or looks up a completed blind review by the digest of all distinct photo IDs. The blind review requires one keep or pass for each photo. SQLite retains the positive IDs under `keeper_tests` and the first reference digest under `keeper_baselines`. A separate local set of digests under `keeper_exposures` detects later tests that reuse a ranked photo. It stores no paths, dates, scores or album membership. A missing, changed or late reference cannot qualify as an independent test. Older exact-set records remain valid. Overlaps with earlier versions, other apps or another computer are undetectable.

The [cache](photo_score/storage/cache.py) also records a digest of the first offline method, burst setting, integer target and ordered scored IDs in `keeper_trials`. A changed order or setup is exploratory. Comparing alternatives before choosing a first ranking records a null digest. This prevents a winner selected after inspecting the comparisons from confirming the goal.

The ranking code has no access to the reference decisions. [Exact recall](photo_score/triage/keepers.py) uses the actual display order, counts an unscored keeper as missed and assigns no credit to a similar frame. Opening additional frames in desktop increases the review count. [Comparison](photo_score/triage/comparison.py) reconstructs complete orders from cached measurements. Both interfaces can fill missing built-in ratings and explicitly requested installed models, then export the same counts-only CSV. No personal decisions enter desktop sync or model training.

The [offline selection report](evals/selection/REPORT.md) uses the same template in the desktop app and standalone HTML. The [desktop dialog](packages/desktop/renderer/src/components/Triage/SelectionReport.tsx) embeds it in a sandboxed frame. The report receives only aggregate counts, method names and test status. It has no access to originals or desktop APIs. The alternative rankings are projections. Only the initial shortlist with its actual review count and loaded previews can confirm a desktop result.

The [sidecar](packages/desktop/sidecar/handlers/triage.py) owns a single in-memory job. A newly opened window can reattach to unfinished work or unread results. For a window reload, [session storage](packages/desktop/renderer/src/components/Triage/session.ts) carries the current job ID, checked IDs and extra reviews across the navigation. Closing the window ends this temporary draft. Completed results include aggregate comparisons. Reconnecting previews and copying checked files by relative path and verified content hash work independently of the original engine process. The CLI records exposure at the first visible output link and rolls back interrupted publication when possible.

## Maintenance

The [decision records](docs/adr/README.md), product drafts and historical experiments describe earlier design choices. The current entry points, tests and component READMEs describe supported behavior. Keep the [migration sequence](supabase/migrations) reproducible on an empty database. Review backfilled migrations against any existing deployment before applying them.
