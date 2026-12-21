# Which photograph would an editor cut?

## Plan before decoding preferences · 21 December 2026

A reviewer can object to seeing two similar pictures in five slots. To reduce repetition it also matters which one is removed. Use existing grades to ask whether the earlier frame in the app is the one the reviewers would keep. Check this separately against decisions made while looking at a whole trip.

### Inputs

Use the [released positions](ALTERNATIVES.md) and the two original edits on 142 development trips, including Amsterdam. Do not fit anything from the grades. The [pair review](STORIES.md) stores raw L, R and T answers with the smaller and larger frame numbers. The left photo is **not** necessarily the smaller number. Rebuild the first display order from the first SHA-256 byte of `story-test/v1/{trip}/{i}/{j}/side`, reversing the pair for a value below 128. For the additional pairs seen only in the [reference review](story-references.json), substitute `reference-test` for `story-test`. The second reviewer saw the opposite order. Check both procedures against the original display records before comparing decisions.

### Measurements

- Report the 1,420 pairs in the app’s opening and each original opening separately. For the app, split out the pairs both reviewers would avoid repeating and those both called near substitutes. Also report disagreements over the repetition grade. Pairs can occur in more than one opening. Count once per opening, with separate totals over all 3,788 unique judgments. The extra judgments include two alternative development methods. Leave training and test trips out.
- Where both reviewers would publish the same photograph, count how often it was higher in the app. Separately count individual non-tie decisions agreeing with that ordering. For each original edit, report whether it took both photos, neither photo, just the higher or just the lower from the app. If it took only one, check how often it agreed with the two reviewers when they agreed with one another. Do this for both five and ten. No preference can change the reference edit.
- For each original opening, check how often the existing app showed the preferred photograph alone, the other alone, both or neither by 30 slots, given agreement on which to keep. Describe these patterns without attributing differences to position alone. Reference editors chose a whole sequence. The pair graders had only two options.
- Preserve the fixed exact-frame budget. These comparisons diagnose how much a repetition rule could rely on the current order. An after-the-fact preference cannot improve the reported recall.

### Matched comparison

The first count gave the primary editor 54 higher-ranked choices out of 69 repeated pairs with one survivor. When both pair reviewers agreed, the primary editor kept their favorite 50 times out of 56. Those denominators are different. As a secondary check, count **on those same pairs** how often the app ranked the survivor higher. Separate cases where the pair reviewers and app agreed from the cases where they preferred opposite frames. Report this for each edit and budget. Never add those overlapping pairs to the recall total.
