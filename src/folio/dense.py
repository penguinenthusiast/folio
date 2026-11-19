"""Dense ranking: cosine similarity between a query vector and every document.

No vector database and no approximate search. 14,097 vectors is a single scan
that finishes in well under a second; FAISS or similar would add a dependency
and an approximation to the measurement in exchange for speed nobody would
notice. Knowing when *not* to reach for the industrial answer is part of the job.

Vectors are normalised when they are cached, so cosine similarity is a plain
dot product here.

This module must never read the relevance judgments.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from .embed import QUERY, Encoder, Store, normalise

try:  # numpy arrives with decision D29's install; the pure-Python path is exact
    import numpy as _np

    HAVE_NUMPY = True
except ImportError:  # pragma: no cover - depends on D29
    HAVE_NUMPY = False


class DenseError(RuntimeError):
    pass


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """For vectors that are not already normalised. Used in tests and checks."""
    if len(a) != len(b):
        raise DenseError(f"dimension mismatch: {len(a)} against {len(b)}")
    na = math.sqrt(math.fsum(x * x for x in a))
    nb = math.sqrt(math.fsum(x * x for x in b))
    if na == 0 or nb == 0:
        raise DenseError("cosine similarity is undefined for a zero-length vector")
    return math.fsum(x * y for x, y in zip(a, b)) / (na * nb)


def rank(store: Store, query_vector: Sequence[float], *, limit: int = 100) -> list[tuple[str, float]]:
    """Rank every document against one query vector, best first.

    Ties break by PMID ascending, matching the keyword retriever, so a run file
    is reproducible rather than dependent on iteration order.
    """
    if len(query_vector) != store.dimension:
        raise DenseError(
            f"query vector dimension {len(query_vector)} does not match the "
            f"store's dimension {store.dimension}"
        )
    q = normalise(list(query_vector))

    if HAVE_NUMPY:
        matrix = _np.asarray(store.vectors, dtype=_np.float32)
        scores = matrix @ _np.asarray(q, dtype=_np.float32)
        pairs = list(zip(store.pmids, (float(s) for s in scores)))
    else:
        pairs = [
            (pmid, math.fsum(x * y for x, y in zip(vector, q)))
            for pmid, vector in zip(store.pmids, store.vectors)
        ]

    pairs.sort(key=lambda kv: (-kv[1], int(kv[0]) if kv[0].isdigit() else kv[0]))
    return pairs[:limit]


def rank_queries(
    store: Store,
    queries: dict[int, str],
    encoder: Encoder,
    *,
    limit: int = 100,
) -> dict[int, list[tuple[str, float]]]:
    """Encode each topic's query text and rank the corpus for it.

    Queries are encoded as ``QUERY``, which matters for an asymmetric model
    such as MedCPT where a short clinical question and a long abstract go
    through different encoders.
    """
    topics = sorted(queries)
    vectors = encoder.encode([queries[t] for t in topics], QUERY)
    if len(vectors) != len(topics):
        raise DenseError(
            f"the encoder returned {len(vectors)} vectors for {len(topics)} queries"
        )
    return {t: rank(store, v, limit=limit) for t, v in zip(topics, vectors)}
