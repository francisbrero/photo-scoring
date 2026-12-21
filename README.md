# PhotoScore

Turn a folder of photos into a shortlist. Review the strongest frames, inspect six ratings and change the balance between aesthetics and technical quality without repeating the analysis.

**See the results without scoring a photo.** Choose **Check my picks → Replay 12 trips**, or run `photo-score replay`. The app and CLI read the same fixed counts. On [12 trips](evals/selection/JOINT-OPENING.md#twelve-new-trips--21-december-2026), Five together found **102 of 120** original AI picks (85%) in 30 reviews per trip. Eight trips reached nine. Try other budgets and editors offline, even with no photos, models or saved reviews on your machine.

**Keep your existing ratings.** Turn on [Saved only](packages/desktop/README.md#changes-in-0617) in the desktop toolbar. It stays on across restarts. The library shows how many scores it reused, and triage stops on missing measurements. For the CLI add `--saved-only` to `run` or offline `triage`.

**Run the app on sample photos.** Choose **Check my picks → All three AI edits → Load sample trips**. The [optional sample](#run-the-15-trip-test) has 1,500 public photos. Choose **Travel editor · Scene coverage**, **30%** per folder and grouping off. Click **Use saved reviews** to require existing measurements. **Start Triage** can compute missing measurements locally. The first AI edit sets the target. Compare the same shortlist with the other edits and inspect missed photos.

**Seeing the same scene twice?** In desktop 0.6.14, choose **Compare similar picks** in the results of Apple Vision or Travel editor · Scene coverage. [Inspect pairs side by side](packages/desktop/README.md#changes-in-0614) and choose which frames to keep for export. The comparison uses only photos already in the shortlist.

**Testing a shoot for the first time?** In the [desktop app](packages/desktop/README.md#check-a-shortlist-against-your-picks), choose **Check my picks** before scoring the folder. Supply exact copies of your keepers or mark them blind. A 30% shortlist missed many of the photographers’ choices on our [public tests](evals/selection/REPORT.md#four-new-shoots). Keep the originals and use **Create shortlist** for a first pass.

For a test that needs no personal labels, open **Selection benchmarks → AI travel edits**. On [15 earlier trips](evals/selection/COVERAGE.md#fresh-result--20-december-2026), **Travel editor · Scene coverage** in 0.6.7 found **126 of 150** independent AI choices in the first 30 of 100 photographs per trip. Eight trips reached nine exact matches. With five slots each, the app and editor shared 30 of 75 strongest choices. At ten they shared 77 of 150. Keep the originals.

Choose **Selection benchmarks → Replay 91 trips** in desktop 0.6.8 to compare three independent AI edits against the same rankings. The [historical replay](evals/selection/COVERAGE.md#replaying-all-91-trips) includes the same 15 trips plus 76 earlier ones. Scene coverage found **770 of 910** original choices and reached nine on **46 of 91** trips. Run `uv run --offline --frozen python -m evals.selection.travel_regression --frozen` in a prepared environment to recalculate the counts without photos or model downloads.

## Start in your browser

Use Node.js 22.12 or newer and npm. From the repository root, run

```sh
npm --prefix packages/webapp ci
npm --prefix packages/webapp run dev
```

Open the local address Vite prints, usually [localhost:5173](http://localhost:5173). No account, API key, Python environment or database is required for this workflow.

1. Try the ten example photos. Their scores and written critiques are illustrative.
2. Choose **Import photos** or drop files and folders into the workspace. The first successful import replaces the examples. Subsequent imports add distinct photos. You can stop a large import and drop the folder again to resume.
3. Use **←** and **→** to browse, **F** to favorite, and **Esc** to exit the expanded view. Switch to the grid to compare the collection.
4. Adjust the weights in **Settings**. The browser remembers the mix. Choose **Favorites** and **Export** to save a ranked CSV of the shortlist. Export from **All photos** to include the full collection.

Local estimates use brightness, contrast, color, edge distribution and detail. They can miss intent, expression and the difference between deliberate motion and missed focus. Check your originals before making final decisions.

The browser stores resized previews, scores and favorites in IndexedDB for the current origin. A different port, host or browser profile has a separate library. Use the trash icon to remove one preview or **Settings → Clear library** to delete the saved workspace. Export important ratings before clearing browser data. Original files stay untouched.

**Get AI critique** is optional. It sends a resized JPEG to Gemini 3.1 Flash Lite via OpenRouter using the key you enter for that batch. Provider charges apply. The browser saves successful reviews and discards the key. It skips reviewed images in subsequent batches.

## Keep full-resolution favorites

The [desktop app](packages/desktop/README.md) works directly with folders. It can copy favorite originals into a new folder, export ranked scores and automatically shortlist photos with **Triage**. It starts with fast, offline pixel estimates. For on-device critiques, choose **Local AI · Qwen** in the scoring or triage menu and click **Download Local AI**. No account, API key or terminal is required in the packaged app.

```sh
cd packages/desktop
npm ci
(cd sidecar && uv sync --frozen)
npm run build
npm start
```

For a self-contained macOS build see [local Apple Silicon packaging](packages/desktop/README.md#local-apple-silicon-package). Double-click `packages/release/Open Photo Scorer.alias` in Finder to launch a local build. The same folder contains a ZIP and the offline selection report. The browser's **Settings → Get desktop app** link checks GitHub for published installers.

## Work from the command line

Use [uv](https://docs.astral.sh/uv/) and Python 3.11. The bundled photos make a reproducible first run.

```sh
uv sync --frozen --dev
uv run --frozen photo-score run -i packages/webapp/public/samples -o scores.csv
uv run --frozen photo-score rescore -i packages/webapp/public/samples -o adjusted.csv -c configs/quick.yaml
```

Replace the sample path with a photo directory to scan recursively. JPEG, PNG, WebP, HEIC, HEIF and AVIF are recognized. Format support depends on your decoder. The CLI writes paths relative to that directory. Use a new output file or pass `--overwrite` to replace an old CSV.

To require a complete saved set, select the same backend as the original run. These commands read the files to identify them, then use previously saved ratings. Neither needs model weights or an API key. A missing rating leaves the output unchanged, even with `--overwrite`.

```sh
photo-score run -i ./photos -o ratings.csv -b local --saved-only
photo-score triage -i ./photos -o ./picks --backend local --criteria portfolio --top 30% --saved-only
```

For pixel estimates use `quick` in both commands. For saved direct OpenRouter ratings, use `run -b cloud --saved-only` with the original model and revision. Cloud **triage** uses a separate paid contact-sheet workflow and rejects `--saved-only`. Use `rescore` to export a partial cache with a chosen configuration.

The first run computes six attributes per unique image. SQLite stores them in `~/.photo_score/cache.db` by SHA256 hash, model and revision. Copy [quick.yaml](configs/quick.yaml) and add a section like the one below to favor technical quality, then pass the edited file to `rescore`. Rescoring only reads stored measurements and reports cache misses.

```yaml
category_weights:
  aesthetic: 0.35
  technical: 0.65
```

### View CLI results

Build the web app once after installing its dependencies. Use the same input directory you scored.

```sh
npm --prefix packages/webapp run build
uv run --frozen python serve_viewer.py -p packages/webapp/public/samples -c scores.csv
```

The viewer binds to loopback, opens a browser and honors saved scores until you adjust the slider. Favorites and changes in this view last until reload. Export to keep them. Use `--no-open` for a headless server, `--port 0` for a free port, or `--legacy` for the original human correction editor. The editor also works without a web build.

### Run a vision model locally

The desktop app and CLI share [Qwen3-VL 2B Instruct](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct) weights, scores and feedback. The model evaluates framing, subject and visual appeal, then writes a description, critique and editing tip. Pillow estimates sharpness, exposure and noise control. Allow 4.26 GB for model weights plus space for PyTorch and working memory. The client selects Apple MPS or CUDA when available. CPU inference can be slow. Try a small folder first.

On Apple Silicon, use macOS 14+ and native arm64 Python for the optional AI packages. If your existing CLI environment is Intel, run `export UV_PROJECT_ENVIRONMENT="$PWD/build/arm64-venv" UV_PYTHON=cpython-3.11-macos-aarch64-none` in a new shell at the repository root before these commands. The packaged Apple Silicon app manages its own interpreter. On Intel Macs, the locked packages support Curator on macOS 13+ and lack compatible Qwen wheels.

```sh
uv run --frozen --extra local photo-score hardware
uv run --frozen --extra local photo-score models download
uv run --frozen --extra local photo-score run -c configs/local.yaml -i ./photos -o local-reviews.csv
uv run --frozen photo-score rescore -c configs/local.yaml -i ./photos -o local-revised.csv
```

The first two steps need internet access to install the optional packages and weights. For subsequent offline runs keep the environment installed and use `uv run --offline --frozen --extra local`. The model reads a preview up to 768 pixels on the long side. Use `models list` to see downloaded weights and `models delete` to remove the current model. Cached scores survive deletion.

### Shortlist a folder

Choose **Create shortlist** on the welcome screen or **Triage** in the [desktop app](packages/desktop/README.md#triage-a-folder).

- After **Score All** finishes, **Library scores** follows the highest scores in your current grid, including the weight slider. Leave burst grouping and separate folder limits off to keep that order. Exact copies count once.
- For a short trip edit on macOS 15+, choose **Travel highlights · Apple Vision** and **Top 5%**. The first 5% favors different scenes and moments. Longer shortlists gradually give more weight to visual appeal, so additional takes can return. Open **similar frames** under a pick to compare nearby takes. The [travel edit evaluation](evals/selection/HIGHLIGHTS.md) separates variety from finding a photographer’s exact choices.
- **Apple Vision** alone sorts by the Mac's visual appeal scores. Both Mac modes run offline without a download.

The [current goal](docs/plans/keeper-recall.md) is to recover nine of ten independent AI selections on each new trip in at most 30 reviews per 100 photos. Open **Selection benchmarks → AI travel edits** to see how each method did. You can also [rerun the public comparisons](evals/selection/VISUAL.md#run-a-whole-test-set-in-photo-scorer) without making any picks. For a separate personal test, choose **Check my picks** in the top bar [before looking at suggestions](packages/desktop/README.md#check-a-shortlist-against-your-picks).

From the CLI, use separate input and output directories. On macOS 15+ with dependencies installed, run

```sh
uv run --frozen --offline photo-score triage -i ./photos -o ./highlights --top 5% --backend apple-highlights
uv run --frozen --offline photo-score triage -i ./photos -o ./shortlist --top 30% --backend apple
```

Apple Vision scores can vary by OS and CPU architecture. For the same results as the packaged Apple Silicon app, use an arm64 Python environment on the same macOS version. Check with `uv run --frozen python -c "import platform; print(platform.machine())"`.

If that prints `x86_64` on Apple Silicon, install a separate native CLI without replacing your existing environment. From the repository root, run

```sh
UV_PROJECT_ENVIRONMENT="$PWD/build/arm64-cli" UV_PYTHON=cpython-3.11-macos-aarch64-none \
  uv sync --frozen --no-dev
./build/arm64-cli/bin/photo-score triage --help
```

Use `./build/arm64-cli/bin/photo-score` in place of `uv run --frozen --offline photo-score` for the Quick and Apple Vision examples below. It shares the desktop app’s local cache and sealed keeper tests. For the travel models, add `--extra siglip` to the sync above. You can then use the same executable for the [Travel editor commands](#travel-editor) below. Setup may download Python and packages. Ranking runs offline.

For another offline option choose **Local AI · Curator → Download Curator**. Setup downloads about 310 MB of weights plus a CPU runtime. The model runs independently of Qwen. On supported Macs, **Apple Vision + Curator** (`--backend apple-curator`) combines their ranks within the folder, giving 75% weight to Vision. Install Curator once to use either option.

```sh
uv run --frozen --extra curator photo-score models download --curator
uv run --frozen --offline --extra curator photo-score triage \
  -i ./photos -o ./curator-picks --top 30% --backend curator
```

### Run the 15-trip test

The [test results](evals/selection/EDITOR.md#testing-the-current-app) separate agreement on a short edit from recall at the review limit. With **First AI edit** and **Scene coverage**, the first five photos per trip match **30/75** of the editor’s strongest choices. The first ten match **77/150** of the full edits. Reviewing 30 per trip finds **70/75** of the strongest choices and **126/150** overall. The goal requires at least nine of ten on each trip. Eight trips reach it.

The sample is separate from the app and the optional [travel models](#travel-editor). With the models installed, our [empty-cache run](evals/selection/COVERAGE.md#running-the-installed-sample) on an M4 Pro took 6 minutes 8 seconds for all 1,500 photos. Each subsequent edit took under five seconds to show results using saved measurements.

To install the sample from [verified public originals](evals/selection/COVERAGE.md), run the first command once. It copies 15 albums and their independent selections into `~/.photo_score/examples/travel-15`. It includes author credits, leaves existing folders intact and needs no ranking cache. Skip installation when the sample is already present.

```sh
uv run --offline --frozen python -m evals.selection.coverage_audit --install-sample
uv run --offline --frozen --extra siglip photo-score triage \
  -i "$HOME/.photo_score/examples/travel-15" --travel-edit all \
  --backend apple-scenes --top 30% --compare-edits -o ./travel-shortlist
```

With `--travel-edit all` the first edit sets the target. The same 450 review slots recover **126/150** of that edit, **131/150** of the second and **131/150** of the shuffled edit. All three chose 88 photographs in common. The app found 81 of them. That smaller group helps identify consistent misses. Every first-edit choice still counts toward the goal.

The optional `--compare-edits` flag prints relative filenames, app ranks and membership in the main comparison. It marks picks common to all three edits when using `all`. It also works with `--keepers` and `--check-blind`. Leave it out to omit the extra list. The shareable test summary excludes filenames.

Add `--compare-similar` to a triage command using `--backend apple`, `--backend apple-scenes` or `--backend apple-five` to list up to five pairs of possible repeats per shortlist. This also works without a reference. All selected files are still linked. No extra review slots are needed. Apple Vision measures scene similarity locally on the shortlisted photos the first time you request it. With `--saved-only`, the command stops before export if any needed measurements are missing.

Choose **First AI edit** or `--travel-edit primary` for the recorded test. **Second edit** (`same`) and **Shuffled edit** (`shuffled`) check how different edits of the same photographs affect recall. Use separate output folders. Rankings can be reused with **Use saved reviews** or `--saved-only` once all required measurements have been cached. Repeating the test checks the implementation. A new performance claim requires new trips and independent choices.

Use **Open test folder** or pass `-i` the folder that contains `Photos` and the selected answer folder (`AI picks`, `Second edit` or `Shuffled edit`). One batch holds up to 20 trips, each with 100 distinct photos and ten picks. Each trip has its own budget. Use a regular keeper folder for other collection sizes.

### Compare with an independent AI edit

In desktop 0.6.6 or later, choose **Check my picks → Browse → AI edit → Create sheets**. Save the new test folder outside the originals. Give a fresh assistant only the `sheets` folder, and ask it to follow `BRIEF.md`. These local previews omit filenames, metadata and scores. The photos can still identify people and places. Photo Scorer does not send them anywhere.

Paste the first answer into **Editor’s reply** and choose **Save and use reply**. Before scoring, select **Travel editor · Scene coverage**, turn grouping off and set **30%** to match the Scene coverage benchmark. The comparison uses the initial ranking. Opening extra photos cannot improve the reported recall.

New AI edits and travel test exports keep the strongest group in `.photo-score-strongest.json` inside the keeper folder. Copy the whole folder to retain it. This small file binds the group to the exact input and keeper sets. It contains photo hashes and no rankings from the app. Older folders without the file still show full-edit recall and equal-size overlap. File names never determine editorial preference.

The [CLI instructions](evals/selection/EDITOR.md#preparing-an-independent-edit-of-another-folder) use `photo-score blind prepare` and `photo-score blind seal`. The app and CLI can open each other’s tests. An independent edit requires a separate assistant to view all the previews once. Running ordinary triage needs neither an edit nor any owner ratings.

### Travel editor

**Five together** in 0.6.15 selects a set of five within Scene coverage’s opening pool. Choose **5 photos** for exactly five or **Top 5%** for a percentage. With grouping off, the 30% shortlist is unchanged. On [12 new trips](evals/selection/JOINT-OPENING.md#twelve-new-trips--21-december-2026), Five together found 30 of the 60 strongest picks in the first five. Scene coverage found 29. Both recovered 102/120 at 30%, and eight trips reached nine.

The [fixed comparison](evals/selection/EDITOR.md#testing-the-current-app) includes five rankings, three AI edits and review budgets from 5% to 100% in steps of five. These commands show the overall comparison, the 5% result on one trip, and the original source checks.

```sh
photo-score replay --travel-edit all
photo-score replay --top 5% --trip 87 --json
python3 -m evals.selection.frozen_inputs
uv run --offline --frozen python -m evals.selection.joint_audit
```

To run Five together on a previously analyzed folder, use `--saved-only`. It stops if any measurements are missing.

```sh
uv run --offline --frozen photo-score triage -i ./photos -o ./five --backend apple-five --top 5 --saved-only
```

In the app, **Use saved reviews** has the same guarantee. Five together uses the same local encoders as Scene coverage. The first run with older reviews needs additional scene details for folders with at least 20 pictures. **Start Triage** can save those details locally. It leaves existing scores intact.

Choose **Triage → Travel editor · SigLIP** on an Apple silicon Mac running macOS 15 or later. This experimental model learns from independent AI edits of public travel albums. It compares photographs across a collection and reduces repeats in the first few slots. In 0.6.2 a second pass uses the same cached features to weigh each frame against alternatives. **Travel editor · Curator** provides a smaller CPU alternative on Macs with Apple Vision. Both leave the grid scores alone. A fully scored folder still opens in Library scores mode.

Install [AestheticSigLIP](https://huggingface.co/somepago/AestheticSigLIP) once from Triage or the CLI. Setup downloads 1.72 GB of model weights and a separate runtime. Desktop and CLI share weights, cached analysis and ranking code. A second setup may still be needed for the runtime. Use native arm64 Python and keep extra grouping off for the benchmark.

**Travel editor · SigLIP + Qwen** adds [Qwen Vision](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B) as a second image encoder. The extra 1.78 GB download is independent of the Qwen model used for written critiques. In Triage, set up both models once, leave burst grouping off and choose **30%**. The app runs each pass locally. Both travel edits can reuse saved analysis even after you remove the models.

**Travel editor · Scene coverage** needs SigLIP, Qwen Vision and **Scene models**. The last download adds two image encoders (PE-Core and FGAesQ, 1.87 GB combined). For a new trip, install all three downloads. Reuse complete saved reviews after removal. With grouping off, this method keeps the first 15% from SigLIP + Qwen. It compares subjects and alternatives across the trip to choose the remaining frames. For a 5% shortlist the additional models give no benefit.

Version 0.6.5 reorders the first 15% of the combined edit using the existing saved analysis. It gives repeated scenes a larger penalty in the first 5%. With grouping off, 0.6.4 and 0.6.5 include exactly the same pictures from 15% up. If one model is already installed and the other has complete saved reviews, **Start Triage** fills any gaps with the installed model. Choose **Use saved reviews** or add `--saved-only` to an offline keeper ranking or `--backend local` to skip new model runs entirely. A missing review stops that request and leaves the saved work intact.

The [53-trip replay](evals/selection/VISUAL.md#results-across-three-edits-of-each-trip) compares the 0.6.3 ranking with three independent AI edits per trip. At 30% review, SigLIP + Qwen recovered 444, 428 and 419 of 530 selections. The offline gallery lets you switch editors and inspect the 27 photos the app missed that all three chose. Only 13 trips were new for that ranking.

To [rerun the 15 trips](evals/selection/COVERAGE.md#reproduce-this-trial), generate the batch with `--replay-folders build/recall-lab/editor/coverage-test` and open `START.html` inside that folder. The guide supplies input and keeper paths for **Check my picks**, per-trip results and a matching CLI command. No manual edit is needed. The [23 earlier trips](evals/selection/OPENING.md#reproduce-this-trial) have a separate guide.

```sh
uv run --frozen --extra siglip photo-score models download --siglip
uv run --frozen --offline --extra siglip photo-score triage \
  -i ./photos -o ./travel-picks --top 30% --backend apple-siglip
uv run --frozen --extra siglip photo-score models download --qwen-vision
uv run --frozen --offline --extra siglip photo-score triage \
  -i ./photos -o ./travel-combined --top 30% --backend apple-siglip-qwen
uv run --frozen --extra siglip photo-score models download --scene-models
uv run --frozen --offline --extra siglip photo-score triage \
  -i ./photos -o ./travel-scenes --top 30% --backend apple-scenes
uv run --frozen --offline --extra curator photo-score triage \
  -i ./photos -o ./travel-cpu --top 30% --backend apple-editor
```

### Measure a shortlist

Add `--keepers ./my-original-picks` to compare with unedited originals you previously picked, or `--check-blind` to use the completed desktop review of this exact collection. Both leave the ranking unchanged. Add `--group-similar` to see one high-rated representative per burst first. [Burst grouping](evals/bursts/GROUPING.md) also checks for changes of framing within 15 seconds when both photos have camera times. It can delay a preferred photo, so it stays optional. Compare [owner-rated albums](evals/selection/README.md) and [published photographer choices](evals/frames/README.md) before relying on a ranking. Keep your originals.

With grouping on, the keeper test also shows how many slots changed relative to the same ratings without grouping. Both lists use your actual cutoff. The CLI lists the keepers that entered or left and their old and new ranks. In the app, click **Gained** or **Lost** to inspect them one at a time. Opening another photo counts toward your review budget.

The CLI lists missed keepers by their position in the full ranking. Unscored originals appear last. The desktop also marks the matches, so you can see which of your keepers made the cut. In both places the position reflects the chosen burst setting. Even without a keeper test, the CLI prints the relative paths of any files it couldn’t score. In the app, choose **Inspect skipped photos** to check those files.

Scroll to the end of the desktop shortlist to continue reviewing in batches from the same ranking. You keep your selections. The app shows the effect on the review budget before opening the next batch. On the CLI, use a larger `--top` value and a new output directory to see a longer prefix from the cached scores.

The other offline choices use the library’s scoring criteria. For technical quality alone, use `--backend quick -c quality`. Qwen uses the same pixel measurements. If a critique is unreadable, a technical run can still measure the photo and will flag the missing critique. Qwen’s visual rankings require a complete review for that photo.

```sh
uv run --frozen photo-score triage -i ./photos -o ./keepers --top 20% -c portfolio
uv run --frozen photo-score triage -i ./photos -o ./weighted --top 5% --backend quick --aesthetic-weight 40
uv run --frozen --extra local photo-score triage -i ./photos -o ./ai-picks --top 12 --backend local -c standout
```

All offline methods use the same ranking functions as desktop **Triage**. The CLI defaults to `quick` for pixel estimates. `local` uses downloaded Qwen. With these two, choose `standout` for aesthetics (the CLI default), `quality` for technical measurements or `portfolio` for the combined rating. To match the grid, use `--aesthetic-weight` with the slider percentage. This selects Portfolio, assigns the remaining weight to technical quality and keeps the library's threshold penalties. Duplicate contents count once. The CLI creates symlinks in a dedicated output folder. See [triage evaluation](evals/triage/README.md) for the comparison with an AI editor.

After running one or more modes, choose **Compare saved rankings** in a keeper test, or use the following commands. The table counts exact matches at 5%, 10%, 20% and 30% of each collection. On desktop, **Review cutoff** starts at your actual shortlist size. Switch cutoffs or choose a reference to see which keepers each ranking gains and loses. The CLI uses the 30% limit unless you pass `--top`. Use `--against` with a name from the table. This uses complete saved scores, even after deleting a model. The desktop comparison follows the burst setting of the current run. To group frames in the CLI add `--group-similar`. Selecting a method on this test makes the results exploratory. Use a different shoot to measure how well it transfers.

On a first test, the desktop can run Quick estimates and Apple Vision alongside your chosen method. On the CLI, add `--include-builtins` to `compare` to fill any missing scores from these built-in methods. This works even before you've created a shortlist. Apple Vision runs only on supported Macs. No weights are downloaded and the answer key stays out of the scoring process.

To compare installed models in the same pass, check **Compare with Curator** or **Compare with Qwen** in the desktop test. The CLI equivalents are `--include-curator` and `--include-qwen`. Both are opt-in. The first Qwen pass can take hours. Each method reads existing scores first. Incomplete rankings stay out of the comparison table.

```sh
uv run --frozen --offline photo-score compare -i ./photos --check-blind
uv run --frozen --offline photo-score compare -i ./photos --check-blind --top 5% --against "Apple Vision"
uv run --frozen --offline photo-score compare -i ./photos --check-blind --top 5% --backend quick --aesthetic-weight 40
uv run --frozen --offline photo-score compare -i ./photos --check-blind --keeper-ranks
uv run --frozen --offline photo-score compare -i ./photos --keepers ./my-original-picks --include-builtins
uv run --frozen --offline --extra curator --extra local photo-score compare -i ./photos --check-blind --include-builtins --include-curator --include-qwen
uv run --frozen --offline photo-score compare -i ./photos --check-blind --group-similar --csv > comparison.csv
```

To compare the exact **Library scores** order, use the same `--backend quick` or `--backend local` and `--aesthetic-weight` as in triage. The library becomes the reference unless you specify `--against`. This requires complete cached reviews for that model. You can include this ranking in the fixed-budget export with `--csv`.

To investigate a miss, open a keeper in the desktop preview and choose **Compare ranks**. The CLI equivalent, `--keeper-ranks`, lists the relative path of each keeper and the position it received from each method, starting at rank 1. This is a private, local view.

At the 30% cutoff, the desktop and `photo-score compare` also show the number of distinct photos across all 30% lists, how many keepers they cover and how many every method missed. This larger set usually exceeds the budget. The desktop lets you inspect those shared misses one at a time without opening the whole set.

Use **Export comparison** or `--csv` to save just the counts and method names. The CSV has four fixed budgets. Each percentage rounds down, even when a small single shortlist has a one-photo minimum. A custom cutoff and reference only affect the interactive and text views. Each row includes two 0/1 flags. `group_similar` records the burst setting. `exploratory` flags a late or changed answer key on this device. These files contain no photos, paths, identifiers or individual decisions.

### Test several shoots together

If each folder is a separate shoot, turn on **Rank each folder separately** in offline triage. The desktop app previews each limit before scoring. One blind review or keeper folder covers the whole tree. Each directory gets its own ranking and review budget for the photos directly inside it, including photos at the top level. Keep the default single ranking when subfolders are just storage.

For example, after a blind review of the parent folder, run

```sh
uv run --frozen --offline photo-score triage -i ./shoots -o ./picks \
  --backend apple --top 30% --per-folder --check-blind --test-summary ./keeper-test.txt
uv run --frozen --offline photo-score compare -i ./shoots --check-blind --per-folder
uv run --frozen --offline photo-score compare -i ./shoots --check-blind \
  --folder 'Day 1' --csv > day-one.csv
```

Choose `--backend quick` on systems without Apple Vision. Use `--keepers ./my-original-picks` in place of `--check-blind` for a separate folder of unedited originals. Keep the same input root on each command. For CSV output, choose one relative directory with `--folder` or use `--folder .` for top-level photos. The export contains aggregate counts only.

Percentages round down in each folder, including to zero. A count such as `--top 5` gives each folder up to five slots. Unused slots stay in that folder. Each distinct photo counts once. Exact copies in different folders require resolving the overlap or using one ranking. A folder with no keepers is unmeasured. Use each individual result to judge the two thresholds.

Use **Save test summary** in the app or `--test-summary` on a CLI keeper test to save the actual result for one collection or every folder in the split. Choose a new `.txt` file outside the source, keeper and output folders on the CLI. The summary records the method, exact counts, limits, misses and unscored keepers without names or IDs. Both include extra photos already opened in this same desktop test, even across restarts. Only initial matches count as hits. The desktop checks preview loading. The CLI cannot measure viewing outside the app. The comparison CSV shows how other methods would have performed.

### Evaluate selection quality

For a reproducible test without personal labels, [use the saved AI choices](evals/selection/CONTENDERS.md#reproduce-this-comparison). The desktop report ships with the counts. You only need the photographs and model if you want to run the ranking again. The target is nine exact matches in the initial 30 on **each** new trip. The report keeps earlier trials and photographer studies separate.

Choose the primary method, grouping and number of review slots before you see any rankings. Start with **Check my picks** on desktop or `photo-score triage` with `--keepers` or `--check-blind`. The app and CLI remember the first test on this device. Changing the setup or the actual order marks the rerun exploratory. Running `photo-score compare` first also makes subsequent tests on that same set exploratory. The comparison CSV always describes projections across methods, so its flag covers the answer key alone.

Treat a shortlist as a first pass. Across 16 published shoots at the 30% budget, Apple Vision found 61 of 153 photographer picks, Apple Vision + Curator found 66 and Curator found 69. The blend did better on a different task, finding 92 of 143 five-star photos on seven owner-rated albums. **We have not reached 90% keeper recall.** Keep access to your originals. The [evaluation plan](docs/plans/keeper-recall.md) explains the evidence and the next personal test.

On [four additional shoots](evals/selection/REPORT.md#four-new-shoots), we froze all rankings before reading the submissions. With the same 299 review slots, Quick Standout found 15 of 38 picks and Qwen Standout found 19. An independent AI editor who saw all 1,002 photos found 27. No desktop ranking met the target on any of these shoots.

Choose **Selection benchmarks** on the desktop welcome screen to explore [published photographer choices](evals/selection/REPORT.md), owner ratings and burst preferences. After a keeper test, choose **Compare saved rankings → Explore results** for the same charts with your counts. Open **Your tests** to compare local CSV exports across several independent shoots.

The same report runs in any modern browser. Open `packages/release/Photo-Scorer-Selection-Eval.html` or rebuild it from the saved counts without running any models.

```sh
uv run --frozen --offline python -m evals.selection.report --out packages/release/Photo-Scorer-Selection-Eval.html
```

For a photo-by-photo comparison, open `packages/release/Photo-Scorer-Triage-Eval.html` if available. To rebuild the offline report from the saved ratings, run `uv run --frozen python -m evals.triage.report --out packages/release/Photo-Scorer-Triage-Eval.html`. The [evaluation instructions](evals/triage/README.md#reproduce-the-comparison) explain how to include public photo previews.

### Optional cloud review

A bare `run` and a weights-only config stay offline, including when a key is available. To send resized previews to OpenRouter, explicitly choose `--backend cloud` or a config naming a cloud model such as [default.yaml](configs/default.yaml). Put `OPENROUTER_API_KEY` in your shell or a private `.env` file. With the latter, run

```sh
uv run --frozen --env-file .env photo-score run --backend cloud -i ./photos -o reviews.csv
uv run --frozen photo-score rescore -c configs/default.yaml -i ./photos -o revised.csv
```

The usual cloud review requests the six attributes, description, critique and an edit suggestion together. Retries can increase request counts. If the key, model or service is unavailable, the batch stops with a nonzero exit code and saves completed reviews. Rerun with a fresh CSV path or `--overwrite` to reuse them. The model and prompt revision are recorded with the results. CLI exports may include EXIF capture dates and GPS coordinates. Check them before sharing.

| Workflow | Behavior |
| --- | --- |
| `run` with [quick.yaml](configs/quick.yaml) | CPU estimates via Pillow, also used in Electron |
| `run` with [default.yaml](configs/default.yaml) | Gemini 3.1 Flash Lite via OpenRouter |
| `calibrate` | Compares Qwen3 VL 235B and Gemini across seven requests per image. The `calibrate.py` entry point is retained. |
| `triage --backend cloud` | Sends labeled contact sheets to the vision models. Supports custom text with `--criteria`. Provider charges apply. |
| `benchmark` | Measures model responses on chosen tasks. Requires a key and incurs charges. |
| `run` with [local.yaml](configs/local.yaml) | Downloaded Qwen3-VL 2B. The separate `auto` backend can fall back to paid cloud inference. |

Use `uv run --frozen photo-score COMMAND --help` for flags. The default score combines aesthetics at 60% and technical quality at 40%. Within each group the three attributes carry weights of 40%, 35% and 25%. Very low sharpness and exposure reduce the result. A high `noise_level` means a cleaner image.

## Project guide

- [Web workspace](packages/webapp/README.md) includes the private studio, CSV viewer and optional account routes.
- [Desktop companion](packages/desktop/README.md) uses Electron and a local Python sidecar.
- [Hosted API](packages/api/README.md) uses FastAPI and Supabase. Hosted uploads store originals remotely.
- [Architecture](ARCHITECTURE.md) covers the cache and data flow. [Refresh log](docs/refresh.md) records assumptions, model choices, verification and limitations.

## Run checks

```sh
uv run --frozen pytest -q
uv run --frozen ruff check .
uv run --frozen ruff format --check .
node --test evals/selection/comparisons.test.mjs
npm --prefix packages/webapp run build
npm --prefix packages/webapp run lint
(cd packages/webapp && npx playwright install chromium --only-shell && npm test)
```

Browser tests use local fixtures and intercept the optional OpenRouter request. The CLI viewer and HEIC fixture tests need the root Python environment. Component READMEs list the remaining checks.

## License

MIT
