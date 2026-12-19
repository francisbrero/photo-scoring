"""Private MLX implementation for one pinned AestheticSigLIP checkpoint."""

import math
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

import mlx.core as mx
import mlx.nn as nn
import numpy as np
from PIL import Image

Layer = Callable[[mx.array], mx.array]


def _patches(image: Image.Image) -> tuple[int, int, mx.array]:
    """Cover the full frame with at most 256 patches of 16 by 16 pixels."""
    aspect = image.height / image.width
    limit = min(256, int(math.sqrt(256 * max(aspect, 1 / aspect))) + 1)
    grids = ((h, min(256 // h, limit)) for h in range(1, limit + 1))

    def cost(grid: tuple[int, int]) -> float:
        h, w = grid
        return abs(math.log(h / w / aspect)) - 0.001 * h * w

    h, w = min(grids, key=cost)
    tile = image.resize((16 * w, 16 * h), Image.Resampling.BILINEAR)
    rgb = np.asarray(tile, np.float32) / 127.5 - 1
    patches = rgb.reshape(h, 16, w, 16, 3).transpose(0, 2, 1, 3, 4)
    return h, w, mx.array(patches.reshape(1, h * w, -1), dtype=mx.float16)


def _basis(target: int) -> np.ndarray:
    """Bilinear resampling weights for the 16 by 16 position grid."""
    width = 16 / target
    x = (np.arange(target)[:, None] + 0.5) * width - 0.5
    rows = np.maximum(0, 1 - np.abs(x - np.arange(16)[None, :]) / max(1, width))
    return (rows / rows.sum(axis=1, keepdims=True)).astype(np.float32)


def _attention(q: mx.array, k: mx.array, v: mx.array) -> mx.array:
    def heads(t: mx.array) -> mx.array:
        return t.reshape(1, -1, 16, 72).transpose(0, 2, 1, 3)

    out = mx.fast.scaled_dot_product_attention(
        heads(q), heads(k), heads(v), scale=72**-0.5
    )
    return out.transpose(0, 2, 1, 3).reshape(1, -1, 1152)


class _Weights:
    """Read only fixed-size, little-endian tensor buffers. No pickle loading."""

    def __init__(self, archive: ZipFile):
        self.archive = archive
        self.index = 0

    def get(self, *shape: int, half: bool = True) -> mx.array:
        data = self.archive.read(f"best/data/{self.index}")
        self.index += 1
        values = np.frombuffer(data, dtype="<f4").reshape(*shape)
        return mx.array(values.astype(np.float16) if half else values)

    def norm(self, size: int = 1152, eps: float = 1e-6) -> Layer:
        w, b = self.get(size, half=False), self.get(size, half=False)
        return lambda x: mx.fast.layer_norm(x.astype(mx.float32), w, b, eps).astype(
            mx.float16
        )

    def dense(self, out: int = 1152, inp: int = 1152) -> Layer:
        w, b = self.get(out, inp), self.get(out)
        return lambda x: mx.addmm(b, x, w.T)

    def mlp(self) -> Layer:
        expand, reduce = self.dense(4304), self.dense(1152, 4304)
        return lambda x: reduce(nn.gelu_approx(expand(x)))

    def block(self) -> Layer:
        before = self.norm()
        q, k, v, out = (self.dense() for _ in range(4))
        after, mlp = self.norm(), self.mlp()

        def run(x: mx.array) -> mx.array:
            t = before(x)
            x = x + out(_attention(q(t), k(t), v(t)))
            return x + mlp(after(x))

        return run


class Encoder:
    """Process a single image at a time with bounded GPU scratch space."""

    def __init__(self, path: Path):
        mx.set_cache_limit(96 * 2**20)
        mx.set_memory_limit(1570 * 2**20)
        with ZipFile(path) as archive:
            weights = _Weights(archive)
            self.centers = weights.get(11, half=False)
            self.patch = weights.dense(1152, 768)
            base = np.array(weights.get(16, 16, 1152, half=False))
            self.layers = [weights.block() for _ in range(27)]
            self.post = weights.norm()
            self.probe = weights.get(1, 1, 1152)
            self.pool_w = weights.get(3, 1152, 1152)
            self.pool_b = weights.get(3, 1152)
            self.dense = weights.dense()
            self.head_norm = weights.norm()
            self.head_mlp = weights.mlp()
            self.reg = weights.norm(3456, 1e-5)
            self.fc1 = weights.dense(768, 3456)
            self.fc2 = weights.dense(256, 768)
            self.fc3 = weights.dense(11, 256)

        @lru_cache(maxsize=32)
        def positions(h: int, w: int) -> mx.array:
            pos = np.einsum("iy,jx,yxc->ijc", _basis(h), _basis(w), base, optimize=True)
            return mx.array(pos.reshape(h * w, -1).astype(np.float16))

        self.positions = positions

    def _pool(self, x: mx.array) -> mx.array:
        def project(i: int, values: mx.array) -> mx.array:
            return mx.addmm(self.pool_b[i], values, self.pool_w[i].T)

        pooled = self.dense(
            _attention(project(0, self.probe), project(1, x), project(2, x))
        )
        return (pooled + self.head_mlp(self.head_norm(pooled)))[:, 0]

    def encode(self, image: Image.Image) -> tuple[float, bytes]:
        h, w, pixels = _patches(image)
        x = self.patch(pixels) + self.positions(h, w)
        middle = []
        for i, block in enumerate(self.layers):
            x = block(x)
            if i in (8, 17):
                middle.append(x.astype(mx.float32).mean(axis=1))
        hidden = self._pool(self.post(x)).astype(mx.float32)
        features = mx.concatenate([hidden, *middle], axis=-1)
        logits = self.fc3(self.fc2(nn.gelu(self.fc1(self.reg(features))))).astype(
            mx.float32
        )
        score = mx.softmax(logits, axis=-1) @ self.centers
        mx.eval(features, score)
        vectors = np.array(features).reshape(3, 1152)
        norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
        value = float(score.item())
        if (
            not math.isfinite(value)
            or not np.isfinite(norms).all()
            or (norms == 0).any()
        ):
            raise ValueError("Invalid SigLIP prediction.")
        return value, (vectors / norms).astype("<f4").tobytes()
