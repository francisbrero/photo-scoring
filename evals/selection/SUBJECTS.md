# Which subjects share the frame?

## Plan before reading the images · 21 December 2026

A photo of two birds touching beaks can resemble an uneventful portrait of one. A well-framed building can dominate the composition in one frame and be a background detail in another. Test whether distinguishing separate subjects, their layout and their setting helps an offline editor. The [regional study](DETAIL.md) used a regular grid, and the [depth study](DEPTH.md) divided the image by estimated distance. Both can put one subject in several regions or merge two.

### Local inputs

Use the [Mask2Former Swin Tiny COCO panoptic model](https://huggingface.co/facebook/mask2former-swin-tiny-coco-panoptic/tree/df6b1142ff50c3276559d9d78f35f6a579c75a77) using the installed [Transformers implementation](https://huggingface.co/docs/transformers/model_doc/mask2former) and only the pinned configuration and tensor data. The [model card](https://huggingface.co/facebook/mask2former-swin-tiny-coco-panoptic) lists the license as `other`. Keep this experiment local. Do not ship the weights, run the repository's code or infer identity. No training or inference service.

Use the 430 public albums from [Scene coverage](TRAIN-COVERAGE.md). Present one upright RGB picture at a time at 320 by 320 using bilinear resampling and the model's normalization. This retains the full image and is smaller than the configured 384-pixel square. The choice followed a resource check on random noise. Use no test collections, owner photos, album information, previous votes or scores at inference. The model was pretrained elsewhere and its own training data may overlap public images.

### Measurements

- Use the model's 100 proposed regions, independent mask sigmoids on the 80 by 80 grid and a softmax over 133 labels plus an empty prediction. The first 80 labels can distinguish objects and the rest describe the setting. Use the actual class probabilities including uncertainty. Weight a region by its nonempty probability and divide by the total soft mask weight at each location. Keep both the objects and the setting. A predicted region need not be a real object.
- Compare three basic representations. Use each class's largest probability, expected count and share of the frame. Use a separate four-by-four grid of area shares. Finally use the layout and interaction measurements below. Make a separate comparison using all three together.
- For objects, people, animals, sporting equipment, vehicles and setting, summarize the soft area map, including its center, spread, contact with the edges and concentration. Count likely instances separately from area. For object–object, people–people, animal–animal, person–animal, person–equipment and person–vehicle pairs, exclude self-matches and measure differences in size and position, overlap and minimum separation. Use the same rule with and without a small extension of each mask for measuring proximity. Use geometry in the image plane. These measurements cannot establish what someone was doing.
- Compare the final image feature map averaged over the frame, the mean pixel decoder vector, and separate pixel means with object or setting weights. Compare the normalized mean region representation at the final class prediction, weighting by the area of each object or the area of each part of the setting. Also test their difference. Preserve zero vectors for missing regions.
- Separately compare the measurements of class and of geometry with those of the nearest picture and the mean of the five nearest, using the same six image similarities as in the [caption study](CAPTIONS.md). Also try combining these two differences. This makes 14 inputs. No information about the editor is needed to compute any of them.

### Checks and decisions

Verify all tensors, the relative position indices and the model's predictions after changing unused final normalization weights. Check the image processor at 320 pixels. Check summaries against direct measurements and the same regions in a different order. Inspect the first twelve pictures from the [independent caption exercise](CAPTIONS.md#what-the-captions-describe) with their predicted masks, before ranking. Check that results match when processing those pictures again. Freeze measurements before fitting.

For each input apply the same [one-step correction](CONTACT.md#results--21-december-2026), with the five regional exclusions, Amsterdam kept out of fitting and the two separate decisions at five and thirty. Use the same three target combinations and weights of 0.06 and 0.16. Standardize scalar columns within each album. Normalize the semantic vectors in each frame. Center each group and scale to unit root mean square row length. Use the [same two reference edits and development criteria](ALTERNATIVES.md#how-to-check-a-candidate) on 142 albums, including the [recurring misses](PERSISTENT-MISSES.md). Report the remaining 288 training albums separately, with the corresponding fold left out. A change to the app requires a qualifying result and a separate trial on new collections.

## Checks on model inputs and regions

Verified the 190,052,872-byte checkpoint including 554 floating-point tensors and 12 fixed position tables. The current Swin backbone spells some parameter names differently and adds a final normalization to a discarded output. We checked the position indices against the current implementation and verified that changing this extra normalization had zero effect on the maps, query representations and logits. The first memory probe ran several input sizes back to back and hit a process memory check. Separate runs at 384 and 320 pixels took a median 0.777 and 0.517 seconds per image respectively on random inputs. The 320-pixel probe used 832 MiB at peak.

The preprocessor matched the installed reference exactly on all twelve examples. Running those photos again in reverse order produced identical predictions and summaries. A separate calculation that assigned all 133 label weights to each of the 6,400 cells before pooling agreed to within 0.00025 for every measurement after storage. We checked the distances, overlaps and region pairs directly, including empty masks, edge cases and permutation of the 100 proposed regions.

### Where region labels fail

In the first group the maps separated the three people at the table. They also assigned a second person to the microphone in frame 3 and a tie to a microphone in frame 4. In the next group they traced the four birds against water, branches and sky. In the last group the small animal in frame 10 did not win a single cell, and the butterfly in frame 12 became a bird. These are isolated inspection examples. A winning label alone is unreliable. The experiment retains all the probabilities behind it.

For the diagnostic display each cell uses the region with the largest product of mask probability and best nonempty class probability. For the actual soft measurements we instead multiply the mask by every class probability and normalize across all regions and classes at a cell. In the geometric comparisons only, require at least one mask cell above 0.5 and a probability above 0.05 of the relevant type. Measure mask overlap and box separation on the original masks and after extending them two cells each way. Count like-type pairs only once. If no pair remains, store zeros.
