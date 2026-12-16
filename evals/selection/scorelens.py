"""Reproduce the six-domain ScoreLens experiment on public benchmark inputs."""

import argparse
import hashlib
import json
from collections.abc import Callable
from fractions import Fraction
from itertools import groupby
from pathlib import Path
from statistics import mean

from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from evals.shoots.projects import commitment
from photo_score.storage.cache import Cache
from photo_score.triage.comparison import saved_scores

from .public import answers, counts, inputs

SCREEN = ("shoots", "dev", "burst-dev", "frames")
REPEAT = ("landscapes", "assignments", "confirmation", "neighbors", "holdout", "bursts")
CONFIG = "ef7042329d662d6c3d7d737cb82988780a5f95af0d38888e71d39c16a00c18e8"
WEIGHTS = "7553ff6cc3e6cdf9191612734a6ce0b1040ed1e81617e787de633aaf9dda2ae8"
MODEL = "eval/scorelens"
DEVICES = ("mps", "cpu")
BLEND = "Apple Vision + Curator"


class Ratings(BaseModel):
    tad66k: float = Field(ge=1, le=10)
    ava: float = Field(ge=1, le=10)
    flickr: float = Field(ge=1, le=10)


def revision(device: str) -> str:
    """Keep CPU and Metal scores separate because close ratings can differ."""
    if device not in DEVICES:
        raise ValueError("Choose mps or cpu for this experiment.")
    return f"aesthetics-v1-{device}-{WEIGHTS}"


def _check_file(path: Path, expected: str) -> None:
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected six-domain checkpoint file {path.name}.")


def _encoder(spec: dict, tensors: dict):
    """Build the frozen vision encoder with the original float32 LoRA updates."""
    import torch
    from torch import nn
    from torch.nn.functional import linear
    from transformers.models.qwen3_vl.configuration_qwen3_vl import Qwen3VLVisionConfig
    from transformers.models.qwen3_vl.modeling_qwen3_vl import Qwen3VLVisionModel

    scale = spec["lora_alpha"] / spec["lora_rank"]

    class Adapted(nn.Module):
        def __init__(self, base: nn.Linear, a, b):
            super().__init__()
            self.base = base
            self.register_buffer("a", a)
            self.register_buffer("b", b)

        def forward(self, x):
            y = self.base(x)
            update = linear(linear(x.float(), self.a), self.b)
            return (y.float() + scale * update).to(y.dtype)

    state, pairs = {}, {}
    for key, tensor in tensors.items():
        name = key.removeprefix("backbone.base_model.model.")
        layer, marker, suffix = name.partition(".lora_")
        if marker:
            pairs.setdefault(layer, {})[suffix] = tensor
        else:
            state[name.replace(".base_layer.", ".")] = tensor

    config = Qwen3VLVisionConfig.from_dict(spec["vision_config"])
    config._attn_implementation = "sdpa"
    previous = torch.get_default_dtype()
    try:
        # Avoid allocating the whole tower at float32 before loading weights.
        torch.set_default_dtype(torch.bfloat16)
        encoder = Qwen3VLVisionModel(config).bfloat16()
    finally:
        torch.set_default_dtype(previous)
    encoder.load_state_dict(state, strict=True, assign=True)
    for name, pair in pairs.items():
        parent, leaf = name.rsplit(".", 1)
        layer = Adapted(
            encoder.get_submodule(name),
            pair["A.default.weight"],
            pair["B.default.weight"],
        )
        setattr(encoder.get_submodule(parent), leaf, layer)
    return encoder.requires_grad_(False).eval()


def load(checkpoint: Path, device: str = "mps") -> Callable[[Path], Ratings]:
    """Use only the two pinned data files. No downloads or checkpoint code."""
    config = checkpoint / "config.json"
    weights = checkpoint / "model.safetensors"
    _check_file(config, CONFIG)
    _check_file(weights, WEIGHTS)

    import torch
    from safetensors.torch import load_file
    from transformers import Qwen2VLImageProcessor

    if device == "mps" and not torch.backends.mps.is_available():
        raise ValueError(
            "Metal is unavailable. Use --device cpu for a separate CPU run."
        )
    spec = json.loads(config.read_bytes())
    if spec["domains"][:3] != list(Ratings.model_fields):
        raise ValueError("Unexpected rating domains.")
    tensors = load_file(weights)
    head = tensors.pop("score_head.weight").to(device)
    bias = tensors.pop("score_head.bias").to(device)
    offsets = tensors.pop("domain_embedding.weight")[:3].to(device)
    vision = _encoder(spec, tensors).to(device)
    processor = Qwen2VLImageProcessor(
        size={"shortest_edge": spec["min_pixels"], "longest_edge": spec["max_pixels"]},
        patch_size=16,
        temporal_patch_size=2,
        merge_size=2,
        image_mean=(0.5,) * 3,
        image_std=(0.5,) * 3,
    )
    centers = torch.linspace(1.0, 10.0, 51)

    @torch.inference_mode()
    def predict(path: Path) -> Ratings:
        if device == "mps":
            torch.mps.empty_cache()
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            batch = processor(images=[image], return_tensors="pt")
        # Score the same image in all three domains in one fixed-size batch.
        pixels = batch.pixel_values.repeat(3, 1).to(device)
        grid = batch.image_grid_thw.repeat(3, 1).to(device)
        shifts = offsets.repeat_interleave(len(batch.pixel_values), dim=0)

        def condition(_module, args):
            hidden, *other = args
            return ((hidden.float() + shifts).to(hidden.dtype), *other)

        hook = vision.blocks[0].register_forward_pre_hook(condition)
        try:
            tokens = vision(pixels, grid_thw=grid).pooler_output.float()
        finally:
            hook.remove()
        pooled = tokens.view(3, -1, head.shape[1]).mean(1)
        logits = torch.nn.functional.linear(pooled, head, bias).cpu()
        scores = (logits.float().softmax(-1) * centers).sum(-1)
        return Ratings(**dict(zip(Ratings.model_fields, scores.tolist(), strict=True)))

    return predict


