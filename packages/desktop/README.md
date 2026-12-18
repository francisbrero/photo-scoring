# PhotoScore desktop

Work directly with folders, review a shortlist and copy full-resolution originals. The renderer uses Electron and React. Its bundled Python sidecar shares the CLI's image hashing, scoring and SQLite cache.

## Start from source

Use Node.js 22.12+, npm, uv and Python 3.11. From `packages/desktop` run

```sh
npm ci
(cd sidecar && uv sync --frozen)
npm run build
npm start
```

The renderer imports the scoring defaults from [shared/review.ts](../shared/review.ts) and one welcome image from the web app. Keep the monorepo together. You only need to install JavaScript dependencies in this package for desktop use.

## Review a folder

1. **Add folder** opens a recursive photo library. Use **Refresh folder** after editing files or adding new ones.
2. **Score All** fills in missing reviews. Stop a batch after the current photo. Completed reviews are cached by file content, model and revision.
3. Open a photo. Use **←** and **→** to compare frames, **F** to favorite and **Esc** to return to the grid. Drag the divider to resize the analysis panel.
4. **Weights** reranks the library using stored ratings. The slider starts at 60% aesthetic and 40% technical. Reset restores the default. **Export** downloads a CSV of the scored photos in the current view.
5. Filter by **Favorites** to keep a shortlist or limit AI scoring to those photos. **Copy favorites** writes one original per distinct favorite in the current folder. A name collision adds a suffix to the new copy. A changed file stops copying and prompts a refresh. Previously completed copies stay in place.

## Choose a scoring mode

| Mode | Processing and cost |
| --- | --- |
| Local estimate | Default. Uses Pillow on the CPU. Requires no account or internet. Results match the CLI's quick mode. |
| Local AI · Qwen | Optional download. Qwen3-VL 2B adds visual judgment, descriptions, critiques and editing tips. Runs on your computer without uploading photos or spending credits. |
| OpenRouter key | Sends a resized JPEG to Gemini using your key from Settings or `OPENROUTER_API_KEY`. Provider charges apply. Reuses the CLI's matching OpenRouter reviews. |
| Cloud AI | Uses a hosted PhotoScore account. Sends a resized JPEG and original content hash to the configured API. New reviews use account credits. Set `PHOTO_SCORE_API_URL` to use your own deployment. |

## Download Local AI

1. Choose **Local AI · Qwen** above a folder or in **Triage**. You can also start in **Settings → Local AI**.
2. Click **Download Local AI**. The app installs its own Python runtime and libraries, then downloads and checks the 4.26 GB model. Allow about 6 GB of free space on Apple Silicon. You can close the dialog, cancel or resume setup. If you already downloaded the CLI model, use **Set up Local AI** to install just the runtime and verify the existing weights.
3. Wait for **Ready** and the detected device. Open a photo and click **Score photo**, or use **Score All**. The first review loads the model. The worker releases it after three idle minutes. CPU inference can be slow.
4. To remove the download, open **Settings**, use the bin icon next to **Local AI** and confirm. This removes the desktop runtime and the weights shared with the CLI. Photos, existing scores, critiques and favorites stay on disk.

The app remembers a local scoring mode across launches. Cloud reviews require an explicit choice. A failed local review never triggers a cloud request.

For each aesthetic attribute, Local AI averages the Qwen judgment and the pixel estimate. Technical attributes use the same local measurements in both modes. Model feedback can miss the photographer’s intent or invent details. Inspect a frame at full resolution before discarding it.

## Triage a folder

Choose a folder, a mode, a count or percentage and a criterion. Identical files count once. **Standout** ranks visual impact. **Technical quality** uses the same focus, exposure and noise measurements in both local modes, so Local estimates is faster for this purpose. **Portfolio** applies the default 60/40 mix and penalties for severe technical problems. Both local modes reuse saved reviews. **Review scores** opens all reviewed photos, including those outside the shortlist. Only checked picks are copied to the destination.

Use **Favorite picks** to save checked selections without copying files. This adds to existing favorites. The selection dialog is temporary. Cached scores and favorites persist across launches.

The two paid modes send contact sheets via account credits or an OpenRouter key. They support one or two passes and a custom selection instruction. See [the local triage evaluation](../../evals/triage/README.md) for ratings, rankings and known limitations.

## Storage

The sidecar stores cached scores and settings in `~/.photo_score`. Saved desktop credentials are local files in that directory. Keep it private. The Electron profile stores recent folders, weights and favorites by content hash. Identical images share favorites across folders. The browser workspace is separate.

Electron launches the sidecar on a dynamic loopback port and restricts API calls to its own window with a per-launch token. The health endpoint is public on loopback. A manually started server without a session token has no equivalent protection.

## Development and checks

```sh
npm run typecheck
npm run lint
npm run build
npm run test:e2e
(cd sidecar && uv sync --frozen --extra dev && PYTHONPATH=../../.. .venv/bin/python -m pytest -q)
```

The Electron test uses an isolated profile, the ten bundled samples and temporary folders. For live editing run `npm run dev` and then `NODE_ENV=development npm start` in another terminal. Vite serves the renderer on port 5174.

To exercise the real optional install, resume, scoring, triage and restart in a temporary profile, run `PHOTO_SCORE_TEST_PACKAGED=1 PHOTO_SCORE_TEST_LOCAL_AI=1 npm run test:e2e -- e2e/local-ai.spec.ts`. This downloads several GB. Set `PHOTO_SCORE_TEST_QWEN_DIR` to an existing Qwen model directory to test setup from a private copy of CLI weights instead.

## Local Apple Silicon package

Run these commands after `npm ci` on an Apple Silicon Mac with native arm64 Node, uv and the Xcode command line tools. The script builds the renderer, uses a separate arm64 Python 3.11 environment for the sidecar, verifies both architectures and signs the app locally. It honors explicit `UV_PROJECT_ENVIRONMENT` and `UV_PYTHON` overrides.

```sh
npm run pack:mac:local
PHOTO_SCORE_TEST_PACKAGED=1 npm run test:e2e
```

The output is `release/mac-arm64/Photo Scorer.app`. At the repository level, `packages/release` contains a shortcut to that app and a standalone `Photo-Scorer-mac-arm64.zip`. The archive excludes weights and PyTorch. Ad hoc signing is suitable for local testing. Distribution needs a separate signing and notarization process. Verify each target OS before shipping.
