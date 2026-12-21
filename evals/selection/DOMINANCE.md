# Can we reach nine by combining saved rankings?

## Plan before looking at the answers · 21 December 2026

The [one-weight search](WEIGHT-RANGE.md) tested specific formulas. Here give a hypothetical selector far more freedom. For a chosen set of signals, if one photo beats another **strictly on every signal**, the better one must come first. Allow all other comparisons to go either way, even ties. This includes any weighted average with nonnegative weights and at least one positive weight. It also permits choices a weighted average could never make.

Give the selector both answer keys and allow a different rule for each trip. This is a hindsight limit. It must never provide an ordering for the app. No photos, models or new judgments are required. Use only the same [regional development predictions](ALTERNATIVES.md#how-to-check-a-candidate) as before. Report 142 trips and 288 additional training trips separately. Exclude all test trips and personal files.

### Signals

Start with the exact app positions, using earlier as better. Check those alone, then allow an additional comparison with one or more of the following.

- The pre-penalty coverage score, or the individual SigLIP rating.
- Both [components of the learned estimate](WEIGHT-RANGE.md#three-separate-questions-for-positions-1630), separately. Add the individual rating as a further comparison.
- Four learned visual estimates from the saved model inputs. Try these with the app positions alone and in combination with the two components and the individual rating.
- Add the [nested estimates](NESTED.md#splits) for five, ten and thirty to that last combination. All learned inputs use the appropriate excluded fold.

Run each calculation both with the app’s first 15 fixed and with all slots open. A fixed prefix always takes priority. Apply the rule to the remaining photographs.

### What the limit means

Including one pick requires all remaining frames strictly ahead of it on every signal. For any proposed subset of the answers, take the union of those requirements. A union that fits can always be extended to a full shortlist by taking remaining frames in app order. Count the two edits separately, so a frame on both earns two matches for one slot.

Report the largest total number of hits in 30 slots shared by the two edits, whether each edit could reach nine on its own and how many slots it would take to reach nine on both simultaneously. Verify small cases by enumeration and cross-check with a second implementation. Only a limit **below** a target rules out these combinations. Higher values do not demonstrate that a usable model exists.
