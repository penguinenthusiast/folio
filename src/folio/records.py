"""Typed records for the frozen benchmark, and the rules they must obey.

Every constructor here raises on input it does not recognise. Nothing defaults
silently: a judgment with an unknown label, a topic with no gene, or a document
with a death of information we did not expect stops the run and names the file.

Milestone 1 fits nothing. These are data models, not machine-learning models.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Iterator

# ---------------------------------------------------------------------------
# Vocabularies. Anything outside these raises rather than being coerced.
# ---------------------------------------------------------------------------

#: The TREC Precision Medicine relevance scale, as NIST states it.
#: "Judgment of 0 is non-relevant, 1 is partially relevant, and 2 is definitely
#: relevant." Graded gains are fixed by pre-registration section 3.
RELEVANCE = {0: "not relevant", 1: "partially relevant", 2: "definitely relevant"}

#: Publication types that mark a record as not being primary evidence for a
#: clinical claim, however relevant an assessor found it (audit question 4).
NON_EVIDENCE_TYPES = frozenset(
    {
        "Retraction of Publication",
        "Retracted Publication",
        "Published Erratum",
        "Comment",
        "Editorial",
        "Expression of Concern",
    }
)


class RecordError(ValueError):
    """Raised when a record breaks a rule. Always names the file and the field."""


def _fail(source: str, field_name: str, detail: str) -> None:
    raise RecordError(f"{source}: {field_name}: {detail}")


# ---------------------------------------------------------------------------
# Topic
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Topic:
    """One information need: a disease, a gene variant and a demographic."""

    number: int
    disease: str
    gene: str
    demographic: str

    @staticmethod
    def from_fields(
        number: str | int, disease: str, gene: str, demographic: str, *, source: str
    ) -> "Topic":
        try:
            n = int(str(number).strip())
        except (TypeError, ValueError):
            _fail(source, "number", f"not an integer: {number!r}")
        for name, value in (
            ("disease", disease),
            ("gene", gene),
            ("demographic", demographic),
        ):
            if value is None or not str(value).strip():
                _fail(source, name, "missing or empty — topics may not default")
        return Topic(
            number=n,
            disease=" ".join(str(disease).split()),
            gene=" ".join(str(gene).split()),
            demographic=" ".join(str(demographic).split()),
        )

    # -- derived views, used by the audit and later by the coverage gate ----

    @property
    def gene_symbol(self) -> str:
        """`BRAF` from `BRAF (V600E)`, `ATM` from `ATM deletion`."""
        return re.split(r"[\s(]", self.gene.strip(), maxsplit=1)[0].strip()

    @property
    def variant_tokens(self) -> tuple[str, ...]:
        """Every way the variant might be written, longest first.

        `ERBB2 (S310Y)` gives `S310Y`; `ATM deletion` gives `deletion`;
        `EGFR (D770N)` gives `D770N`. Audit question 5 asks whether any of
        these ever appears in the documents judged relevant to the topic.
        """
        rest = self.gene[len(self.gene_symbol) :].strip()
        tokens = {t.strip(" ()") for t in re.split(r"[(),]", rest) if t.strip(" ()")}
        tokens = {t for t in tokens if t}
        return tuple(sorted(tokens, key=len, reverse=True))

    def to_json(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Judgment
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Judgment:
    """One assessor verdict on a topic-document pair.

    Relevance is a property of the *pair*, never of the document. Audit
    question 7 checks that: 1,739 PMIDs are judged under more than one topic.
    """

    topic: int
    pmid: str
    relevance: int

    @staticmethod
    def from_qrel_line(line: str, *, source: str, lineno: int) -> "Judgment":
        parts = line.split()
        where = f"{source}:{lineno}"
        if len(parts) != 4:
            _fail(where, "line", f"expected 4 fields, found {len(parts)}: {line!r}")
        topic_s, _iteration, pmid, rel_s = parts
        try:
            topic = int(topic_s)
        except ValueError:
            _fail(where, "topic", f"not an integer: {topic_s!r}")
        if not pmid.isdigit():
            _fail(where, "pmid", f"not a PubMed identifier: {pmid!r}")
        try:
            rel = int(rel_s)
        except ValueError:
            _fail(where, "relevance", f"not an integer: {rel_s!r}")
        if rel not in RELEVANCE:
            _fail(
                where,
                "relevance",
                f"{rel} is outside the declared scale {sorted(RELEVANCE)} "
                "— the run stops rather than guessing what it meant",
            )
        return Judgment(topic=topic, pmid=pmid, relevance=rel)

    @property
    def is_relevant(self) -> bool:
        """Relevant at all: label 1 or 2."""
        return self.relevance > 0

    @property
    def gain(self) -> int:
        """Graded gain, fixed by pre-registration section 3."""
        return self.relevance

    def to_json(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Document
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Document:
    """One PubMed record, as fetched on a stated date.

    A record with no abstract keeps its row with ``empty_abstract`` set, by
    decision D7 and pre-registration section 9. Dropping it would shrink the
    denominator of every later recall figure without saying so.
    """

    pmid: str
    title: str
    abstract: str
    journal: str
    year: int | None
    publication_types: tuple[str, ...] = field(default_factory=tuple)

    @property
    def empty_abstract(self) -> bool:
        return not self.abstract.strip()

    @property
    def non_evidence_types(self) -> tuple[str, ...]:
        return tuple(sorted(set(self.publication_types) & NON_EVIDENCE_TYPES))

    @property
    def is_non_evidence(self) -> bool:
        """A retraction notice or erratum is not evidence for a clinical claim."""
        return bool(self.non_evidence_types)

    @property
    def text(self) -> str:
        """What an abstract-only retriever has to work with."""
        return f"{self.title}\n{self.abstract}".strip()

    def to_json(self) -> dict:
        d = asdict(self)
        d["publication_types"] = list(self.publication_types)
        d["empty_abstract"] = self.empty_abstract
        return d

    @staticmethod
    def from_json(d: dict, *, source: str) -> "Document":
        pmid = d.get("pmid")
        if not isinstance(pmid, str) or not pmid.isdigit():
            _fail(source, "pmid", f"not a PubMed identifier: {pmid!r}")
        year = d.get("year")
        if year is not None and not isinstance(year, int):
            _fail(source, "year", f"not an integer or null: {year!r}")
        return Document(
            pmid=pmid,
            title=d.get("title", "") or "",
            abstract=d.get("abstract", "") or "",
            journal=d.get("journal", "") or "",
            year=year,
            publication_types=tuple(d.get("publication_types") or ()),
        )


# ---------------------------------------------------------------------------
# JSONL helpers
# ---------------------------------------------------------------------------


#: Characters Python's ``str.splitlines()`` treats as line breaks but JSON does
#: not escape when ``ensure_ascii=False``. Forty PubMed abstracts in this corpus
#: contain U+2029, and left raw they turn one record into two for any reader
#: that splits on lines — 14,097 records read as 14,137 broken ones.
LINE_BREAKING = {
    "\u2028": "\\u2028",  # LINE SEPARATOR
    "\u2029": "\\u2029",  # PARAGRAPH SEPARATOR
    "\u0085": "\\u0085",  # NEXT LINE
}


def _one_line(encoded: str) -> str:
    for ch, escape in LINE_BREAKING.items():
        encoded = encoded.replace(ch, escape)
    return encoded


def write_jsonl(path: Path, rows) -> int:
    """Write records one per line, sorted by the caller, and return the count.

    One record per line has to hold under every definition of "line", not just
    the one ``\n`` gives.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(_one_line(json.dumps(row, ensure_ascii=False, sort_keys=True)) + "\n")
            n += 1
    return n


def read_jsonl(path: Path) -> Iterator[dict]:
    with path.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as exc:
                _fail(f"{path}:{lineno}", "json", str(exc))


def load_topics(path: Path) -> list[Topic]:
    out = []
    for d in read_jsonl(path):
        out.append(
            Topic.from_fields(
                d["number"], d["disease"], d["gene"], d["demographic"], source=str(path)
            )
        )
    return sorted(out, key=lambda t: t.number)


def load_judgments(path: Path) -> list[Judgment]:
    out = []
    for d in read_jsonl(path):
        rel = d["relevance"]
        if rel not in RELEVANCE:
            _fail(str(path), "relevance", f"{rel} is outside {sorted(RELEVANCE)}")
        out.append(Judgment(topic=int(d["topic"]), pmid=str(d["pmid"]), relevance=int(rel)))
    return out


def load_documents(path: Path) -> dict[str, Document]:
    return {d["pmid"]: Document.from_json(d, source=str(path)) for d in read_jsonl(path)}
