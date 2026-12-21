# Which photograph draws the eye on a contact sheet?

## Plan before viewing predictions · 21 December 2026

The [position experiment](DISPLAY.md) showed that a change in layout can change an AI edit. The [contact sheet experiment](CONTACT.md) used the same general image encoder to compare thumbnails. Here we will test a different question. Can a model trained to predict where people look tell us anything about a choice the app misses? This is a proxy. Looking at a photograph and deciding to include it in a story are different tasks.

### Two small predictors

Use the static branch of [UNISAL](https://github.com/rdroste/unisal/tree/7f8ca1a7ecb3dbc1bf7fca837cb6186a85ac27d9) with two sets of weights. Check the [SALICON weights](https://huggingface.co/pranikz/MediaAttention/tree/f430e7ef7d686e9a4b0bc48973945e1dd262ebe5) against the original published file. For a comparison closer to a grid of photographs, use the [version adapted to posters and interfaces](https://huggingface.co/pranikz/MediaAttention-Ads/tree/bb9977bf688783ba441f371a66c7a55bfb6f213a). The two predictors share their architecture. Neither has a role in the released app.

- Use the existing 430 training and development trips. Exclude private and test albums. Read only the original anonymous images in content order. Verify orientation and hashes. Use RGB on the app’s dark background with the original proportions and a small border. Omit the frame numbers. Keep the same picture area across the page layouts.
- **Alone.** One frame on a 320 × 320 canvas.
- **Four.** Two rows of two, each 160 × 160 pixels.
- **Twenty.** Four rows of five, each 80 × 80 pixels. Pad to the next multiple of 32 on the right and left equally, giving a 320 × 416 canvas. Exclude this padding from comparisons.
- **Rotation.** Give each photograph exactly one turn in each cell. Assign the photographs to equally sized groups by sorting fresh digests of the anonymous IDs for each grid size. Rotate each group to the next cell each round. Shuffle the photographs assigned to that cell between the pages using a fresh digest each round. Use no page, position, file order, review or reference as a predictor. Check all 100 pages of each size, including a permutation of the input order.
- **Sanity checks.** Compare an optimized CPU calculation with an independent direct evaluation of the layers, including the learned position maps, upsampling, smoothing and normalization. Check constant pictures, repeated images, page reversal, position balance and several training images. Use the same frozen weights in both calculations. Verify that every page has unit mass and every photograph gets the expected number of observations. If a smaller computation is necessary, specify the change before measuring the edits.

### What gets measured

Measure the fraction of page attention inside each cell and the share in the actual photograph. Compare log attention with the mean log attention across all pages at that cell. Compute the mean, standard deviation, minimum and maximum of each measurement over placements. Also measure the shape of attention within the cell. Keep a normalized 8 × 8 grid, entropy, concentration, center of mass, spread and fractions in the center and border. Compare these with the isolated view. Balance every location exactly, even if a center cell or corner always receives disproportionate attention.

Use two tests.

1. Does a simple sort on the average log share of attention put reference choices early? Check the two grid sizes, both models and the geometric mean across models. Break ties in content order. Use the shape of attention alone as a control, sorting on decreasing concentration (sum of squared fractions in the 8 × 8 grid). Report both edits. No tuning on this diagnostic.
2. Can the signal improve the existing ranking? Use the same five withheld regions and [logistic corrections](DEPTH.md) to the frozen album model. Compare isolated shape, relative attention in four and in twenty, grid shape in four and in twenty, and their changes from isolation, separately for both models. Check a combined attention measurement and combined shape measurements across the two models as well. Train only with other regions, excluding Amsterdam. Test the same three target combinations at 0.06 and 0.16 and the same [independent decisions](ALTERNATIVES.md#how-to-check-a-candidate) for the opening and the review budget. Report exact matches, passing edits, recurring misses and the other 288 trips. No change to a reference answer, budget or qualification criterion.

## Verification before scoring

Both sets of weights contained 835 arrays and 3,804,714 entries including normalization buffers. The first file was identical to the authors’ original pretrained checkpoint. The two sets differ in 198 arrays. The SHA-256 digests are `4a9157411f1741d588b15670d15295e998805648b8b6348599fe447298338481` and `121212b06a6870b780ee6f807fe32187d7e71f3334583a204071704fae934781`.

The static calculation uses the image branch, 16 learned location maps and the SALICON normalizations. We computed the original nearest-neighbor enlargement and 41 × 41 smoothing directly in PyTorch on the CPU. For the faster version, sum the filter coefficients that multiply the same source pixel for each of the 64 possible pixel positions within an enlarged block. This gives 64 filters of size 7 × 7 on the smaller map. Apply them before rearranging the outputs back into the full page. Use the same replicated edges. The fast CPU calculation also absorbs the fixed normalization into each convolution.

We checked the two models with three synthetic inputs and both canvas sizes. We then used four pages of each size from the first additional training trip. The maximum absolute difference in log density was below 0.000071 for synthetic inputs and 0.000064 for photographs. For real pages we independently summed the predicted densities over every thumbnail, letterbox and grid cell. The largest absolute difference in a share was below 0.0000013. Running those pages in reverse order gave identical outputs.

The [layout checks](gaze.py) cover 129,000 pages across the 430 trips. Every photograph appears exactly once in each possible location. Reversing the input order leaves all displays unchanged. Each photograph is fit into a 304 × 304 area within a 320 × 320 cell and resized together with the background for the smaller views. Measure the picture area from the scaled bounds rounded to pixels. Each placement records both the share of the unpadded page belonging to the cell and the fraction within that cell belonging to the photograph. The script renormalizes the page before computing shares.

For each model compare seven groups of measurements.

- The 64 attention fractions and eight summaries in isolation.
- The 24 relative attention measurements for four and twenty, separately. Use the logarithms of the cell share, fraction inside the photograph and their product, both directly and after subtracting their mean at each position. Summarize each of the six values with mean, standard deviation, minimum and maximum.
- Mean and standard deviation of the 72 shape measurements over placements, for four and twenty separately.
- For each size, changes in the means of the 72 measurements from isolation.

Standardize each measurement within the trip, center and scale each group to a mean squared row length of one. In two further comparisons concatenate the relative measurements across sizes and models, then separately all shape measurements including the changes. This gives 16 groups and 96 paired tests. Compare the direct sort of mean log cell share for each model and their average, with the control using the sum of squares in isolation. No individual review or sheet position enters either sort.
