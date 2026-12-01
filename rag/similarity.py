"""Local vector validation and numerically stable cosine similarity."""
import math
from numbers import Real
from collections.abc import Sequence


def validate_vector(vector: Sequence[float], dimensions: int | None = None) -> list[float]:
    if not vector or (dimensions is not None and len(vector) != dimensions):
        raise ValueError('Embedding has an invalid dimension')
    if any(isinstance(v, bool) or not isinstance(v, Real) or not math.isfinite(v) for v in vector):
        raise ValueError('Embedding must contain finite numeric values')
    result = [float(v) for v in vector]
    if not any(result):
        raise ValueError('Embedding must have a nonzero norm')
    return result


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    a = validate_vector(left)
    b = validate_vector(right, len(a))
    # Scale first to avoid overflow for finite, very large components.
    scale_a, scale_b = max(map(abs, a)), max(map(abs, b))
    a = [v / scale_a for v in a]
    b = [v / scale_b for v in b]
    score = math.fsum(x * y for x, y in zip(a, b)) / (math.hypot(*a) * math.hypot(*b))
    return max(-1.0, min(1.0, score))
