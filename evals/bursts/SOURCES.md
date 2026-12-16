# FGAesthetics still-photo bursts

The [pinned public release](https://huggingface.co/datasets/yzc002/FGAesthetics/tree/5751fd40d5f6300b10a6d9770a52c2f83188f4ee) contains ranked variations of the same scene. [Chang et al.](https://gfx.cs.princeton.edu/pubs/Chang_2016_ATF/chang2016-triage-preprint.pdf#page=4) collected pairwise preferences from crowd reviewers. FGAesthetics reused these judgments after filtering the series for similarity. This tests agreement with a crowd on the best exposure. It cannot establish personal keeper recall.

The release has no explicit dataset license that we could verify. Keep the research inputs and references private. No permission for redistribution, training or commercial use is assumed.

## Preparation

Use the project environment and `bsdtar` with RAR5 support, included on macOS. Run from the checkout with a private destination outside it.

```sh
WORK="$(mktemp -d)"
uv run python -m evals.bursts.prepare "$WORK/dev" --split dev
uv run python -m evals.bursts.prepare "$WORK/test" --split test
```

The first run transfers about 163 MB for development and 422 MB for test. Allow 2 GB on disk for both. Rerun a command with `--offline` to verify the cached files. Only the flat `opaque/` folder goes to the scorer. Keep `private/` separate. It holds the original files, archive slices, labels and `reference.json`.

## Frozen selection

The two natural source blocks match [Table 6 and section 3.3](https://arxiv.org/html/2603.03907v1) by series, frame and comparison counts. Low IDs through 5953 match the 4,755 SPS still-photo series. The 150 LSVQ video series occupy a separate six-digit block. All chosen bursts have a complete set of pairwise comparisons and one strict ordinal ranking. [The official evaluator](https://github.com/yzc-ippl/FG-IAA/blob/7ca11ef980237ad2bba4cffd78c6512834681b8f/FGAesQ_Inference/evaluate_fgaesthetics.py#L220-L270) treats rank 1 as best and a probability above 0.5 as favoring the first image.

* **Test** uses every natural test series with at least three photos, totaling 117 triples, 32 groups of four and three groups of five. These 494 photos form 152 series with 573 comparisons.
* **Development** uses 46 triples, 13 groups of four and one group of five from natural training data. Among complete, strictly ranked SPS groups with consecutive frames and no split archive entries, take the lowest SHA-256 values of `photo-scoring:sps-dev:v1:{series:06d}` per length. These 195 photos form 60 series. The validation partition stays unused.

`ranges.json` records contiguous series entries from the [RAR5 quick-open indexes](https://www.rarlab.com/technote.htm), their byte sizes and SHA-256 checksums. Preparation verifies each slice before extracting to memory. It detects actual JPEG and PNG formats, removes ancillary metadata and checks upright orientation and identical decoded pixels. A photo ID hashes the resulting bytes. The collection ID hashes the sorted IDs joined by LF without a trailing newline. The splits share no series or identical photo IDs.
