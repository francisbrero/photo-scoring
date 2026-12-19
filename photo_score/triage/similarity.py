"""On-demand cosine similarities for a nonempty collection of unit vectors."""

import ctypes
import sys
from array import array
from collections.abc import Callable, Sequence
from operator import mul


def cosine_rows(vectors: Sequence[Sequence[float]]) -> Callable[[int], Sequence[float]]:
    """Compare one photo to the collection with linear working memory."""
    if not vectors:
        raise ValueError("Empty photo set.")
    n = len(vectors)
    width = len(vectors[0])
    if not width or any(len(row) != width for row in vectors):
        raise ValueError("Inconsistent vector dimensions.")
    if sys.platform != "darwin":
        return lambda i: [sum(map(mul, vectors[i], other)) for other in vectors]

    # The desktop sidecar ships without NumPy. Accelerate supplies the same
    # matrix-vector product on every Mac that supports Vision.
    from ctypes import c_float, c_int, c_void_p

    product = ctypes.CDLL(
        "/System/Library/Frameworks/Accelerate.framework/Accelerate"
    ).cblas_sgemv
    product.restype = None
    product.argtypes = (
        c_int,
        c_int,
        c_int,
        c_int,
        c_float,
        c_void_p,
        c_int,
        c_void_p,
        c_int,
        c_float,
        c_void_p,
        c_int,
    )
    matrix = array("f")
    for vector in vectors:
        matrix.extend(vector)

    def row(i: int) -> Sequence[float]:
        if not 0 <= i < n:
            raise IndexError(i)
        out = array("f", [0.0]) * n
        start = matrix.buffer_info()[0]
        vector = start + i * width * matrix.itemsize
        # CblasRowMajor, CblasNoTrans. Each validated print has the same width.
        product(
            101, 111, n, width, 1, start, width, vector, 1, 0, out.buffer_info()[0], 1
        )
        return out

    return row