def _percentiles(values: dict[str, float]) -> dict[str, Fraction]:
    result = {}
    for _, tied in groupby(sorted(values, key=values.get), values.get):
        group = list(tied)
        mid = Fraction(2 * len(result) + len(group), 2 * len(values))
        result.update(dict.fromkeys(group, mid))
    return result


def rankings(
    ratings: dict[str, Ratings], mac: dict[str, float], *, screen: bool
) -> dict[str, list[str]]:
    if len(ratings) < 2 or ratings.keys() != mac.keys():
        raise ValueError("Both methods must cover the entire collection.")
    domains = {
        label: _percentiles({k: getattr(r, label) for k, r in ratings.items()})
        for label in Ratings.model_fields
    }
    specialist = {k: mean(d[k] for d in domains.values()) for k in ratings}
    # Reconstruct the exact fraction behind the app's quarter-weighted
    # midranks. This avoids breaking ties with floating-point rounding.
    denominator = 8 * (len(mac) - 1)
    combined = {
        k: (score + Fraction(round(mac[k] * denominator / 100), denominator)) / 2
        for k, score in specialist.items()
    }
    scores = {"combined": combined, BLEND: mac}
    if screen:
        scores.update({"specialist": specialist, **domains})
    return {
        label: sorted(sorted(values), key=values.get, reverse=True)
        for label, values in scores.items()
    }


def run(
    root: Path,
    study: str,
    *,
    checkpoint: Path | None,
    freeze: bool,
    device: str = "mps",
) -> dict:
    if study not in SCREEN + REPEAT:
        raise ValueError("Choose a study from the specialist experiment.")
    version = revision(device)
    cases = inputs(root, study)
    cache = Cache(root / "eval.db")
    predict = None
    orders = {}
    for name, records in cases.items():
        stored = dict(saved_scores(records, cache))
        if BLEND not in stored:
            raise ValueError("Cache the Apple Vision and Curator measurements first.")
        ratings = {}
        for record in sorted(records, key=lambda x: x.image_id):
            record.require_current()
            key = record.image_id
            previous = cache.get_inference(key, MODEL, version)
            if previous is not None:
                ratings[key] = Ratings.model_validate(previous.raw_response)
                continue
            if checkpoint is None:
                raise ValueError(
                    "Incomplete ratings. Supply --checkpoint to score missing photos."
                )
            if predict is None:
                predict = load(checkpoint, device)
            rating = predict(record.file_path)
            record.require_current()
            cache.store_inference(key, MODEL, version, rating.model_dump())
            ratings[key] = rating
        orders[name] = rankings(ratings, stored[BLEND], screen=study in SCREEN)
        if study in SCREEN:
            orders[name]["Curator"] = sorted(
                sorted(stored["Curator"]), key=stored["Curator"].get, reverse=True
            )

    if freeze:
        return {name: commitment(methods) for name, methods in orders.items()}
    labels = answers(root, study)
    return {
        name: {
            method: counts(root, study, cases[name], labels[name], order)
            for method, order in methods.items()
        }
        for name, methods in orders.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--study", choices=SCREEN + REPEAT, required=True)
    parser.add_argument("--device", choices=DEVICES, default="mps")
    parser.add_argument(
        "--checkpoint", type=Path, help="Local six-domain ScoreLens directory."
    )
    parser.add_argument(
        "--freeze", action="store_true", help="Never open the answer key."
    )
    args = parser.parse_args()
    output = run(
        args.data,
        args.study,
        checkpoint=args.checkpoint,
        freeze=args.freeze,
        device=args.device,
    )
    print(json.dumps(output, indent=2, sort_keys=True))
