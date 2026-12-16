"""Experimental relevance and diversity trade-off for cached Mac rankings."""

from base64 import b64decode
from struct import unpack

from photo_score.inference.local import curator
from photo_score.storage.cache import Cache
from photo_score.triage.selection import _ranks


def signature(cache: Cache, image_id: str) -> int:
    result = cache.get_inference(image_id, curator.MODEL, curator.REVISION)
    if result is None:
        raise ValueError("A Curator embedding is missing.")
    data = curator.Assessment.model_validate(result.raw_response)
    values = unpack("<768f", b64decode(data.embedding, validate=True))
    return sum(1 << i for i, v in enumerate(values) if v > 0)


def spread(ratings: dict[str, float], signatures: dict[str, int]) -> list[str]:
    """Greedy ranking with a bounded penalty for similarity to any earlier pick."""
    if ratings.keys() != signatures.keys():
        raise ValueError("Expected the same images for ratings and signatures.")
    prior = {key: value / len(ratings) for key, value in _ranks(ratings).items()}
    penalties = dict.fromkeys(ratings, 0.0)
    order = []
    while penalties:
        best = max(penalties, key=lambda k: prior[k] - penalties[k])
        order.append(best)
        del penalties[best]
        for key in penalties:
            differences = (signatures[best] ^ signatures[key]).bit_count()
            similarity = 1 - 2 * differences / 768
            penalties[key] = max(penalties[key], 0.4 * (similarity - 0.4) / 0.6)
    return order
