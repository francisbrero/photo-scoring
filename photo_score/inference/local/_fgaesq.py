"""FGAesQ visual weights and positional grids for the 352-pixel preview."""

import math
from collections.abc import Iterator
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image


def _tensor(archive: ZipFile, index: int, *shape: int) -> np.ndarray:
    info = archive.getinfo(f"archive/data/{index}")
    if info.file_size != math.prod(shape) * 4:
        raise ValueError("Unexpected FGAesQ tensor size.")
    return np.frombuffer(archive.read(info), dtype="<f4").reshape(shape)


def projection(path: Path) -> dict[str, np.ndarray]:
    """Read the visual projection only for the optional intermediate features."""
    with ZipFile(path) as archive:
        return {
            "ln_post.weight": _tensor(archive, 155, 768),
            "ln_post.bias": _tensor(archive, 156, 768),
            "proj": _tensor(archive, 0, 768, 512),
        }


def weights(path: Path) -> Iterator[tuple[str, np.ndarray]]:
    """Read only the fixed raw float buffers from the verified PyTorch ZIP.

    The storage numbers are specific to the pinned release. The pickle, text
    encoder and prediction head are never read.
    """
    with ZipFile(path) as archive:
        yield "scale_embedding", _tensor(archive, 1, 1, 2, 768)
        yield "mask_token", _tensor(archive, 2, 1, 1, 768)
        yield "class_embedding", _tensor(archive, 6, 768)
        yield "positional_embedding", _tensor(archive, 7, 197, 768)
        yield "conv1.weight", _tensor(archive, 8, 768, 3, 16, 16)
        yield "ln_pre.weight", _tensor(archive, 9, 768)
        yield "ln_pre.bias", _tensor(archive, 10, 768)
        block = (
            ("attn.in_proj_weight", (2304, 768)),
            ("attn.in_proj_bias", (2304,)),
            ("attn.out_proj.weight", (768, 768)),
            ("attn.out_proj.bias", (768,)),
            ("ln_1.weight", (768,)),
            ("ln_1.bias", (768,)),
            ("mlp.c_fc.weight", (3072, 768)),
            ("mlp.c_fc.bias", (3072,)),
            ("mlp.c_proj.weight", (768, 3072)),
            ("mlp.c_proj.bias", (768,)),
            ("ln_2.weight", (768,)),
            ("ln_2.bias", (768,)),
        )
        for i in range(12):
            for index, (name, shape) in enumerate(block, start=11 + i * len(block)):
                yield (
                    f"transformer.resblocks.{i}.{name}",
                    _tensor(archive, index, *shape),
                )


def _fma(a: np.ndarray, b: np.ndarray | float, c: np.ndarray | float) -> np.ndarray:
    """Match the reference kernel's single float32 rounding per multiply-add."""
    return (a.astype(np.float64) * b + c).astype(np.float32)


def _resize(grid: np.ndarray, size: int, axis: int) -> np.ndarray:
    """Bicubic interpolation with clamped edges and FGAesQ's scale correction."""
    values = np.moveaxis(grid, axis, 0)
    centers = np.arange(size, dtype=np.float32) + 0.5
    source = _fma(centers, np.float32(14 / (size + 0.1)), -0.5)
    left = np.floor(source)
    t = source - left

    # Cubic convolution with coefficient -0.75 and align_corners=False.
    def inner(x: np.ndarray) -> np.ndarray:
        return _fma(_fma(x, 1.25, -2.25) * x, x, 1)

    def outer(x: np.ndarray) -> np.ndarray:
        return _fma(_fma(_fma(x, -0.75, 3.75), x, -6), x, 3)

    coefficients = (outer(1 + t), inner(t), inner(1 - t), outer(2 - t))
    start = left.astype(int)
    result = np.zeros((size, *values.shape[1:]), dtype=np.float32)
    for offset, weight in enumerate(coefficients, start=-1):
        indices = np.clip(start + offset, 0, 13)
        result = _fma(weight[:, None, None], values[indices], result)
    return np.moveaxis(result, 0, axis)


def positions(base: np.ndarray, h: int, w: int) -> np.ndarray:
    """Keep the class position fixed and interpolate the 14 × 14 patch grid."""
    grid = base[1:].reshape(14, 14, 768)
    resized = _resize(_resize(grid, w, axis=1), h, axis=0)
    return np.concatenate([base[:1], resized.reshape(h * w, 768)])


def patches(image: Image.Image) -> tuple[int, int, np.ndarray]:
    preview = image.convert("RGB")
    longest = max(preview.size)
    if longest < 352:
        size = tuple(max(1, round(n * 352 / longest)) for n in preview.size)
        preview = preview.resize(size, Image.Resampling.LANCZOS)
    else:
        preview.thumbnail((352, 352), Image.Resampling.LANCZOS)
    rgb = np.asarray(preview, dtype=np.float32) / 255
    mean = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
    std = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
    padded = np.pad(
        (rgb - mean) / std,
        ((0, -preview.height % 16), (0, -preview.width % 16), (0, 0)),
    )
    h, w = padded.shape[0] // 16, padded.shape[1] // 16
    tiles = padded.reshape(h, 16, w, 16, 3).transpose(0, 2, 4, 1, 3)
    return h, w, tiles.reshape(h * w, 768)
