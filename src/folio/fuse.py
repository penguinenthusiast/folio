"""Reciprocal rank fusion of two or more rankings.

Decision D26. RRF combines **ranks**, not scores, so two systems whose numbers
are not comparable — BM25's unbounded sums and a cosine similarity in [-1, 1] —
can be merged without inventing a calibration between them. It has one
constant, ``k``, left at the standard 60 and **not tuned on this data**:
the hybrid is the arm most likely to win, and fitting anything inside it would
make that win hard to believe.

    score(d) = Σ over systems of  1 / (k + rank(d))

A document missing from a system's ranking contributes nothing from that
system rather than a penalty, which is what makes the formula tolerant of
systems that retrieve different candidates.

This module must never read the relevance judgments.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

#: The standard constant from the original paper. Not tuned here.
K = 60


class FusionError(ValueError):
    pass


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]], *, k: int = K, limit: int | None = None
) -> list[tuple[str, float]]:
    """Fuse ranked lists of document ids, best first.

    Ties break by document id ascending, so a fused run is reproducible.
    """
    if not rankings:
        raise FusionError("nothing to fuse")
    if k < 1:
        raise FusionError(f"k must be at least 1, got {k}")
    for i, ranking in enumerate(rankings):
        if len(set(ranking)) != len(ranking):
            raise FusionError(
                f"ranking {i} lists a document more than once; a document cannot "
                "hold two ranks in one ranking"
            )

    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc in enumerate(ranking, start=1):
            scores[doc] = scores.get(doc, 0.0) + 1.0 / (k + rank)

    fused = sorted(scores.items(), key=lambda kv: (-kv[1], int(kv[0]) if kv[0].isdigit() else kv[0]))
    return fused[:limit] if limit else fused


def fuse_runs(
    runs: Mapping[str, Mapping[int, Sequence[str]]], *, k: int = K, limit: int = 100
) -> dict[int, list[tuple[str, float]]]:
    """Fuse several runs, topic by topic.

    Every run must cover exactly the same topics. A run missing a topic would
    silently make that topic a single-system result, which is a different
    measurement wearing the same name.
    """
    if len(runs) < 2:
        raise FusionError(f"fusion needs at least two runs, got {len(runs)}")
    topic_sets = {name: set(run) for name, run in runs.items()}
    first_name, first = next(iter(topic_sets.items()))
    for name, topics in topic_sets.items():
        if topics != first:
            only_here = sorted(topics - first)
            only_there = sorted(first - topics)
            raise FusionError(
                f"runs cover different topics: '{name}' has {only_here} that "
                f"'{first_name}' lacks, and lacks {only_there} that it has"
            )

    out: dict[int, list[tuple[str, float]]] = {}
    for topic in sorted(first):
        out[topic] = reciprocal_rank_fusion(
            [list(run[topic]) for run in runs.values()], k=k, limit=limit
        )
    return out
