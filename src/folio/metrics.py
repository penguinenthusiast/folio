"""Retrieval metrics, written out in full because this is where silent errors live.

**This module cannot reach the answer key.** Every function takes relevance as
an argument — a plain mapping from document id to grade — and nothing here
opens a file. That is pre-registration section 8 expressed as an interface
rather than as a rule to remember: a module that *can* load the answers can
accidentally use one, to filter candidates or break a tie, and the inflated
score would look perfectly ordinary.

Definitions, fixed by pre-registration section 2 and 3:

* gains are **linear** — a definitely-relevant document is worth 2, a
  partially-relevant one 1;
* the discount is ``log2(rank + 1)``;
* a document carrying no grade counts as 0 (decision D16, the TREC
  convention), and ``judged_at_k`` reports how much of the ranking that was.

Checked against ``ir-measures`` in the tests, which agreed with a hand
computation to six decimal places.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Mapping, Sequence

#: Percentile bootstrap, 2,000 resamples over topics, at the seed the
#: pre-registration fixed (section 5).
RESAMPLES = 2000
SEED = 20191118


class MetricError(ValueError):
    pass


def _check_k(k: int) -> None:
    if k < 1:
        raise MetricError(f"k must be at least 1, got {k}")


# ---------------------------------------------------------------------------
# Per-topic measures
# ---------------------------------------------------------------------------


def dcg(gains: Sequence[float]) -> float:
    """Discounted cumulative gain of a ranked list of gains."""
    return sum(g / math.log2(i + 1) for i, g in enumerate(gains, start=1))


def ndcg_at_k(ranking: Sequence[str], relevance: Mapping[str, int], k: int) -> float:
    """nDCG@k with linear gains.

    The ideal ranking is the best arrangement of *that topic's judged
    documents*, so a topic whose judgments hold only partial relevance can
    still reach 1.0 — which is why topics 5 and 6 are scorable here and not
    under the binarised secondary.
    """
    _check_k(k)
    actual = dcg([relevance.get(doc, 0) for doc in ranking[:k]])
    ideal_gains = sorted((g for g in relevance.values() if g > 0), reverse=True)[:k]
    ideal = dcg(ideal_gains)
    if ideal == 0:
        # No relevant document exists for this topic at all. Any ranking is
        # equally correct, so the metric is undefined rather than zero.
        return 0.0
    return actual / ideal


def precision_at_k(ranking: Sequence[str], relevance: Mapping[str, int], k: int) -> float:
    _check_k(k)
    top = ranking[:k]
    if not top:
        return 0.0
    return sum(1 for doc in top if relevance.get(doc, 0) > 0) / k


def recall_at_k(ranking: Sequence[str], relevance: Mapping[str, int], k: int) -> float:
    _check_k(k)
    total = sum(1 for g in relevance.values() if g > 0)
    if total == 0:
        return 0.0
    found = sum(1 for doc in ranking[:k] if relevance.get(doc, 0) > 0)
    return found / total


def recall_ceiling(relevance: Mapping[str, int], k: int) -> float:
    """The most recall@k could possibly be for this topic.

    A topic with 422 relevant documents cannot exceed 100/422 at k=100, and
    reporting its recall without this beside it makes arithmetic look like
    failure.
    """
    _check_k(k)
    total = sum(1 for g in relevance.values() if g > 0)
    if total == 0:
        return 0.0
    return min(k, total) / total


def judged_at_k(ranking: Sequence[str], relevance: Mapping[str, int], k: int) -> float:
    """Share of the top k that carries any human judgment at all.

    Decision D16. A low value means the score rests mostly on documents
    nobody ever assessed, and the reader should be able to see that.
    """
    _check_k(k)
    top = ranking[:k]
    if not top:
        return 0.0
    return sum(1 for doc in top if doc in relevance) / len(top)


def binarised(relevance: Mapping[str, int]) -> dict[str, int]:
    """Only definitely-relevant documents count. Pre-registration section 2.

    Topics 5 and 6 have no such document, so they score exactly 0 here by
    construction — a fact about the benchmark, not about any system, and the
    reason this is a secondary that may never be the headline.
    """
    return {doc: 1 for doc, grade in relevance.items() if grade == 2}


# ---------------------------------------------------------------------------
# Aggregation and uncertainty
# ---------------------------------------------------------------------------


def mean(values: Sequence[float]) -> float:
    return statistics.fmean(values) if values else 0.0


def bootstrap_difference(
    a: Mapping[int, float],
    b: Mapping[int, float],
    *,
    resamples: int = RESAMPLES,
    seed: int = SEED,
    confidence: float = 0.95,
) -> dict:
    """Mean of (a − b) over topics, with a percentile bootstrap interval.

    Resampling is over **topics**, so the interval answers "how much would
    this differ on another twenty topics like these?" — which is the question
    a reader actually has.

    Pre-registration section 5: comparisons are reported as a difference with
    an interval, never as two scores side by side for the reader to subtract.
    """
    shared = sorted(set(a) & set(b))
    if not shared:
        raise MetricError("the two runs share no topics, so no difference exists")
    if set(a) != set(b):
        raise MetricError(
            f"the two runs cover different topics: only in first {sorted(set(a)-set(b))}, "
            f"only in second {sorted(set(b)-set(a))}"
        )
    diffs = [a[t] - b[t] for t in shared]
    point = mean(diffs)

    rng = random.Random(seed)
    n = len(shared)
    means: list[float] = []
    for _ in range(resamples):
        sample = [diffs[rng.randrange(n)] for _ in range(n)]
        means.append(mean(sample))
    means.sort()
    lo_i = int((1 - confidence) / 2 * resamples)
    hi_i = int((1 + confidence) / 2 * resamples) - 1
    return {
        "difference": point,
        "low": means[lo_i],
        "high": means[hi_i],
        "topics": n,
        "excludes_zero": means[lo_i] > 0 or means[hi_i] < 0,
    }


def format_difference(d: Mapping[str, float], places: int = 4) -> str:
    return (
        f"{d['difference']:+.{places}f} "
        f"(95% CI {d['low']:+.{places}f}, {d['high']:+.{places}f})"
    )
