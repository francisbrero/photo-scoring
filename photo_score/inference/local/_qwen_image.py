"""Qwen3-VL-Embedding vision tower for the 288-pixel travel edit.

Only the final and layer-18 visual representations are needed. This runs
locally using MLX. No prompt, tokenizer or language model is loaded.
"""

import math
from functools import lru_cache, partial
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
import numpy as np
from PIL import Image


# Two spatial patches in each dimension form one visual token.
# A still frame occupies both temporal patches of a video input.
def patches(image: Image.Image) -> tuple[int, int, mx.array]:
    img = image.convert("RGB")
    img.thumbnail((288, 288), Image.Resampling.LANCZOS)
    h, w = img.height, img.width
    rows, cols = round(h / 32), round(w / 32)
    if rows * cols < 4:
        scale = 2 / math.sqrt(w * h)
        rows, cols = math.ceil(h * scale), math.ceil(w * scale)
    # Keep exceptionally thin frames bounded.
    rows, cols = min(18, rows), min(18, cols)
    resized = img.resize((cols * 32, rows * 32), Image.Resampling.BICUBIC)
    rgb = np.asarray(resized, dtype=np.float32) * np.float32(1 / 255)
    blocks = (
        (2 * rgb - 1)
        .reshape(rows, 2, 16, cols, 2, 16, 3)
        .transpose(0, 3, 1, 4, 6, 2, 5)
    )
    pairs = np.repeat(blocks.reshape(-1, 3, 1, 16, 16), 2, axis=2)
    return 2 * rows, 2 * cols, mx.array(pairs.reshape(-1, 1536), dtype=mx.float16)


def rotate(x: mx.array, cos: mx.array, sin: mx.array) -> mx.array:
    left, right = mx.split(x, 2, axis=-1)
    y = x * cos + mx.concatenate([-right, left], axis=-1) * sin
    return y.astype(x.dtype)


def tile_order(h: int, w: int) -> mx.array:
    return mx.array(
        np.arange(h * w)
        .reshape(h // 2, 2, w // 2, 2)
        .transpose(0, 2, 1, 3)
        .reshape(-1)
        .copy(),
        dtype=mx.int32,
    )


def unit(x: mx.array) -> mx.array:
    return x / mx.maximum(1e-8, mx.linalg.norm(x, axis=-1, keepdims=True))


class Tower:
    """Load a verified copy of the fixed 24-layer, 16-head vision model."""

    def __init__(self, src: Path) -> None:
        mx.set_memory_limit(1250 * 2**20)
        mx.set_cache_limit(64 * 2**20)
        data = mx.load(str(src))
        self.params = {
            k[13:]: v
            for k, v in data.items()
            if k.startswith("vision_tower.")
            and not k.startswith(
                (
                    "vision_tower.deepstack_merger_list.0",
                    "vision_tower.deepstack_merger_list.1",
                )
            )
        }
        # Do not evaluate the language layers or the two unused early merges.
        del data
        if (
            len(self.params) != 303
            or self.params.get("pos_embed.weight") is None
            or self.params["pos_embed.weight"].shape != (2304, 1024)
        ):
            raise ValueError("Unexpected Qwen image tower.")
        mx.eval(self.params)
        # A cached bound method would keep all the weights alive until a GC.
        self.position = lru_cache(28)(
            partial(self._grid, self.params["pos_embed.weight"])
        )

    @staticmethod
    def _grid(embed: mx.array, h: int, w: int) -> tuple[mx.array, mx.array, mx.array]:
        """Interpolate learned positions and generate 2D rotary embeddings."""
        ids = tile_order(h, w)
        y = mx.linspace(0, 47, h).reshape(-1, 1)
        x = mx.linspace(0, 47, w).reshape(1, -1)
        i, j = y.astype(mx.int32), x.astype(mx.int32)
        dy, dx = y - i.astype(mx.float32), x - j.astype(mx.float32)
        parts = []
        for a, b in [(0, 0), (0, 1), (1, 0), (1, 1)]:
            indices = (48 * mx.minimum(47, i + a) + mx.minimum(47, j + b)).reshape(-1)
            factor = ((dy if a else 1 - dy) * (dx if b else 1 - dx)).reshape(-1, 1)
            parts.append(embed[indices] * factor.astype(embed.dtype))
        pos = (parts[0] + parts[1] + parts[2] + parts[3])[ids]
        inverse = 1 / (10000.0 ** (mx.arange(16, dtype=mx.float32) / 16))
        freq = mx.outer(mx.arange(max(h, w), dtype=mx.float32), inverse)
        angle = mx.concatenate([freq[ids // w], freq[ids % w]], axis=-1)
        cs = mx.tile(mx.cos(angle)[:, None, :], (1, 1, 2))
        sn = mx.tile(mx.sin(angle)[:, None, :], (1, 1, 2))
        mx.eval(pos, cs, sn)
        return pos, cs, sn

    def _dense(self, name: str, x: mx.array) -> mx.array:
        p = self.params
        return mx.addmm(p[name + ".bias"], x, p[name + ".weight"].T)

    def _norm(self, name: str, x: mx.array) -> mx.array:
        p = self.params
        return mx.fast.layer_norm(x, p[name + ".weight"], p[name + ".bias"], 1e-6)

    def _merge(self, name: str, x: mx.array, group: bool) -> mx.array:
        x = self._norm(name + ".norm", x.reshape(-1, 4096) if group else x)
        x = self._dense(name + ".linear_fc1", x.reshape(-1, 4096))
        return self._dense(name + ".linear_fc2", nn.gelu(x)).astype(mx.float32)

    def features(self, img: Image.Image) -> mx.array:
        """Return the final mean, intermediate mean and final variation."""
        h, w, p = patches(img)
        pos, cos, sin = self.position(h, w)
        filters = (
            self.params["patch_embed.proj.weight"].moveaxis(-1, 1).reshape(1024, -1)
        )
        x = p @ filters.T + self.params["patch_embed.proj.bias"] + pos
        for i in range(24):
            name = f"blocks.{i}."
            a = self._norm(name + "norm1", x)
            z = self._dense(name + "attn.qkv", a).reshape(h * w, 3, 16, 64)
            q, k, v = map(lambda a: a.squeeze(1), mx.split(z, 3, axis=1))
            heads = [
                a.transpose(1, 0, 2)[None]
                for a in (rotate(q, cos, sin), rotate(k, cos, sin), v)
            ]
            mixed = mx.fast.scaled_dot_product_attention(*heads, scale=0.125)
            x = x + self._dense(
                name + "attn.proj", mixed[0].transpose(1, 0, 2).reshape(-1, 1024)
            )
            a = self._dense(name + "mlp.linear_fc1", self._norm(name + "norm2", x))
            x = x + self._dense(name + "mlp.linear_fc2", nn.gelu_approx(a))
            if i == 17:
                middle = self._merge("deepstack_merger_list.2", x, True)
        last = self._merge("merger", x, False)
        normalized = unit(last)
        centered = normalized - normalized.mean(0)
        variation = mx.sqrt((centered * centered).mean(0) + 1e-8)
        return unit(mx.stack([last.mean(0), middle.mean(0), variation]))

    def encode(self, img: Image.Image) -> np.ndarray:
        values = self.features(img)
        mx.eval(values)
        result = np.array(values)
        if result.shape != (3, 2048) or not np.isfinite(result).all():
            raise ValueError("Invalid visual features.")
        return result
