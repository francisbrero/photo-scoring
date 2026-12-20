# Does remembering a picture predict choosing it?

## Development plan · 20 December 2026

A technically clean photograph of an ordinary scene can outrank a smaller, more memorable moment. Test whether a model built for visual memory supplies any information beyond image quality and subject similarity. Remembering a photograph and choosing it for a travel story are different judgments.

1. Use [ViTMem 1.0.1](https://pypi.org/project/vitmem/1.0.1/) with the [checkpoint used by its authors](https://huggingface.co/brainpriority/vitmem/tree/8ceecc425c1a07aeaf872859cc2d1003d8e08035). Verify the file digest before reading weights. Match the reference resizing, crop, channel normalization and prediction with the specified timm model. Keep the experiment local. No checkpoint is distributed.
2. On the [430 development and training albums](ALTERNATIVES.md) record the score and visual summaries of the classification token, mean image patch and variation across patches. Use blocks 4, 8, 10, 12 and the final normalized representation. Do not select or exclude photos based on scores. Leave all test and private albums out.
3. Check how often the memorability score alone finds the original choices at five, ten and thirty. As a separate diagnostic add the within-album standardized score or log odds to the previous [five-photo alternative](ALTERNATIVES.md#what-the-alternative-model-measures) and to [Scene coverage](COVERAGE.md) after position fifteen with weights of 0.05, 0.125 and 0.25. Keep the same scene penalties.
4. Fit corrections from the visual summaries as in the [detail study](ALTERNATIVES.md). Exclude Amsterdam and each withheld region from training. Record the two references, passing counts and fold changes. The same [decision criteria](../../docs/plans/keeper-recall.md#what-remains-after-067) apply.
