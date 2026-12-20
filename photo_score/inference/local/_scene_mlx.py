"""MLX inference for the pinned PE-Core L/14 and FGAesQ visual encoders."""

from functools import lru_cache
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
import numpy as np
from PIL import Image

from photo_score.inference.local import _fgaesq


def _heads(x: mx.array, width: int = 64) -> mx.array:
    return x.reshape(1, -1, x.shape[-1] // width, width).transpose(0, 2, 1, 3)


def _attention(q: mx.array, k: mx.array, v: mx.array) -> mx.array:
    out = mx.fast.scaled_dot_product_attention(q, k, v, scale=q.shape[-1] ** -0.5)
    return out.transpose(0, 2, 1, 3).reshape(1, q.shape[2], -1)


def _rotary_grid() -> tuple[mx.array, mx.array]:
    """PE-Core uses one-based (x, y) coordinates and an unrotated class token."""
    y, x = np.indices((24, 24), dtype=np.float32)
    frequencies = 10000.0 ** (-np.arange(16, dtype=np.float32) / 16)
    angles = np.zeros((577, 32), dtype=np.float32)
    angles[1:, :16] = (x.reshape(-1, 1) + 1) * frequencies
    angles[1:, 16:] = (y.reshape(-1, 1) + 1) * frequencies
    return mx.array(np.cos(angles)), mx.array(np.sin(angles))


def _rotate(x: mx.array, cos: mx.array, sin: mx.array) -> mx.array:
    even = x[..., ::2].astype(mx.float32)
    odd = x[..., 1::2].astype(mx.float32)
    out = mx.stack([even * cos - odd * sin, even * sin + odd * cos], axis=-1)
    return out.reshape(x.shape).astype(x.dtype)


class _Transformer:
    """Both visual encoders use pre-norm residual blocks and 64-wide heads."""

    def __init__(self, weights: dict[str, mx.array], *, quick_gelu: bool):
        self.weights = weights
        self.quick_gelu = quick_gelu

    def norm(self, x: mx.array, name: str) -> mx.array:
        w = self.weights
        return mx.fast.layer_norm(x, w[name + ".weight"], w[name + ".bias"], 1e-5)

    def linear(self, x: mx.array, name: str) -> mx.array:
        w = self.weights
        return mx.addmm(w[name + ".bias"], x, w[name + ".weight"].T)

    def mlp(self, x: mx.array, prefix: str) -> mx.array:
        x = self.linear(x, prefix + "mlp.c_fc")
        x = x * mx.sigmoid(1.702 * x) if self.quick_gelu else nn.gelu(x)
        return self.linear(x, prefix + "mlp.c_proj")

    def transform(
        self, x: mx.array, depth: int, rotary: tuple[mx.array, mx.array] | None = None
    ) -> mx.array:
        x = self.norm(x, "ln_pre")
        for i in range(depth):
            prefix = f"transformer.resblocks.{i}."
            qkv = mx.addmm(
                self.weights[prefix + "attn.in_proj_bias"],
                self.norm(x, prefix + "ln_1"),
                self.weights[prefix + "attn.in_proj_weight"].T,
            )
            q, k, v = map(_heads, mx.split(qkv, 3, axis=-1))
            if rotary is not None:
                q, k = _rotate(q, *rotary), _rotate(k, *rotary)
            x = x + self.linear(_attention(q, k, v), prefix + "attn.out_proj")
            x = x + self.mlp(self.norm(x, prefix + "ln_2"), prefix)
        return x


class _Perception(_Transformer):
    def __init__(self, path: Path):
        weights = mx.load(str(path), format="safetensors")
        # Release each float32 source tensor as soon as its half copy is ready.
        for name in weights:
            value = weights[name].astype(mx.float16)
            if name == "conv1.weight":
                value = mx.contiguous(value.transpose(0, 2, 3, 1))
            mx.eval(value)
            weights[name] = value
        super().__init__(weights, quick_gelu=False)
        self.rotary = _rotary_grid()

    def _pool(self, x: mx.array) -> mx.array:
        """One learned query attends to every token through eight wider heads."""
        w = self.weights
        matrix = w["attn_pool.attn.in_proj_weight"]
        bias = w["attn_pool.attn.in_proj_bias"]
        query = mx.addmm(bias[:1024], w["attn_pool.probe"], matrix[:1024].T)
        kv = mx.addmm(bias[1024:], x, matrix[1024:].T)
        k, v = mx.split(kv, 2, axis=-1)
        pooled = _attention(_heads(query, 128), _heads(k, 128), _heads(v, 128))
        y = self.linear(pooled, "attn_pool.attn.out_proj")
        y = y + self.mlp(self.norm(y, "attn_pool.layernorm"), "attn_pool.")
        return (y[:, 0] @ w["proj"])[0]

    def features(self, image: Image.Image) -> mx.array:
        preview = image.resize((336, 336), Image.Resampling.BILINEAR).convert("RGB")
        pixels = np.asarray(preview, dtype=np.float32) / 127.5 - 1
        rgb = mx.array(pixels[None], dtype=mx.float16)
        patches = mx.conv2d(rgb, self.weights["conv1.weight"], stride=14)
        cls = self.weights["class_embedding"].reshape(1, 1, 1024)
        tokens = mx.concatenate([cls, patches.reshape(1, 576, 1024)], axis=1)
        x = self.transform(
            tokens + self.weights["positional_embedding"], 24, self.rotary
        )
        return self._pool(self.norm(x, "ln_post"))


class _Aesthetics(_Transformer):
    def __init__(self, path: Path):
        weights = {}
        for name, value in _fgaesq.weights(path):
            if name == "positional_embedding":
                base = value
            else:
                weights[name] = mx.array(value.astype(np.float16))
        super().__init__(weights, quick_gelu=True)

        @lru_cache(maxsize=16)
        def positions(h: int, w: int) -> mx.array:
            values = _fgaesq.positions(base, h, w)
            padded = np.pad(values, ((0, 512 - len(values)), (0, 0)))
            return mx.array(padded, dtype=mx.float16)

        self.positions = positions

    def features(self, image: Image.Image) -> mx.array:
        h, w, tiles = _fgaesq.patches(image)
        kernel = self.weights["conv1.weight"].reshape(768, -1)
        patches = mx.array(tiles, dtype=mx.float16) @ kernel.T
        # The learned padding tokens participate in attention, including on
        # unusually narrow frames. The first scale is the small-image branch.
        mask = self.weights["mask_token"][0]
        padding = mx.broadcast_to(mask, (511 - h * w, 768))
        seq = mx.concatenate([patches, padding]) + self.weights["scale_embedding"][0, 0]
        cls = self.weights["class_embedding"][None]
        tokens = mx.concatenate([cls, seq]) + self.positions(h, w)
        # Use the final class token before the post-norm and regression head.
        return self.transform(tokens[None], 12)[0, 0]


def _unit(values: mx.array) -> np.ndarray:
    vector = np.array(values.astype(mx.float32))
    norm = np.linalg.norm(vector)
    if not np.isfinite(norm) or norm == 0:
        raise ValueError("Invalid scene features.")
    return vector / norm


class Encoder:
    def __init__(self, perception: Path, aesthetics: Path):
        mx.set_cache_limit(64 * 2**20)
        mx.set_memory_limit(1250 * 2**20)
        self.perception = _Perception(perception)
        self.aesthetics = _Aesthetics(aesthetics)

    def encode(self, image: Image.Image) -> tuple[np.ndarray, np.ndarray]:
        return _unit(self.perception.features(image)), _unit(
            self.aesthetics.features(image)
        )
