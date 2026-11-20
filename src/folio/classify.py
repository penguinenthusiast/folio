"""What is this passage evidence *of*?

Three classes, decided from text alone:

* **variant-level** — the passage names the variant, in any recognised form;
* **gene-level** — it names the gene but not the variant;
* **neither**.

Matching is on **word boundaries, never substrings** (decision D36). ``G12C``
sits inside ``G12CfsTer5``, a different mutation entirely, and a substring match
would manufacture variant-level evidence from a coincidence of characters. The
report counts how many matches the stricter rule gives up, so the cost of the
choice is visible rather than assumed.

This module must never read the relevance judgments. The gate has to reach its
verdict the way it would on a case nobody has graded — which is every real case.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .variants import BARE_GENE, FUSION, POINT, POINT_NO_REF, Variant

VARIANT_LEVEL = "variant-level"
GENE_LEVEL = "gene-level"
NEITHER = "neither"
CLASSES = (VARIANT_LEVEL, GENE_LEVEL, NEITHER)

#: How far down a ranking the gate looks. Ten, because the gate's threshold is
#: a count of variant-level passages *among the ones a reader would see*, and
#: nDCG@10 is the primary metric. Named here rather than repeated at each call
#: site so the development and held-out sides cannot drift apart.
DEPTH = 10


class ClassifyError(ValueError):
    pass


@dataclass(frozen=True)
class Verdict:
    pmid: str
    label: str
    matched: str = ""
    #: True when a substring match would have found the variant but a
    #: word-boundary match did not. Counted, so D36's cost is reported.
    near_miss: bool = False


def _boundary(term: str) -> re.Pattern:
    """Word-boundary match, tolerant of the punctuation variants use.

    ``\\b`` does not behave as wanted next to ``.`` or ``-``, so the edges are
    spelled out: the match must not be flanked by a letter or digit.
    """
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", re.I)


def _variant_pattern(term: str, gene: str) -> re.Pattern:
    """A variant code, optionally run together with its own gene symbol.

    Decision D36 required word boundaries, and it was right about the danger:
    ``G12C`` inside ``G12CfsTer5`` is a different mutation. But measurement on
    the frozen corpus found the rule was too strict in one specific and very
    common way — the literature writes **BRAFV600E** and **V600EBRAF** with no
    separator at all, and a strict boundary rejects both.

    Across the corpus that costs 173 legitimate matches. So the symbol may sit
    immediately before or after the code, and nothing else may. Seven cases
    still escape, all hyphenated gene forms such as ``B-RafV600E``; they are
    reported as a known limit rather than chased with gene-name aliasing.
    """
    code = re.escape(term)
    if not gene:
        return _boundary(term)
    sym = re.escape(gene)
    return re.compile(
        rf"(?<![A-Za-z0-9])(?:{sym}{code}|{code}{sym}|{code})(?![A-Za-z0-9])", re.I
    )


def classify_passage(text: str, variant: Variant) -> Verdict:
    body = text or ""

    forms = variant.surface_forms()
    # A precise variant code may be run together with its gene symbol; a word
    # like "deletion" may not, or "codeleted" would match "deleted".
    precise = variant.kind in (POINT, POINT_NO_REF, FUSION)
    for form in forms:
        pattern = _variant_pattern(form, variant.gene) if precise else _boundary(form)
        if pattern.search(body):
            return Verdict(pmid="", label=VARIANT_LEVEL, matched=form)

    # What a bare substring match would still have found. After the relaxation
    # above this is a small residue, and it is counted rather than assumed away.
    near = any(form.lower() in body.lower() for form in forms)

    if variant.gene and _boundary(variant.gene).search(body):
        return Verdict(pmid="", label=GENE_LEVEL, matched=variant.gene, near_miss=near)

    for partner in variant.partners:
        if _boundary(partner).search(body):
            return Verdict(pmid="", label=GENE_LEVEL, matched=partner, near_miss=near)

    return Verdict(pmid="", label=NEITHER, near_miss=near)


def classify_ranking(
    ranking, documents: dict[str, str], variant: Variant, *, depth: int
) -> list[Verdict]:
    """Classify the top ``depth`` of one topic's ranking."""
    if depth < 1:
        raise ClassifyError(f"depth must be at least 1, got {depth}")
    out: list[Verdict] = []
    for pmid in list(ranking)[:depth]:
        if pmid not in documents:
            raise ClassifyError(
                f"document {pmid} is not in the frozen corpus; a ranking may "
                "only cite documents the snapshot holds"
            )
        v = classify_passage(documents[pmid], variant)
        out.append(Verdict(pmid=pmid, label=v.label, matched=v.matched,
                           near_miss=v.near_miss))
    return out


def counts(verdicts) -> Counter:
    return Counter(v.label for v in verdicts)


def summarise(per_topic: dict[int, list[Verdict]]) -> dict:
    total: Counter = Counter()
    near = 0
    for verdicts in per_topic.values():
        total.update(counts(verdicts))
        near += sum(1 for v in verdicts if v.near_miss)
    return {
        "passages": sum(total.values()),
        "by_class": {c: total.get(c, 0) for c in CLASSES},
        "substring_near_misses": near,
        "topics": len(per_topic),
    }
