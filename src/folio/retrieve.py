"""Running a strategy over the corpus and writing a run file.

Decision D20: rankings are written in the standard six-column TREC format and
committed, so a published score can always be recomputed from the exact
ranking that produced it rather than from a re-run that might differ.

This module must never read the relevance judgments.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

from .index import Index
from .query import CONTROL, FLOOR, Query, build, build_control, scrambled_gene_map
from .records import Topic

#: How deep each run goes. Recall is reported at 100, so nothing shallower.
DEPTH = 100

#: Decision D19. Fixed so the floor is reproducible.
FLOOR_SEED = 20191118


class RunError(RuntimeError):
    pass


@dataclass(frozen=True)
class Ranked:
    topic: int
    pmids: tuple[str, ...]
    scores: tuple[float, ...]


def run_strategy(index: Index, topics: list[Topic], strategy: str) -> list[Ranked]:
    out: list[Ranked] = []
    for topic in sorted(topics, key=lambda t: t.number):
        query: Query = build(topic, strategy)
        ranked = index.score(query.terms, limit=DEPTH)
        out.append(
            Ranked(
                topic=topic.number,
                pmids=tuple(p for p, _ in ranked),
                scores=tuple(s for _, s in ranked),
            )
        )
    return out


def run_control(index: Index, topics: list[Topic]) -> list[Ranked]:
    """Pre-registration section 6: right disease, another topic's gene."""
    genes = scrambled_gene_map(topics)
    out: list[Ranked] = []
    for topic in sorted(topics, key=lambda t: t.number):
        query = build_control(topic, genes[topic.number])
        ranked = index.score(query.terms, limit=DEPTH)
        out.append(
            Ranked(
                topic=topic.number,
                pmids=tuple(p for p, _ in ranked),
                scores=tuple(s for _, s in ranked),
            )
        )
    return out


def run_floor(reference: list[Ranked]) -> list[Ranked]:
    """Decision D19: the same retrieved documents in a random order.

    This is what the benchmark gives for no ranking skill at all. It takes
    the *reference* run's retrieved set so that it measures ordering alone,
    not the ability to find candidates.
    """
    rng = random.Random(FLOOR_SEED)
    out: list[Ranked] = []
    for ranked in reference:
        shuffled = list(ranked.pmids)
        rng.shuffle(shuffled)
        n = len(shuffled)
        out.append(
            Ranked(
                topic=ranked.topic,
                pmids=tuple(shuffled),
                # Descending synthetic scores, so the file is well formed.
                scores=tuple(float(n - i) for i in range(n)),
            )
        )
    return out


# ---------------------------------------------------------------------------
# TREC run format: topic Q0 docid rank score tag
# ---------------------------------------------------------------------------


def write_run(path: Path, ranked: list[Ranked], tag: str) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = 0
    with path.open("w", encoding="utf-8") as fh:
        for row in sorted(ranked, key=lambda r: r.topic):
            for rank, (pmid, score) in enumerate(zip(row.pmids, row.scores), 1):
                fh.write(f"{row.topic} Q0 {pmid} {rank} {score:.6f} {tag}\n")
                lines += 1
    return lines


def read_run(path: Path) -> dict[int, list[tuple[str, float]]]:
    """Read a run file back, checking it is well formed as it goes."""
    out: dict[int, list[tuple[str, float]]] = {}
    seen: dict[int, set[str]] = {}
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 6:
            raise RunError(f"{path}:{lineno}: expected 6 columns, found {len(parts)}")
        topic_s, _q0, pmid, _rank, score_s, _tag = parts
        try:
            topic = int(topic_s)
            score = float(score_s)
        except ValueError as exc:
            raise RunError(f"{path}:{lineno}: {exc}") from exc
        if pmid in seen.setdefault(topic, set()):
            raise RunError(
                f"{path}:{lineno}: PMID {pmid} appears twice under topic {topic}. "
                "A document cannot hold two ranks in one ranking."
            )
        seen[topic].add(pmid)
        out.setdefault(topic, []).append((pmid, score))
    if not out:
        raise RunError(f"{path}: no rows")
    return out
