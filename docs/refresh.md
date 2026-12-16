# Refresh decisions • 2026-12-15

## Assumptions

- Personal culling is the first milestone. A new user should be able to rank a folder without an account, GPU, database, network inference or payment. The React web app is the primary entry point. Keep the existing hosted routes and give the Electron companion direct access to full-resolution originals.
- The useful output is a shortlist a photographer can defend. Keep the six attributes and editable 60/40 mix. Separate repeatable measurements, sample editorial ratings and optional model judgments. The local estimates cannot recognize people, intent or a decisive moment.
- Imports stay in the browser by default. Keep downsized previews, ratings and favorites locally for reloads. Never modify originals. Clearing the library removes the saved workspace. Deduplicate identical files by content. A failed import should leave the last good selection available.
- Use an explicit action for remote review and disclose the destination and potential cost. Never bundle a repository API key. Don't upload the owner's test collection or spend credits to run tests.
- Prefer one vision call for the normal cloud scoring path. Keep comparative calibration and grid triage as advanced options. Preserve historical cache identities. Keep billing policy, deployment and publicly signed distribution out of this refresh.
- Treat the existing API's credit packages as authoritative where the two account screens disagree. Only offer purchases with an explicit Stripe configuration. Replace the unconnected contact form with project issues and an optional public support email. Keep the existing terms for review by the operator.
- Use landscapes already referenced by the original home page for a bundled, labeled sample set. Ratings and critiques for these examples are illustrative editorial judgments.
- Existing uncommitted changes in TODO.md and uv.lock belong to the owner.

## Model selection

