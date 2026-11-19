"""An inverted index over the frozen corpus, built in the standard library.

Decision D14, measured rather than assumed: on the real corpus this builds in
about 0.6 seconds over 47,632 distinct terms, and one BM25 query takes about
5 milliseconds. An external search engine would add a dependency and a running
daemon to save nothing.

This module must never read the relevance judgments.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .records import Document
from .tokenise import tokenise

#: BM25's constants, at their standard values. Decision: **not tuned.**
#: The bar has to be something that could not have overfitted, so nothing
#: here is fitted to this corpus.
K1 = 1.2
B = 0.75


@dataclass
class Index:
    """Term to postings, plus the lengths BM25 needs."""

    postings: dict[str, list[tuple[str, int]]] = field(default_factory=dict)
    lengths: dict[str, int] = field(default_factory=dict)
    n_documents: int = 0
    mean_length: float = 0.0
    #: Documents whose only text is a title (476 of them). Carried so the
    #: report can count how often BM25's length normalisation floats one
    #: into the top ten — decision D22.
    title_only: frozenset[str] = frozenset()

    # -- building ----------------------------------------------------------

    @staticmethod
    def build(documents: dict[str, Document]) -> "Index":
        postings: dict[str, list[tuple[str, int]]] = {}
        lengths: dict[str, int] = {}
        title_only: set[str] = set()

        for pmid in sorted(documents, key=int):
            doc = documents[pmid]
            terms = tokenise(doc.text)
            lengths[pmid] = len(terms)
            if doc.empty_abstract:
                title_only.add(pmid)
            counts: dict[str, int] = {}
            for term in terms:
                counts[term] = counts.get(term, 0) + 1
            for term, freq in counts.items():
                postings.setdefault(term, []).append((pmid, freq))

        total = sum(lengths.values())
        return Index(
            postings=postings,
            lengths=lengths,
            n_documents=len(lengths),
            mean_length=total / len(lengths) if lengths else 0.0,
            title_only=frozenset(title_only),
        )

    # -- querying ----------------------------------------------------------

    def idf(self, term: str) -> float:
        """Inverse document frequency, in the usual BM25 (Lucene) form."""
        df = len(self.postings.get(term, ()))
        if df == 0:
            return 0.0
        return math.log(1 + (self.n_documents - df + 0.5) / (df + 0.5))

    def score(self, terms, limit: int = 100) -> list[tuple[str, float]]:
        """Rank the corpus for these query terms, best first.

        Ties are broken by PMID ascending, so a run file is reproducible
        rather than dependent on dictionary ordering.
        """
        scores: dict[str, float] = {}
        for term in terms:
            posting = self.postings.get(term)
            if not posting:
                continue
            idf = self.idf(term)
            for pmid, freq in posting:
                dl = self.lengths[pmid]
                denominator = freq + K1 * (1 - B + B * dl / self.mean_length)
                scores[pmid] = scores.get(pmid, 0.0) + idf * (freq * (K1 + 1)) / denominator
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], int(kv[0])))
        return ranked[:limit]

    # -- reporting ---------------------------------------------------------

    def shape(self) -> dict:
        return {
            "documents": self.n_documents,
            "distinct_terms": len(self.postings),
            "mean_document_length": round(self.mean_length, 1),
            "postings": sum(len(p) for p in self.postings.values()),
            "title_only_documents": len(self.title_only),
        }
