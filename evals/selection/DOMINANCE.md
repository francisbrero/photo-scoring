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

## Results

**Even a perfect choice among disagreements between the app and its two learned components would fall short.** With all positions open it could recover at most 2,527 of 2,840 choices (89.0%) in thirty slots per trip. It could reach nine on at most 102 of the first edits. The other 288 trips also fell short in aggregate with these three signals, at most 5,160 of 5,760 (89.6%).

The individual rating adds information that these comparisons often lack. Including it raised the ceiling from 2,527 to 2,647, yet nine was still out of reach on 14 of the 142 first edits. Even the widest comparison was short on **three first edits and five repeat edits**. Meeting both targets together would take up to 45 places on one trip. Each number is a separate best case using the answers. These are limits on the listed signals, not measured gains or a limit on the contents of the images.

All rows include app position. Fixed and open give total matches out of 2,840 with the first 15 reserved or with all 30 places open. The next three columns count trips out of 142 that can reach nine with all slots open. The last two show the open limits on the other 288 trips and their 5,760 choices.

| Additional signals | Fixed | Open | First | Repeat | Both | Other matches | Other both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| App only | 2,410 | 2,410 | 83 | 72 | 53 | 4,879 | 107 |
| Coverage score | 2,444 | 2,452 | 89 | 82 | 60 | 4,977 | 126 |
| Individual rating | 2,553 | 2,579 | 110 | 117 | 92 | 5,244 | 182 |
| Two components | 2,515 | 2,527 | 102 | 96 | 75 | 5,160 | 169 |
| Components and rating | 2,629 | 2,647 | 128 | 125 | 115 | 5,412 | 234 |
| Four visual estimates | 2,654 | 2,672 | 129 | 129 | 117 | 5,449 | 242 |
| Components, rating and visual estimates | 2,717 | 2,736 | 139 | 136 | 133 | 5,582 | 268 |
| All of the above plus nested estimates | 2,718 | 2,740 | 139 | 137 | 134 | 5,588 | 268 |

With all signals and all slots open, on three trips each edit could reach nine alone but no single admissible 30 could satisfy both. The four visual estimates are the learned projections from SigLIP, Qwen, PE-Core and FGAesQ. The individual rating is AestheticSigLIP. The two components are the production score plus and minus half the difference between the archived network and linear estimates.

### Checks

The [counting code](dominance.py) returns counts only. We [checked every valid permutation](../../tests/test_editor_dominance.py) in 60 small examples with varying ties, budgets and fixed openings. A separate program enumerated 169,115,648 subsets of the reference choices across 6,880 comparisons, agreeing on all 27,520 reported limits. The app-only rows exactly reproduced both the original numbers of matches and the individual ranks of the ninth choices. The local input and result manifest has SHA-256 `c731aec891d5a441b167407ad985d58069560d28fbf426f28882d47d1e435e75`.

## Replay the saved development scores

From the repository root, use the standard library for the regular comparison. Each trip has 100 photos, so `--top 5` means five photos per trip. The reference stays at ten. At that budget at most five of those ten can be recovered. The last command requires NumPy and reproduces the hindsight limits above.

```sh
python3 -S -m evals.selection.signal_replay
python3 -S -m evals.selection.signal_replay --top 5 --json
python3 -m evals.selection.signal_replay --limits
```

[The reader](signal_replay.py) checks the saved file before yielding any values. The unmodified [answer manifest](frozen.sha256) protects the separate source edits. Missing or changed inputs stop the replay. Restore the original records from Git and save new trials separately. The [tests](../../tests/test_editor_signal_replay.py) exercise a minimal copy of the comparison without the application, models or databases.

### File contents

[The score archive](signal-scores.jsonl.gz) contains only public development and training numbers. Each line in the gzip file is a JSON object with `trip`, `fold` and `values`. The 100 entries of each column follow file digest order. Entry zero refers to photo 1 in the edits. Except for `position`, larger scores rank first. Break ties in digest order. No photograph, filename, reference pick, model or private folder is included.

| Column | Meaning |
| --- | --- |
| `position` | Exact withheld Scene coverage order, from 1 to 100. |
| `coverage` | Learned estimate before the opening and repetition rules. |
| `linear`, `network` | The two component estimates defined above, centered on the exact coverage score. |
| `rating` | The individual AestheticSigLIP rating. |
| `siglip`, `qwen`, `pe`, `fgaesq` | Learned projections of each visual representation. |
| `five`, `ten`, `thirty` | Saved prior log odds for inclusion at each edit size. |

The archive is 4,343,173 bytes, with SHA-256 `b29f99c87f313396b26f9597f065b18cb956fe24c3ee278aabb5bd236ed89f75`. We verified all 516,000 entries and their sorted positions against the earlier local numerical records, plus results at 1, 5, 10, 30 and 100.

**Use these scores for replay and fixed comparisons.** Each learned prediction excludes the current trip’s region. An example in another region may come from a fit that included this trip. For fitting a second model, use [nested exclusions](NESTED.md#splits) that also withhold the evaluation region from every training example. The archive alone cannot supply those additional predictions. Amsterdam is for evaluation only. The 103 test trips stay entirely separate.

### Explore the difference in a browser

From the repository root, build a standalone comparison from the fixed scores. Open the resulting HTML file directly. Its 2,200 settings use only aggregate counts. No local server, model download, photo folder or saved editor profile is required.

```sh
python3 -S -m evals.selection.signal_report --out packages/release/Photo-Scorer-Saved-Scores.html
```

The [report](signal_report.py) compares Scene coverage with each individual score at budgets from one to 100. The overlap counts each photo once per trip. Recall compares the lists with both edits, counting each editor’s choice separately. A list of five can recover at most half of an editor's ten. The **Individual rating** here uses AestheticSigLIP. Score All in a personal library depends on the selected model.

| Review slots on each of 142 trips | Shared photos | Both found | Only Scene coverage | Only individual rating | Neither |
| --- | ---: | ---: | ---: | ---: | ---: |
| 5 | 127 / 710 | 168 | 731 | 172 | 1,769 |
| 10 | 322 / 1,420 | 345 | 1,074 | 216 | 1,205 |
| 30 | 1,841 / 4,260 | 1,138 | 1,272 | 129 | 301 |

The last four columns partition the same 2,840 reference choices. To isolate the selection rules, choose **Coverage score**. At 30 the two shortlists then share 3,947 of 4,260 photos. Scene coverage recovers 73 choices that the score alone misses and displaces 35, a net gain of 38.
