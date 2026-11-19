"""Reordering a shortlist with a cross-encoder.

A cross-encoder reads the query and the document *together*, so it can notice
that this document mentions this variant — which a bi-encoder structurally
cannot, having summarised the document before the question was asked. The price
is that nothing can be precomputed, so it is affordable only on a shortlist:
20 topics × 100 documents is 2,000 pairs, where the whole corpus would be
281,940 per topic.

**The pairwise scorer is injected**, exactly as the encoder is, so the ordering
logic is tested offline against a deterministic fake.

The invariant this module must preserve, and which a test asserts: reranking
**reorders and nothing else**. The set of documents is unchanged, so recall at
the rerank depth is identical to the input run's. Pre-registration section 11,
prediction 3 — any change there is a defect, not a result.

This module must never read the relevance judgments.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from .embed import EmbeddingError

DEPTH = 100


class RerankError(RuntimeError):
    pass


@runtime_checkable
class PairScorer(Protocol):
    name: str
    revision: str

    def score(self, pairs: list[tuple[str, str]]) -> list[float]: ...


def rerank_topic(
    query_text: str,
    ranked: Sequence[tuple[str, float]],
    documents: dict[str, str],
    scorer: PairScorer,
    *,
    depth: int = DEPTH,
) -> list[tuple[str, float]]:
    """Re-score the top ``depth`` of one ranking and put them in the new order.

    Anything below ``depth`` keeps its original position, after the reordered
    head, so the document set is preserved exactly.
    """
    head = list(ranked[:depth])
    tail = list(ranked[depth:])
    if not head:
        return list(ranked)

    missing = [pmid for pmid, _ in head if pmid not in documents]
    if missing:
        raise RerankError(
            f"{len(missing)} document(s) in the shortlist are not in the corpus "
            f"(e.g. {missing[0]}); a ranking may only cite documents the snapshot holds"
        )

    scores = scorer.score([(query_text, documents[pmid]) for pmid, _ in head])
    if len(scores) != len(head):
        raise RerankError(
            f"the scorer returned {len(scores)} scores for {len(head)} pairs"
        )

    rescored = sorted(
        zip((pmid for pmid, _ in head), scores),
        key=lambda kv: (-kv[1], int(kv[0]) if kv[0].isdigit() else kv[0]),
    )
    # The tail keeps descending synthetic scores below the head, so the file
    # stays well formed and the document set is provably unchanged.
    floor = min(s for _, s in rescored) if rescored else 0.0
    tail_scored = [(pmid, floor - 1.0 - i) for i, (pmid, _) in enumerate(tail)]
    return rescored + tail_scored


def rerank_run(
    run: dict[int, Sequence[tuple[str, float]]],
    queries: dict[int, str],
    documents: dict[str, str],
    scorer: PairScorer,
    *,
    depth: int = DEPTH,
) -> dict[int, list[tuple[str, float]]]:
    missing = sorted(set(run) - set(queries))
    if missing:
        raise RerankError(f"no query text for topic(s) {missing}")
    return {
        topic: rerank_topic(queries[topic], ranked, documents, scorer, depth=depth)
        for topic, ranked in sorted(run.items())
    }


def preserves_documents(
    before: dict[int, Sequence[tuple[str, float]]],
    after: dict[int, Sequence[tuple[str, float]]],
) -> bool:
    """The invariant, as a function so the CLI can assert it before writing."""
    if set(before) != set(after):
        return False
    return all(
        {p for p, _ in before[t]} == {p for p, _ in after[t]} for t in before
    )


# ---------------------------------------------------------------------------
# The real adapter. Imports torch only when actually constructed.
# ---------------------------------------------------------------------------

#: Pinned on 18 November 2026 (decision D25). The general cross-encoder was
#: last republished on 2026-08-09 — another reason a tag is not good enough.
CROSS_ENCODERS = {
    "bio": {
        "repo": "ncbi/MedCPT-Cross-Encoder",
        "revision": "71caf65d4927987813984f54c284405a13fcca49",
    },
    "general": {
        "repo": "cross-encoder/ms-marco-MiniLM-L-6-v2",
        "revision": "233902d25c440f23af6f7d6e94d2946bac0bee0a",
    },
}


class CrossEncoderScorer:
    """Thin adapter over sentence-transformers' CrossEncoder. Needs D29's install."""

    def __init__(self, repo: str, revision: str):
        if not revision or len(revision) < 7:
            raise EmbeddingError(
                f"refusing to load {repo!r} without a pinned revision SHA "
                "(decision D25)."
            )
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:  # pragma: no cover - depends on D29
            raise EmbeddingError(
                "sentence-transformers is not installed. Decision D29 leaves that "
                "to the project owner:\n\n    uv add torch sentence-transformers\n"
            ) from exc
        self.name = repo
        self.revision = revision
        self._model = CrossEncoder(repo, revision=revision)

    def score(self, pairs: list[tuple[str, str]]) -> list[float]:
        return [float(s) for s in self._model.predict(pairs, show_progress_bar=False)]
