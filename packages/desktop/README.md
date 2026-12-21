# PhotoScore desktop

Work directly with folders, review a shortlist and copy full-resolution originals. The renderer uses Electron and React. Its bundled Python sidecar shares the CLI's image hashing, scoring and SQLite cache.

With a [local Mac package](#local-apple-silicon-package), open `packages/release/Photo Scorer.app`. For a first pass, choose [Create shortlist](#triage-a-folder). For a test, choose [Check my picks](#check-a-shortlist-against-your-picks) **before** scoring. On macOS 15+ you can try Apple Vision at 30% with no model download. Keep the rest of the shoot. [Public tests](../../evals/selection/REPORT.md) show that every ranking can miss important frames.

To compare ratings with triage using only saved public counts, open `packages/release/Photo-Scorer-Saved-Scores.html`. The [standalone comparison](../../evals/selection/DOMINANCE.md#explore-the-difference-in-a-browser) can also be built from a clean checkout. It covers the development sets. The in-app twelve-trip replay covers a separate test.

## Changes in 0.6.17

Turn on **Saved only** in the top bar before opening a folder. The switch is off on first launch and the app remembers your choice. It covers the library and new triage jobs.

- The library shows the number of files with reused ratings for the current scoring mode. A renamed or copied file can reuse the same result. Moving the weight slider updates the order without a model call.
- With **Saved only** on, a partially scored view cannot be exported by accident. Choose **Scored only** under the filter to export the available rows. To fill gaps, turn the switch off and choose **Score All**. The number in parentheses counts the distinct missing photos in the current selection.
- In triage, choose **Use saved reviews**. A missing measurement stops the job. Paid contact-sheet modes and extra comparisons are disabled. **Replay 12 trips** always uses the built-in counts, even when the switch is off.

The CLI and desktop use the same local database. A complete Qwen or direct OpenRouter review can restore missing ratings after an interrupted save. When both programs request the same new review at the same time, one waits for the other. The file contents, model and revision must match. A changed file or a different model needs its own measurements. If the process stops before saving any response, there is nothing to recover locally.

## Changes in 0.6.16

Choose **Check my picks → Replay 12 trips** before loading any photos. **Selection benchmarks** on the welcome screen and in Settings opens on the same results. The [12 public trips](../../evals/selection/JOINT-OPENING.md#twelve-new-trips--21-december-2026) have five rankings, each judged against the same three AI edits. Select a trip, change the budget or compare the saved edits. The app reads only packaged counts. It needs no sample files, model downloads, photo library or credentials.

At 5%, look at both numbers. Five together recovered 37 of the 120 original picks. Of the 60 strongest picks, 30 appeared in the first five. At 30%, it found 102 of 120 and reached nine on eight of twelve trips. The primary edit sets the target. The two other edits each scored 100 of 120. Grouping was off in this comparison.

`photo-score replay --travel-edit all` prints the same results. Use `--trip 87` for one trip, `--top 5%` to change the budget, and `--json` to export counts. **Use saved reviews** still runs the ranking code on your own folder using its stored measurements.

## Changes in 0.6.15

Under **Triage mode** choose **Travel editor · Five together**. Use **5 photos** for an exact count or **Top 5%** for a fraction of the collection. With grouping off, this option selects five as a set and reorders the opening within Scene coverage's first 30 photos or 30%, whichever is smaller. It leaves the rest of the shortlist alone. In folders under 20 photos it uses the Scene coverage order. **Compare similar picks** also works in this mode.

**Use saved reviews** runs only when every required measurement is present. It never falls back to fresh analysis. Five together uses the same installed image models as Scene coverage. If an older cache lacks intermediate scene details, **Start Triage** can run the scene encoders locally once to collect them. It keeps existing measurements. Changing a review budget or reference does not require another model pass.

In the [twelve-trip test](../../evals/selection/JOINT-OPENING.md#twelve-new-trips--21-december-2026) the new edit recovered one more of the 60 strongest choices. Both methods recovered 102 of 120 in 30 slots. The 15-trip sample still opens in Scene coverage.

## Changes in 0.6.14

After triage with **Apple Vision** or **Travel editor · Scene coverage**, choose **Compare similar picks** above the grid. It appears when the current shortlist has at least two photos. For separate folder budgets, open the folder you want to check. The app shows up to five pairs. Click a photo to inspect the two originals. Toggle **Selected** under either photo to change what you favorite or copy. You can keep both.

Every pair comes from that folder’s original shortlist. No other photos are opened and no reviews are added. Your choices leave the ranking, test result and source files unchanged. Some pairs show different moments and some repeats can be missed. The [blind check](../../evals/selection/REPEATS.md) explains how the app chooses comparisons. **Show one per burst first** is a separate option that can change the ranking before triage.

Scene coverage reuses existing local measurements. Apple Vision can calculate missing scene details on the shortlisted photos when you ask to compare. If an Apple Vision run used **Use saved reviews** and those details are missing, run **Start Triage** and choose **Compare similar picks** again. The CLI equivalent is `--compare-similar`.

## Changes in 0.6.13

Open **Check my picks** and choose **All three AI edits** in the Travel test menu. Choose **Load sample trips** or open a test folder with `Photos`, `AI picks`, `Second edit` and `Shuffled edit`. The app checks each edit for ten matching photos per trip before ranking. Choose **Start Triage** or **Use saved reviews**.

The first edit determines whether a folder reached the goal. The other two counts show how the same shortlist performs against alternate choices. **Unanimous picks found** counts photos all three editors chose among their ten. Choose **Next trip with a missed unanimous pick** to inspect a shortfall. The app shows how many extra reviews it would cost to reveal just those misses. Extra reviews leave the original counts unchanged.

The CLI accepts `--travel-edit all` and the shareable summary includes counts for all three edits. The [sample walkthrough](../../README.md#run-the-15-trip-test) shows the command.

## Changes in 0.6.12

After **Check my picks**, choose **Compare edits** in the current folder's results. The app and reference rows follow the app's original ranking. In the [15-trip sample](../../README.md#run-the-15-trip-test), switch between **Top 5** and **Top 10**. Use **Differences only** to hide exact matches. Click any visible photo for a larger view.

The comparison works with your own keeper folder, too. Click one covered photo or choose **Reveal page** to view all covered photos on the current page. Each new photo you reveal beyond the shortlist adds one review, even when it appears in both rows. Opening it again costs nothing. Original hits stay fixed even if you reveal a missed photo, and the budget indicator shows whether the extra review put the folder above 30%. The CLI option `--compare-edits` prints the corresponding ranks and filenames.

## Changes in 0.6.11

The [15-trip test](../../README.md#run-the-15-trip-test) now shows **Top 5 overlap**, **Top 10 overlap** and **Strongest 5 in shortlist** for the selected trip and across all 15. For example, the first edit shares 30 of its 75 strongest picks with the app’s first five per trip. At 30 slots, 70 of those 75 make the shortlist. The goal still counts all ten choices on each trip.

New blind AI replies record which picks the editor marked strongest. The sizes adjust to your collection. The CLI and saved summary show the same comparisons. Older tests and ordinary folders without a designated strongest group keep the full-edit comparisons.

## Changes in 0.6.10

The folder results now show how many folders reached 90% recall within their own budget, followed by the overall number of exact matches. **Next folder below 90%** jumps to a shortfall. For example, 10/10 and 8/10 add up to 90%, but only one folder reached nine. Preview checks remain separate. The combined count is available when every folder has the same number of photos and the same positive number of keepers. Opening extras can put a folder over budget. It never gives credit for a missed keeper.

## Changes in 0.6.9

Use **Check my picks → Load sample trips** to test a ranker on the [optional 15-trip sample](../../README.md#run-the-15-trip-test). No personal photos or decisions are needed. **Open test folder** accepts a separate batch with a `Photos` folder and a folder of independent selections. The app checks every trip before ranking. An extra keeper on one trip cannot make up for a missing keeper on another.

Start with **First AI edit**. On a supported Mac the test selects **Travel editor · Scene coverage** when available, sets 30% per trip and turns off burst grouping. Check the mode before running. The app shows any required downloads separately. **Start Triage** runs the ranking, and **Use saved reviews** can repeat it with complete cached measurements. Both use the same test. **Selection benchmarks → Replay 91 trips** opens saved results and requires no models or photos.

## Changes in 0.6.8

Choose **Selection benchmarks → Replay 91 trips** or open the replay directly from **Travel editor · Scene coverage** in Triage. Compare three independent AI edits of 9,100 photographs without downloading any photos or models. Each edit uses the same four rankings. Change the budget or open one of the trips with the fewest matches. **Original picks** is the benchmark. The other edits show how much results can vary. The 0.6.7 ranking and default settings are unchanged.

## Changes in 0.6.7

**Travel editor · Scene coverage** is an optional offline ranking for larger shortlists. It keeps the first 15% from SigLIP + Qwen and compares subjects across the trip for the remaining places. **Selection benchmarks → AI travel edits** includes [15 new trips](../../evals/selection/COVERAGE.md#fresh-result--20-december-2026) and their exact matches. We kept the existing default.

## Changes in 0.6.6

**Check my picks → AI edit** prepares a test for a separate assistant. Compare a shortlist without labeling every frame yourself. Tests can move between desktop and [the CLI](../../evals/selection/EDITOR.md#preparing-an-independent-edit-of-another-folder). **Top N overlap** counts the editor’s choices among the first N suggestions where N is the number of keepers. The 30% recall test and 0.6.5 ranking stay unchanged.

## Changes in 0.6.5

- **Travel editor · SigLIP + Qwen** now reorders the first 15% of a folder with at least 14 photos. It favors different scenes in the first 5%. With grouping off, 0.6.4 and 0.6.5 show exactly the same set from 15% up. No new model download is needed.
- **Selection benchmarks → AI travel edits** opens on 23 new trips. Compare exact agreement at five and ten beside the recall curve for any review budget. Earlier tests remain available under **Collection**.

## Changes in 0.6.4

- The 0.6.3 ranking and test albums are unchanged. **Selection benchmarks → AI travel edits** now shows two short edits alongside the 30% result. The five-slot comparison uses each editor’s five strongest picks. The recall curve counts all ten reference picks at every budget.
- For **Travel editor · SigLIP + Qwen**, **Start Triage** also works with one installed model if the other has a saved analysis for every photo. The app checks this before starting the installed model. **Use saved reviews** skips all new analysis and extra comparisons. It needs complete saved results, including the Apple Vision scene features for travel edits. The same action is available for Qwen critiques and the other offline keeper rankings.
- Opening a keeper result keeps its original counts available if the scoring engine restarts while the result is open. The app can count extra views and save the test summary without ranking again. A receipt kept in the window contains IDs and counts. The engine can verify it only during that app session. It contains no paths, images or model features. Reloading the window after an engine restart or quitting the app requires a new run.
- When a primary or secondary pass fills in reviews for the open library, closing Triage refreshes those scores without changing the library mode. **Review scores** explicitly switches to the method that produced the reviews.

## Start from source

Use Node.js 22.12+, npm, uv and Python 3.11. From `packages/desktop` run

```sh
npm ci
(cd sidecar && uv sync --frozen)
npm run build
npm start
```

The renderer imports the scoring defaults from [shared/review.ts](../shared/review.ts) and one welcome image from the web app. Keep the monorepo together. You only need to install JavaScript dependencies in this package for desktop use.

On Apple silicon, an existing Intel sidecar environment can prevent Qwen setup and change Apple Vision scores. To use a separate native interpreter, run the following in `packages/desktop` before starting from source. Keep these variables in the same shell for `npm start` or `npm run dev`.

```sh
export UV_PROJECT_ENVIRONMENT="$PWD/sidecar/build/arm64-venv"
export UV_PYTHON=cpython-3.11-macos-aarch64-none
(cd sidecar && uv sync --frozen)
```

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

On Apple silicon, Qwen and Curator require macOS 14 or newer. The optional SigLIP travel editor uses the Apple GPU and requires macOS 15 or newer. On an Intel Mac, Curator requires macOS 13 or newer. Qwen needs native Apple silicon on Mac. Local estimates and complete saved reviews remain available without a new download.

1. Choose **Local AI · Qwen** above a folder or in **Triage**. You can also start in **Settings → Local AI**.
2. Click **Download Local AI**. The app installs its own Python runtime and libraries, then downloads and checks the 4.26 GB model. Allow about 6 GB of free space on Apple Silicon. You can close the dialog, cancel or resume setup. If you already downloaded the CLI model, use **Set up Local AI** to install just the runtime and verify the existing weights.
3. Wait for **Ready** and the detected device. Open a photo and click **Score photo**, or use **Score All**. The first review loads the model. The worker releases it after three idle minutes. CPU inference can be slow.
4. To remove the download, open **Settings**, use the bin icon next to **Local AI** and confirm. This removes the desktop runtime and the weights shared with the CLI. Photos, existing scores, critiques and favorites stay on disk.

If the installed interpreter cannot start, open **Settings** and choose **Repair** for the affected model. Repair rebuilds its private Python installation and reuses verified weights. It leaves other models and your saved choices alone.

The app remembers a local scoring mode across launches. Cloud reviews require an explicit choice. A failed local review never triggers a cloud request.

For each aesthetic attribute, Local AI averages the Qwen judgment and the pixel estimate. Technical attributes use the same local measurements in both modes. Model feedback can miss the photographer’s intent or invent details. Inspect a frame at full resolution before discarding it.

## Triage a folder

Choose **Create shortlist** on the welcome screen or **Triage** in the toolbar, then browse to a folder. Identical files count once. Offline triage starts with a 30% shortlist. Enter a different percentage or a count to change the review budget.

- **Library scores** is the initial choice when every photo in the open folder has a score. It uses the library’s active model and slider weights, including saved cloud reviews, without making requests or spending credits. Check the version next to the app name if your copy behaves differently. Partly scored folders use an independent ranking. Scores use one decimal place in the grid, detail view and shortlist. To reproduce **Highest** exactly, leave grouping and separate folder limits off. Triage uses all distinct photos in the folder, even when the grid has a filter. Equal scores use the same content-based tie break. If the folder or scores change, refresh the library before trying again.
- **Travel editor · SigLIP** learns from [blind AI travel edits](../../evals/selection/EDITOR.md). It uses the whole frame and compares scenes across the album. Click **Download SigLIP** for a one-time download of about 1.72 GB plus MLX. Start at **Top 30%** with burst grouping off. This experimental method needs no labels from you.
- **Travel editor · SigLIP + Qwen** adds the image encoder from [Qwen3-VL-Embedding](https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B). Set up **SigLIP** and **Qwen Vision** in Triage or Settings. The second download is about 1.78 GB plus its runtime. It is independent of Local AI for written critiques. Both downloads use the Apple GPU on Apple silicon with macOS 15 or later. Each has its own progress, retry and removal controls. A complete saved analysis works with **Use saved reviews** even after removal. Keep burst grouping off and use **30%** to reproduce the benchmark.
- **Travel editor · Scene coverage** uses **SigLIP**, **Qwen Vision** and **Scene models** on the same supported Macs. Scene models adds 1.87 GB for PE-Core and FGAesQ together. Use **Top 30%** with burst grouping off. For 5%, SigLIP + Qwen gives the same opening without the extra download.
- **Travel editor · Curator** uses the smaller Curator download with Apple Vision. All travel editors give an order without changing your library scores. **Review more** continues the same ranking.
- **Travel highlights · Apple Vision** is the initial regular Triage choice on macOS 15+ when using Local estimates without a complete scored library. Try **Top 5%**. It compares photographs on this Mac, favors people and places from different moments, and moves similar views down the list. Camera capture times help spread the picks across days. No model download or account is required. Each cutoff uses the same full order. After the first 5%, the influence of scene and time variety fades so strong alternate takes can return. Open **similar frames** below a pick to compare other takes, then check or uncheck the ones you want. Those extra views count toward a keeper test. [See the measured tradeoff](../../evals/selection/HIGHLIGHTS.md).
- **Apple Vision** sorts by the visual appeal rating built into macOS 15 and later. It works offline and leaves your library scores unchanged. OS and processor architecture can affect both Apple Vision modes.
- **Local AI · Curator** ranks whole photographs for visual appeal with CLIP ViT-L/14 and an aesthetic predictor. Choose **Download Curator** here or in **Settings**. The app installs its CPU runtime and verifies about 310 MB of weights. **Set up Curator** reuses CLI weights. You can cancel, resume or remove this model separately from Qwen. Once installed it runs offline, caches its predictions and leaves library scores unchanged.
- **Apple Vision + Curator** combines the two rankings in this folder. Vision contributes 75% and Curator contributes 25%. A high number means the photo ranked near the top of this particular folder. It tells you nothing about the probability that you would keep the frame.
- **Local estimates** and **Local AI · Qwen** reuse library reviews. **Standout** ranks visual impact. **Technical quality** uses the same focus, exposure and noise measurements with either, so Local estimates is faster. If Qwen returns a malformed critique, the app still measures those pixels for the technical ranking and reports the missing critique. The visual rankings still require a usable review. **Portfolio** applies the default 60/40 mix and penalties for severe technical problems. **Review scores** opens all reviewed photos, including those outside the shortlist.
- **Show one per burst first** puts the highest-rated frame from each group ahead of alternatives. Turn it on for variety. As well as close visual matches, version 0.5.6 can group reframed shots taken up to 15 seconds apart when both have a camera time and a similar color layout. It uses no extra model. A different expression or composition you prefer can move down the list. Click the **similar frames** link on a pick to see the other takes. In a keeper test, **Gained** and **Lost** show which exact keepers crossed the cutoff because of grouping. This uses the same ratings and shortlist length. A test whose original grouped order changed is exploratory.

If you select another method or enable grouping in a fully scored folder, the shortlist reports how many picks also appear among your highest library scores. **Show library ranks** adds the position and score from your grid to each card. With separate folder budgets, the comparison uses the current folder. It compares the initial shortlist, so unchecking photos or reviewing another batch leaves the overlap count unchanged.

To find a high-scoring photo that Triage left out, choose **Show library ranks → Inspect … outside the shortlist**. Use **←** and **→** to see those photos one at a time in grid score order. The preview shows the library score, both positions and the cutoff. If the app linked this photo to a similar pick, it also shows that pick’s position and filename. Press **Space** to include the photo in your selection. Viewing a new photo costs one review, even if you leave it unchecked. Reopening it is free. The original keeper result stays fixed.

Open a preview to inspect a larger image. Use **←** and **→** to move between frames and **Space** to change your selection. Use **Favorite picks** to save checked selections without copying files. This adds to existing favorites. The selection dialog is temporary. Cached scores and favorites persist across launches. If you have removed a downloaded model, **Use saved reviews** can reopen a fully scored folder without reinstalling.

A window reload waits for an in-progress scan, reconnects to an active job and restores an open shortlist's checked photos and review count. After a rename within the folder, the app verifies all photo contents before restoring the order and updating paths. It stops if a file has been replaced or the set of photos changed during the move. On macOS you can also reopen the window while scoring continues. Quitting the whole app ends the job. A scoring engine restart interrupts unfinished work. Start triage again to reuse completed local reviews. An already open result keeps its comparison table and checked photos through an engine restart. The table reflects the completed test. If the CLI adds reviews in the meantime, choose **New Triage** and run the test again to include them.

To keep reviewing, scroll to the end of an offline shortlist. **Review more** opens the next 10% of the folder in the same ranking. It stops at the 30% limit first if there is less room. Before you continue, the app shows the new total and warns if it would exceed the budget. It skips any frames already opened in comparisons, keeps your current selections and leaves new photos unchecked. This runs no model. The keeper test still reports the initial shortlist, with extra reviews counted separately.

For a keeper test, the app records each extra frame locally before showing it. Opening the same photo again is free. Repeating the same test in **New Triage**, after a restart or on the CLI includes that review cost. Checked selections are temporary. Previously opened scored frames remain available under **Beyond the shortlist** on a new run. If a local save fails, retry the action before continuing.

If an offline model skips a file, choose **Inspect skipped photos** to check it. A failed model response can leave a perfectly readable photo unscored. You can still check the file for copying or reveal the original in Finder. Opening this section counts each additional photo once toward the review budget.

Click any point in the large preview to inspect original detail, or press **Z** for the center. The app reads an upright crop from the original without resizing it. Use **←** and **→** to compare the same area in adjacent frames. Press **Z** or **Esc** to fit the full photo again. In a blind review, **K** and **P** return to the full view of the next frame. Zooming never adds a new photo to the review count.

The two paid modes send contact sheets via account credits or an OpenRouter key. They support one or two passes and a custom selection instruction. See [the local triage evaluation](../../evals/triage/README.md) for ratings, rankings and known limitations.

### Several shoots in one parent folder

In an offline mode, turn on **Rank each folder separately** under **Keep** when each folder represents a different shoot. Check the list of limits before starting. The app ranks photos directly inside each folder together, including a separate group for top-level photos. Each percentage rounds down independently. At 30%, a folder of 14 gets four slots, one of eight gets two and one of three gets zero. A count applies to every folder. Unused space stays in its own folder.

For a keeper test, choose the scope before ranking. Finish one blind review for the whole parent or choose one separate folder with all your original picks. Exact copies in one folder count once. If a photo appears in two folders, choose disjoint shoots or turn off separate ranking. Keep the default single ranking if folders are only for storage.

Choose a row in **Review by folder** to inspect that shortlist. Open every folder to check its previews. Each row tracks the original keeper matches and counts extra photos you open in that folder. Folders without keepers remain unmeasured. **Export comparison** saves one folder at a time. **Favorite picks** and **Copy to Folder** use checked photos across all folders. Changing the split after seeing rankings makes the new test exploratory.

### Check a shortlist against your picks

Open **Selection benchmarks → AI travel edits** for the [15 Scene coverage trips](../../evals/selection/COVERAGE.md#fresh-result--20-december-2026). **Scene coverage** recovered 126 of 150 independent AI choices in 30 of 100 reviews per trip. Eight trips reached nine. **SigLIP + Qwen** found 123 with six trips at nine. At ten slots both shared 77 of 150 with the editor. Switch **Ranking** for other methods and **Collection** for earlier studies. The counts ship with the app and require no model download.

The [automated benchmark](../../docs/plans/keeper-recall.md) compares the app with an independent AI editor. You can also measure agreement with your own choices. Run this optional check before looking at the app’s suggestions. Click **Check my picks** next to **Triage** in the top right, on the welcome screen or in your library. The test starts with the open folder. Use **Browse** to select a different collection. Choose how to supply the reference directly below the folder.

If you're already in **Triage**, choose an offline mode and expand **Check my picks**. At the top of an offline **Triage Complete** window that has no comparison yet, click **Check my picks** and then **Set up comparison**. This keeps the folder, mode and review size. Save any changed checkmarks with **Favorite picks** first. After seeing suggestions, new choices are exploratory. Use **Blind review** to reuse any picks you already sealed. The dedicated shortcut uses Apple Vision or Local estimates if the selected Qwen model is unavailable. It leaves the library's scoring preference unchanged. Ranking waits for your choices unless you close the test or click **Skip test**.

**To compare with an AI editor**, select **AI edit → Create sheets** and pick a destination outside the originals. Finder shows the brief beside the numbered previews. Give a separate assistant only the `sheets` folder and ask it to follow `BRIEF.md`. The app makes no upload. Only share the sheets with an editor trusted to see the photos. Paste the code and numbers from its first answer and click **Save and use reply**. This creates `edit/keepers` containing full original copies with metadata. The test stays separate from your own picks.

Use **AI edit → Open existing test** with the same originals and select the test folder or its `sheets` subfolder. You can paste a pending answer or reuse the verified copies. For the latest travel benchmark choose **Travel editor · Scene coverage**, **30%**, no burst grouping and one collection. You can choose a different offline method to test it separately.

**To compare with your own choices**, start at step 1 or 2. Both types of test continue at step 3.

1. If you have marked keepers before, **Choose keeper folder** and select a separate folder containing exact copies of those originals. Check the matched count before starting. Renames work, including a change of extension. Edited or re-exported photos will not match. If either set of photos changes before scoring, select the folder again to check the new count.
2. Otherwise, choose **Blind review**. Press **K** to keep, **P** to pass or **Backspace** to reconsider the previous frame. A draft saves on this computer so you can resume. At **Check your choices**, open any pick to change it or select **Include passed photos** to revisit the rest. Finish with **Seal choices**. These decisions are fixed for the exact set of photos. Adding or editing an image creates a new set. This full pass gives you an answer key for testing. It is separate from everyday shortlisting.
3. Keep the budget at **30%**. The test can also fill missing Quick estimates and Apple Vision ratings. This is checked by default. **Compare with Curator** and **Compare with Qwen critiques** are separate, optional checkboxes when those models are installed. Choose **Start Triage**. Each extra model runs locally after the main ranking and adds no photos to your shortlist. The first Qwen pass can take hours. The test never downloads models. Only methods that finish every photo enter the comparison.
4. The report counts exact matches and estimates how far down the ranking you would have to look to find 90% of your keepers. A **Matched** badge shows each keeper in the shortlist. Choose **See missed keepers** to see how far each miss was from the cutoff. The closest misses appear first, followed by any unscored photos. Opening more frames adds to the review count. Try another mode against the same choices. An answer key never trains or steers a ranking.
5. Choose **Compare saved rankings** to see how many keepers each method would find with 5%, 10%, 20% and 30% of the folder. The **Review cutoff** starts at the actual number of photos in your shortlist. Each fixed percentage rounds down. If your shortlist uses a different size, it gets its own column. The table uses complete cached reviews and the current burst setting. It shows the minimum number of photos needed to find 90% even if that exceeds the budget. Run another method on this folder to add its results. **Export comparison** saves a CSV with the aggregate counts and settings, omitting photos, filenames and IDs. Use the same method on a fresh collection to test whether it generalizes.

Before closing the result, choose **Save test summary**. The `keeper-test.txt` file records the method, grouping, exact hits, limits, extra photos opened so far, preview status and unscored keepers. It lists all folders in screen order without names, paths, photos or IDs. Save again if you open more photos. A summary with pending previews cannot confirm a passing result. **Export comparison** produces a separate CSV for exploring the alternatives.

If an extra model is taking too long, choose **Skip extra comparisons**. The app finishes the current photo, opens the main shortlist and saves completed reviews. Use **New Triage** and run the same test to finish the comparisons later.

With two or more rankings, choose a reference in the table. **Gained / lost** counts keepers another ranking found that the reference missed, and vice versa, at the selected cutoff. Two rankings can find the same number of keepers and have none in common. Choose a **+** or **−** count and use **←** and **→** to see those keepers one at a time. Your review count increases only for new photos you open. In the grid, **Matched** and **Missed** refer to your original shortlist at its original budget.

Select **30%** to see how many distinct photos you would have to see to cover every 30% list. Even this larger set can miss keepers. Choose **Inspect … missed by all** to see those photos one at a time, starting with the closest miss across the complete rankings. The app counts each newly opened photo and keeps your initial result fixed.

Open any matched or missed keeper and choose **Compare ranks**. The preview shows each complete method's rank for that photo. A check mark means that method would include it at the displayed cutoff. A preview opened through a gain or loss follows your chosen cutoff. A regular preview compares at 30%. Use the arrow keys to inspect another photo within the same group.

Choose **Explore results** beside **Export comparison** to see how changing the ranking or review budget affects your keeper count. The [offline report](../../evals/selection/REPORT.md) opens at your selected preset. For custom counts it opens at 30%. Try other budgets from 5% to 100% without viewing extra photos. The curve shows what the ranking would find. Your actual shortlist appears above the chart with its preview status and any extra photos opened. Only summary counts, preview status, ranking names and settings are passed to the report. Close it to return to the same shortlist.

To explore published examples before starting, choose **Selection benchmarks** on the welcome screen or in **Settings**. Use **New shoots** to compare the rankings that were frozen before checking all 38 submissions across four additional photographers. In **Your tests**, you can combine several exports. Use one CSV per independent shoot and keep the same burst setting. Imported results stay in the open report until you clear them or close it.

After sealing, **Copy my keepers** saves every original you chose in the blind review, including any the app misses. You can do this before running a model or from the test results. Choose a separate empty destination if you want to use those originals as a keeper folder later. **Copy to Folder** in the footer saves the checked photos from the current shortlist and any alternatives you selected.

The app and CLI remember the first answer key for a collection. They also check for previously ranked photos, even in a different folder. Opening a folder with no scores leaves it eligible. Once you see scores or a shortlist, a new test that reuses any of those photos is marked **Exploratory comparison**. This includes cached library scores, CLI score exports and renamed copies. Changing your picks also makes the comparison exploratory. You can still review, compare and export as usual.

Choose your setup before seeing results. A rerun with a different primary ranking, burst setting, number of review slots or actual order is exploratory. The same applies if you use the CLI to compare rankings first and then choose a winner. Rerunning the original setup with the same order is fine, including after a preview failed or to fill in additional comparison scores. Exported comparisons are projections across methods, so their exploratory flag covers the answer key alone.

The check uses local content hashes. It cannot detect earlier suggestions in other apps, on another computer, in older releases or on edited copies. For an independent test, choose keepers on a fresh collection before looking at scores. A qualifying result also requires working previews. Opening all photos leaves the budgeted shortlist.

The [owner-rated album benchmark](../../evals/selection/README.md) tests other photographers’ preferences. The [contact sheet test](../../evals/frames/README.md) measures exact frame choices in closely related series. No method has established 90% recall for your own photos. Keep checking originals before discarding anything.

## Storage

The sidecar stores cached scores, visual features, sealed choices and settings in `~/.photo_score`. The keeper test also stores a digest for each extra photo in that test, without paths or viewing times. Saved desktop credentials are local files in that directory. Keep it private. The Electron profile stores recent folders, weights, blind review drafts and favorites by content hash. Identical images share favorites across folders. The browser workspace is separate.

Electron launches the sidecar on a dynamic loopback port and restricts API calls to its own window with a per-launch token. The health endpoint is public on loopback. A manually started server without a session token has no equivalent protection.

## Development and checks

```sh
npm run typecheck
npm run lint
npm run build
npm run test:e2e
(cd sidecar && uv sync --frozen --extra dev && PYTHONPATH=../../.. .venv/bin/python -m pytest -q)
```

The Electron tests use isolated profiles, the ten bundled samples and temporary folders. Test windows stay hidden by default. To watch a test, set `PHOTO_SCORE_TEST_HIDDEN=0` for that invocation. For live editing run `npm run dev` and then `NODE_ENV=development npm start` in another terminal. Vite serves the renderer on port 5174.

**Apple Vision memory check in 0.5.7.** The app releases the image request handler while the current photo’s autorelease pool is still active. The [regression test](../../tests/test_apple_vision.py) checks this on success and failure. On an arm64 Mac with macOS 26.7.3, the same 96 photos from the [Davis street project](../../evals/selection/HISTORY.md) produced byte-identical scores and scene results. The Python process ended the loop at 204 MiB resident, down from 636 MiB. Processing all 201 photos four times in the same process peaked at 207 MiB. These measurements cover aesthetic scoring and scene analysis and exclude the Electron window. Existing scores and saved tests remain compatible.

Some cameras write multi-picture JPEGs (MPO) with a `.JPG` extension. Preview cards now request a smaller decode for both formats. The [preview tests](sidecar/tests/test_scoring.py) check orientation, the first frame and original resolution for detail crops. In a separate end-to-end check we ran Travel highlights at 5% on 168 such 24-megapixel files with fresh profiles. With all eight thumbnails visible, the highest sampled resident memory of the sidecar fell from 816 MiB in 0.5.6 to 272 and 263 MiB in two 0.5.7 runs. These figures exclude Electron and the operating system’s file cache. The eight picks and their order matched. A center crop of each contained exactly the same pixels as a full decode. Full-resolution zoom and optional burst analysis can still use more memory.

To exercise the real optional install, resume, scoring, triage and restart in a temporary profile, run `PHOTO_SCORE_TEST_PACKAGED=1 PHOTO_SCORE_TEST_LOCAL_AI=1 npm run test:e2e -- e2e/local-ai.spec.ts`. This downloads several GB. Set `PHOTO_SCORE_TEST_QWEN_DIR` to an existing Qwen model directory to test setup from a private copy of CLI weights instead.

For Curator, run `PHOTO_SCORE_TEST_PACKAGED=1 PHOTO_SCORE_TEST_CURATOR=1 npm run test:e2e -- e2e/curator.spec.ts`. To exercise reuse of a private copy, point `PHOTO_SCORE_TEST_CURATOR_DIR` at an existing `curator-v1` weights directory.

## Local Apple Silicon package

Run these commands after `npm ci` on an Apple Silicon Mac with native arm64 Node, uv and the Xcode command line tools. The script builds the renderer, uses a separate arm64 Python 3.11 environment for the sidecar, verifies both architectures and signs the app locally. It honors explicit `UV_PROJECT_ENVIRONMENT` and `UV_PYTHON` overrides.

```sh
npm run pack:mac:local
PHOTO_SCORE_TEST_PACKAGED=1 npm run test:e2e
```

The output is `release/mac-arm64/Photo Scorer.app`. In Finder, double-click `packages/release/Open Photo Scorer.alias` to launch it. Use this alias for local file links. A macOS app bundle is a directory, so a link to `Photo Scorer.app` can give a “path is not a file” error. From the repository root you can also run `open "packages/release/Photo Scorer.app"`.

The alias points to this build on this Mac. To copy the app elsewhere, use `packages/release/Photo-Scorer-mac-arm64.zip`. The archive excludes weights and PyTorch. The same folder contains the offline report `Photo-Scorer-Selection-Eval.html`. Ad hoc signing is suitable for local testing. Distribution needs a separate signing and notarization process. Verify each target OS before shipping.
