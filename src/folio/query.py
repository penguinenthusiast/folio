"""Turning a case into a query. Four strategies, and the control.

A topic has three fields and it is a real design question which of them
belong in the query. The audit measured enough to make it interesting rather
than obvious:

* the **gene symbol** appears in 93.2% of relevant documents;
* the **variant** appears in only 19.0%, median, across the 26 topics that
  name one — and in **0** of topic 6's 385;
* only **24 documents in 14,097** contain any topic's **demographic** phrase
  verbatim.

So S3 may well hurt and S4 is expected to be noise. Both are run anyway,
because expected is not measured.

This module must never read the relevance judgments.
"""

from __future__ import annotations

from dataclasses import dataclass

from .records import Topic
from .tokenise import unique_terms

#: Strategy name to one-line description, in the order the report prints them.
STRATEGIES: dict[str, str] = {
    "s1": "disease only",
    "s2": "disease + gene symbol",
    "s3": "disease + gene + variant tokens",
    "s4": "disease + gene + variant + demographic",
}

#: Not a strategy — the pre-registered control (section 6) and the floor (D19).
CONTROL = "control-scrambled"
FLOOR = "floor-shuffled"

ALL_RUNS = tuple(STRATEGIES) + (CONTROL, FLOOR)


class QueryError(ValueError):
    pass


@dataclass(frozen=True)
class Query:
    topic: int
    strategy: str
    terms: tuple[str, ...]

    def __post_init__(self):
        if not self.terms:
            raise QueryError(
                f"topic {self.topic}, strategy {self.strategy}: empty query. "
                "A strategy that produces no terms cannot be scored."
            )


def _terms_for(topic: Topic, strategy: str, gene_override: str | None = None) -> list[str]:
    gene = gene_override if gene_override is not None else topic.gene
    symbol = gene.split("(")[0].split(",")[0].strip().split()[0] if gene.strip() else ""
    variant_rest = gene[len(symbol):].strip() if symbol else gene

    parts = [topic.disease]
    if strategy in ("s2", "s3", "s4"):
        parts.append(symbol)
    if strategy in ("s3", "s4"):
        parts.append(variant_rest)
    if strategy == "s4":
        parts.append(topic.demographic)

    return unique_terms(" ".join(p for p in parts if p))


def build(topic: Topic, strategy: str) -> Query:
    if strategy not in STRATEGIES:
        raise QueryError(
            f"unknown strategy {strategy!r}; expected one of {sorted(STRATEGIES)}"
        )
    return Query(topic=topic.number, strategy=strategy, terms=tuple(_terms_for(topic, strategy)))


def scrambled_gene_map(topics: list[Topic]) -> dict[int, str]:
    """Pre-registration section 6: each topic keeps its disease and takes
    another topic's gene.

    Deterministic by construction — topic *i* takes the gene of the next
    topic in sorted order, wrapping around — so the control is reproducible
    without a seed and cannot be re-rolled until it looks better.
    """
    ordered = sorted(topics, key=lambda t: t.number)
    if len(ordered) < 2:
        raise QueryError("the scrambled control needs at least two topics")
    out: dict[int, str] = {}
    for i, topic in enumerate(ordered):
        donor = ordered[(i + 1) % len(ordered)]
        if donor.gene == topic.gene:
            # Two topics can share a gene (2 and 16 are both BRAF V600E).
            # Take the next one that actually differs, so the control is a
            # real scramble rather than a no-op for those topics.
            for step in range(2, len(ordered) + 1):
                candidate = ordered[(i + step) % len(ordered)]
                if candidate.gene != topic.gene:
                    donor = candidate
                    break
            else:
                raise QueryError("every topic shares one gene; the control is meaningless")
        out[topic.number] = donor.gene
    return out


def build_control(topic: Topic, gene_override: str) -> Query:
    """The scrambled-gene control, built on the S2 fields.

    S2 is the strategy the control is read against, because it is the one
    whose score the gene is supposed to be carrying.
    """
    return Query(
        topic=topic.number,
        strategy=CONTROL,
        terms=tuple(_terms_for(topic, "s2", gene_override=gene_override)),
    )