Checked the [OpenRouter model catalog](https://openrouter.ai/api/v1/models) for image input and text output. [Gemini 3.1 Flash Lite](https://openrouter.ai/google/gemini-3.1-flash-lite) is the default for throughput and availability. [Qwen3 VL 235B Instruct](https://openrouter.ai/qwen/qwen3-vl-235b-a22b-instruct) supplies a second opinion in comparative workflows. No quality advantage is assumed without a photographer-rated benchmark. Prices and provider availability can change.

The optional local backend uses [Qwen3-VL 2B Instruct](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct). The weights and Torch runtime are a separate download for both the CLI and desktop. Read GPS from EXIF when present and suppress the small model’s guesses about locations. Avoid applying the historical Qwen2 calibration to this model.

The first local trials produced many ties. The model also assigned low noise-control scores to pictures it described as clean. The final prompt asks for a description, three aesthetic ratings, a critique and a concrete edit. The technical attributes come from Pillow on the same decoded preview. Uniform frames and extreme noise with little coherent detail bypass generation because the model attributed intent to random static.

## Design choices

- **Default to private processing.** A bare CLI run, a weights-only configuration, a new desktop window and browser imports all start locally. A model or account must be chosen for remote analysis. The CLI’s explicit `auto` mode can use the cloud if a local model is unavailable.
- **Treat local estimates as a first pass.** Estimate noise from changes across diagonals of adjacent pixels, discount that noise in focus estimates and measure layout at a coarser scale. A simulated static frame fell from 71.9 to 10.7 out of 100. Browser canvas and Pillow can resample large photos differently. The scores have no ground truth calibration.
- **Keep the cost visible.** A normal cloud miss requests all six ratings and feedback together. A failed request can be retried. Comparative calibration and contact sheets are separate workflows. Filtering to favorites first lets a user limit AI calls. Stop batch reviews on service-wide failures, keep completed reviews and report individual unreadable files.
- **Preserve previous work.** The CLI and desktop use a SHA256 hash, model ID and revision. Direct OpenRouter scores share the CLI’s `review-v2` identity. Paid hosted reviews use `cloud-v2`. Old desktop reviews remain readable. Changing a weight does not trigger a new review. Hosted paid results are still reused per user and image hash. See [cache identities](../ARCHITECTURE.md#scoring-and-identity).
- **Keep normal hosted uploads synchronous.** The authenticated web client submits one photo at a time. The four synchronous review routes share a per-user cache. A new review consumes a credit when the full result is saved. Hosting requires Supabase and an API process. For older clients, the API can also start queued reviews in the background. A queue reservation is returned on a cache hit or failure. Only one worker can claim each pending job.
- **Keep the shortlist reproducible.** Store each contact sheet’s input order explicitly. Timestamps alone can tie for every photo uploaded together. Keep temporary triage jobs available for 24 hours. Save chosen originals to the permanent library when the user requests scoring. Reuse an existing review when possible.
- **Keep local data separate.** A private browser workspace stores downsized JPEGs and scores in its origin’s IndexedDB. Store previews as bytes when the browser rejects blobs, as observed in private WebKit sessions. Desktop selections are local content hashes. The CLI viewer serves listed files on loopback. Account uploads can persist full originals in Supabase Storage. Personal scores, credentials, EXIF and originals are outside source control.
- **Support local distribution.** Build [Electron 45.7.0](https://releases.electronjs.org/release/v45.7.0) with a native Python 3.11 sidecar. The Apple Silicon app is ad hoc signed for local testing. Developer ID signing, notarization, publication and deployment are separate release steps.

## Desktop 0.5 and personal keeper tests · 2026-12-16

- **Measure exact choices.** The [keeper recovery plan](plans/keeper-recall.md) sets separate targets for recall and review effort. Treat public contact sheets, owner ratings, AI editing and crowd preferences as different checks. None establishes a new photographer’s own recall. Keep personally selected originals, sealed reviews and generated shortlists on the local machine.
- **Preserve affordable defaults.** Use Apple Vision for the initial desktop shortlist on supported Macs. It needs no separate weights. Other systems start with Quick. Keep the existing CLI Quick default and offer explicit Apple Vision, Curator and combined rankings in both places. The desktop library still starts with pixel estimates. Keep burst deferral optional because its benefit varies by collection.
- **Keep the rest accessible.** Published photographer choices often fall below the initial cutoff. Offer another 10% of the offline ranking at a time, stopping at the review budget before crossing it. Require an explicit action to see additional frames. Count each extra frame once, keep the initial result fixed and exclude any session over budget from a passing verdict.
- **Separate delivery from experiments.** The refreshed app and conflict resolution belong to the existing pull request. The selection work builds on that branch. Keep experiments that fail their predeclared checks in the evaluation tools and documentation. No paid calls, public distribution, automatic training or changes to original photos are needed to run a keeper test.

### Desktop 0.5 verification

The Apple Silicon ZIP was unpacked and its signature verified locally. Eight packaged workflow tests passed, followed by separate tests with real Curator and Qwen weights. These exercised reuse of CLI downloads, local ranking, restarts, interruption, removal and reuse of saved reviews. The local build has an ad hoc signature and has not been notarized.

We replayed [29 public collections](../evals/selection/REPORT.md#recompute-from-the-source-material) in an isolated profile using cached reviews. The packaged app completed 58 jobs across 5,972 photos, with grouping off and on. Its comparison rows matched all 460 complete orders at 10%, 20% and 30%, including the number of reviews required to reach 90%. All 7,880 individual keeper positions matched. The CLI reproduced the counts in 58 CSV exports and created the expected 28,180 working links across the separate shortlists. Both excluded the four incomplete Qwen orders on Gallery. The offline report retains the original missed review in its denominator.

On the public 52-frame project we also entered all decisions through the keyboard, resumed the blind review after restarting the engine and checked a separate folder of renamed originals. Each route found 3 of 11 picks in 15 Apple Vision reviews. We checked per-photo ranks, additional reviews and original file copies. These are workflow checks. The [keeper recovery goal](plans/keeper-recall.md) remains open.

### Memory use on Apple Silicon

A long public Qwen run caused memory pressure on a 24 GB Mac. The local client now releases unused Metal buffers after processing the prompt, every four generated tokens and after each review. The callback returns the original score tensor unchanged. The model stays loaded. CPU and CUDA generation are unchanged.

On nine public examples, the largest [Metal driver allocation](https://docs.pytorch.org/docs/2.11/generated/torch.mps.driver_allocated_memory.html) sampled at token boundaries fell from 13.55 GB without periodic [cache release](https://docs.pytorch.org/docs/2.11/generated/torch.mps.empty_cache.html) to 6.05 GB every 16 tokens and 5.63 GB every four. These measurements include cached memory and describe one process. Actual system requirements depend on the input and other applications. Each response was byte-identical across the three runs. One exceeded the token budget while repeating its critique and still counted as an invalid review. No retry or estimate replaced it.

The check used native arm64, Torch 2.11, Transformers 5.3 and `local-review-v5`. The one-based input positions in ascending content order were Gallery 106 and 100, Lully 12, Pavement 281 and Six walks 17, 86, 714, 718 and 720. The first example exercised the full 384 tokens. The other eight averaged 4.31, 4.25 and 4.33 seconds respectively. All three runs started each subsequent photo with unused buffers released. Timing is descriptive.

## Desktop 0.4 and triage evaluation

- **Use the desktop UI for local Qwen.** The browser workspace remains independent. It links to desktop setup from the AI review dialog. The desktop library and triage dialog both offer the model. Restore a previous local choice on startup. Require an explicit selection for paid services.
- **Keep installation optional.** Package the installer and lockfile, then fetch the Python runtime and the pinned model only on request. The runtime belongs to the app. The weights are shared with the CLI. Ask for confirmation before removing them and retain the review database.
- **Use the same shortlist in the CLI and desktop.** Default the CLI’s `triage` command to local estimates. Require `--backend cloud` for paid grids. Rank exact-content duplicates once. A stop request lets the current review finish. Save each review independently and rerank with no second model call.
- **Evaluate local modes on public photos.** No owner photos, API credentials or cloud credits are needed. Treat the assistant’s visual ratings as one subjective reference. Freeze the ratings before inspecting scores, tune on 40 DIV2K photos, reserve the other 60 for the final comparison and check 24 Kodak originals against damaged copies. Record mismatches as well as successful selections.
- **Share technical measurements.** Each mode measures the same 512-pixel preview. The model also sees a 768-pixel preview for its aesthetic ratings and critique. Qwen’s aesthetic answers clustered tightly. The development comparisons favored averaging those judgments with structural estimates in equal proportions. Keep the default 60/40 category mix. See the [evaluation protocol and scores](../evals/triage/README.md).
- **Distribute locally.** Generate the native Apple Silicon bundle and ZIP under `packages/release` via the packaging script. The shortcut references the Electron build output. Leave signing for public distribution, publication and deployment to a separate release.

### Desktop 0.4 verification

- 158 core tests and 33 sidecar tests passed. Desktop type checks, builds, lint, Electron tests in both source configurations and the extracted ZIP passed. The browser suite passed all 25 tests in each of Chromium, Firefox and WebKit.
- An isolated clean install downloaded the model, stopped partway through and resumed. The final ZIP also recognized a private copy of CLI weights, installed its own libraries and verified the model. Actual Qwen scoring, triage, favorite selection, restart, cached reranking and removal with saved reviews intact passed. Apple GPU runs covered 148 inputs per method. A separate CPU smoke test generated a complete review. Windows and Linux packages were not tested.
- Both methods matched five of twelve reference portfolio selections on the holdout. Full-rank agreement was stronger with Local AI. Both modes preferred all 24 original photos to their damaged counterparts, but neither recovered the top four portfolio choices among the Kodak originals. These results support reviewing picks manually. [See the complete comparison](../evals/triage/README.md).
- Replaying both methods on all three sets produced byte-identical result files from cache. The packaged sidecar and CLI selected the same 12 photos as the evaluator for every backend and criterion on the holdout. The report was checked for working controls, desktop and mobile layout and operation without external requests.

## Initial refresh verification

| Area | Result |
| --- | --- |
| Python CLI and scoring | 144 tests passed. Each of the ten samples ranked above both a blurred copy and a copy with added grain. Quick scores ranged from 50.97 to 76.85. |
| Offline AI | Ten complete reviews each on CPU and Apple MPS with the local weights and network access to the Hub disabled. Repeating the CPU run gave ten cache hits. Repeating and rescoring produced byte-identical CSVs. |
| Browser | 25 tests passed in each of Chromium, Firefox and WebKit against two configurations. Covered phone and desktop layouts, imports, recovery, CSV viewer, corrections, hosted uploads and triage. The six browser measurements matched Pillow within 0.05 on four controlled PNGs. |
| Desktop | 28 Python sidecar tests passed. The Electron workflow passed in development, from the production build and in the self-contained arm64 Mac app. Verified the bundle with `codesign` and compared a copied favorite against the original bytes. |
| API | 142 tests passed using a disposable local Supabase project with all 11 migrations. Covered auth, storage, scoring, credit changes, worker races, refunds and cleanup. Built the API container and checked its health endpoint without network access. |
| Static checks | Python lint and format checks, both TypeScript builds, both ESLint checks and Deno lint and type checks passed. Deno used locally installed Supabase client types. |

Two consecutive Chromium runs exercised the web app, FastAPI, Supabase Auth, Storage and Postgres together. Only the model responses were simulated. After two initial reviews, a four-photo contact sheet produced the same two choices on both runs. The downloaded ZIP contained the exact original bytes of photos 1 and 3. Scoring that selection reused one previous review, charged one new review credit and left three scored photos in the library.

The database tests checked ordering and cleanup across 1,001 inputs. A separate batch of 1,001 saved photos rescored 1,000 complete records and left one incomplete historical record unchanged without a provider call.

Across CPU and Apple MPS, nine of ten AI scores matched exactly. One differed by 4.5 points and four critiques differed in wording. This small, landscape-heavy sample measures whether the workflow works. It cannot establish how well the rankings predict a photographer’s choices. The bundled demo’s editorial scores are independent of these tests.

The [credit migration](../supabase/migrations/20261215010000_credit_changes.sql) locks a user's balance and records its change in a single [database function](https://supabase.com/docs/guides/database/functions). Tests included concurrent trial grants, attempts to spend more than the starting balance, refunds, repeated purchases and signed synthetic [Checkout events](https://docs.stripe.com/checkout/fulfillment). Starting from any of the four synchronous review routes yielded one provider call and one debit for a given user and photo. The tests also checked concurrent requests, expired claims, retry after a malformed response and rollback on a partial cache write. See [upgrade checks](../packages/api/README.md#upgrading-an-existing-project) for the existing-project preflight.

## Operational limits

- Test real provider credentials, availability, spending limits and model quality on a representative collection before a paid batch. OpenRouter responses and Stripe operations used fixtures. No personal collection was uploaded and no paid request was made.
- Keep the browser profile and desktop settings directory private. Browser storage can be evicted. A desktop OpenRouter key is stored in a local settings file until removed. Browser AI keys are used in memory for the submitted batch.
- Review historical migrations, bucket visibility, public terms, real checkout settings and background job recovery before a public launch. No hosted database changes, releases or deployments were made.
- Queue and triage jobs can be interrupted by an API restart. Expiration hides a shortlist. To remove the temporary bytes, a trusted process must call `POST /api/triage/internal/cleanup` with `X-Internal-Key`. See [API setup](../packages/api/README.md). No scheduled task was installed.
- The web dependency audit and desktop production audit reported zero findings. The full desktop audit reported 11 moderate findings in the packaging toolchain. The HEIC decoder is a large on-demand browser chunk. CUDA, Intel Mac builds and Windows and Linux distributions were not exercised.

## Sample images

Unsplash sources used in the review workspace, in display order

1. [Photo 1](https://images.unsplash.com/photo-1506905925346-21bda4d32df4)
2. [Photo 2](https://images.unsplash.com/photo-1501785888041-af3ef285b470)
3. [Photo 3](https://images.unsplash.com/photo-1470071459604-3b5ec3a7fe05)
4. [Photo 4](https://images.unsplash.com/photo-1500530855697-b586d89ba3ee)
5. [Photo 5](https://images.unsplash.com/photo-1519681393784-d120267933ba)
6. [Photo 6](https://images.unsplash.com/photo-1441974231531-c6227db76b6e)
7. [Photo 7](https://images.unsplash.com/photo-1500534314209-a25ddb2bd429)
8. [Photo 8](https://images.unsplash.com/photo-1476514525535-07fb3b4ae5f1)
9. [Photo 9](https://images.unsplash.com/photo-1426604966848-d7adac402bff)
10. [Photo 10](https://images.unsplash.com/photo-1465056836041-7f43ac27dcb5)
