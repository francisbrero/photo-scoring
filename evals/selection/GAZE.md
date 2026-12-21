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
