"""Turning a topic's gene field into a typed variant.

The field is written by hand and is not a schema. All eight shapes below are in
the frozen topic file:

    15  point mutation          BRAF (V600E)
    14  bare gene, no variant   TP53
     4  amplification           ERBB2 amplification
     3  fusion                  RANBP2-ALK fusion
     1  deletion                ATM deletion
     1  duplication             KIT (exon 9 502_503 duplication)
     1  epigenetic              MLH1 methylation suppression (microsatellite instability)
     1  malformed point mut.    PIK3CA (1047H)      <- no reference residue

**That last one is why this module reports what it could not type.** A first
pass at milestone 3's measurement used the obvious ``[A-Z]\\d+[A-Z]`` pattern and
silently classed topic 24 as a bare gene with no variant. Nothing failed, a
number came out, and it was wrong — the same shape of defect as milestone 1's
audit question and milestone 2's MedCPT pooling. A parser that fails quietly
becomes a gate that approves quietly.

This module must never read the relevance judgments.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

#: One-letter to three-letter amino acid codes, for surface forms.
AMINO = {
    "A": "Ala", "R": "Arg", "N": "Asn", "D": "Asp", "C": "Cys", "Q": "Gln",
    "E": "Glu", "G": "Gly", "H": "His", "I": "Ile", "L": "Leu", "K": "Lys",
    "M": "Met", "F": "Phe", "P": "Pro", "S": "Ser", "T": "Thr", "W": "Trp",
    "Y": "Tyr", "V": "Val",
}

POINT = "point_mutation"
POINT_NO_REF = "point_mutation_without_reference"
AMPLIFICATION = "amplification"
DELETION = "deletion"
FUSION = "fusion"
DUPLICATION = "duplication"
EPIGENETIC = "epigenetic"
BARE_GENE = "bare_gene"
UNPARSED = "unparsed"

#: Kinds for which a variant-level claim is possible at all. A bare gene names
#: no variant, so the gate must not read it as a failure to find one.
HAS_VARIANT = frozenset(
    {POINT, POINT_NO_REF, AMPLIFICATION, DELETION, FUSION, DUPLICATION, EPIGENETIC}
)

#: Words a paper uses for a copy-number or structural change, by kind.
WORDS = {
    AMPLIFICATION: ("amplification", "amplified", "amplifications", "overexpression"),
    DELETION: ("deletion", "deleted", "deletions", "loss"),
    FUSION: ("fusion", "fusions", "rearrangement", "translocation"),
    DUPLICATION: ("duplication", "duplicated", "duplications"),
    EPIGENETIC: ("methylation", "methylated", "hypermethylation", "silencing"),
}


class VariantError(ValueError):
    pass


@dataclass(frozen=True)
class Variant:
    """One typed variant, plus whatever the field carried beyond it."""

    kind: str
    gene: str
    #: Point mutations: reference residue (may be empty for the malformed shape),
    #: position, substituted residue.
    reference: str = ""
    position: str = ""
    substitution: str = ""
    #: Fusions: both partners.
    partners: tuple[str, ...] = ()
    #: Anything in the field the parser typed but did not consume.
    remainder: str = ""
    raw: str = ""

    @property
    def names_a_variant(self) -> bool:
        return self.kind in HAS_VARIANT

    @property
    def is_unparsed(self) -> bool:
        return self.kind == UNPARSED

    @property
    def display(self) -> str:
        """How to name this variant in a sentence.

        Not ``raw``: topic 15's field is ``KRAS (G12V), high tumor mutational
        burden``, and a claim that says the literature "names KRAS (G12V), high
        tumor mutational burden" is naming the whole compound field rather than
        the change.
        """
        if self.kind == POINT:
            return f"{self.gene} {self.reference}{self.position}{self.substitution}".strip()
        if self.kind == POINT_NO_REF:
            return f"{self.gene} {self.position}{self.substitution}".strip()
        if self.kind == FUSION and self.partners:
            return f"{'-'.join(self.partners)} fusion"
        if self.kind in WORDS:
            # WORDS[kind][0] is the human term; self.kind is an internal name
            # and "MLH1 epigenetic" is not a thing anyone writes.
            return f"{self.gene} {WORDS[self.kind][0]}".strip()
        return self.gene or self.raw

    def surface_forms(self) -> tuple[str, ...]:
        """Every spelling a paper might use for this variant.

        Measured on this corpus: expanding these rescues **12 documents across
        the whole benchmark**. It is kept because the measurement should be
        reproducible, and because reporting that it barely matters is more
        useful than quietly omitting it.
        """
        forms: set[str] = set()
        if self.kind == POINT:
            r, p, s = self.reference, self.position, self.substitution
            forms |= {
                f"{r}{p}{s}", f"p.{r}{p}{s}",
                f"{AMINO.get(r, r)}{p}{AMINO.get(s, s)}",
                f"p.{AMINO.get(r, r)}{p}{AMINO.get(s, s)}",
                f"{AMINO.get(r, r)}-{p}-{AMINO.get(s, s)}",
            }
        elif self.kind == POINT_NO_REF:
            p, s = self.position, self.substitution
            # Without the reference residue only the position and substitution
            # are known, so the forms are weaker and that is stated, not hidden.
            forms |= {f"{p}{s}", f"p.{p}{s}", f"{p}{AMINO.get(s, s)}"}
        elif self.kind == FUSION and self.partners:
            a, b = self.partners[0], self.partners[1]
            forms |= {f"{a}-{b}", f"{a}/{b}", f"{a}:{b}", f"{a}{b}"}
        elif self.kind in WORDS:
            forms |= set(WORDS[self.kind])
        return tuple(sorted(forms))


# ---------------------------------------------------------------------------

_POINT = re.compile(r"\b([ARNDCQEGHILKMFPSTWYV])(\d+)([ARNDCQEGHILKMFPSTWYV])\b")
#: The malformed shape: a position and a substituted residue, no reference.
_POINT_NO_REF = re.compile(r"\((\d+)([ARNDCQEGHILKMFPSTWYV])\)")
_FUSION = re.compile(r"\b([A-Z][A-Z0-9]{1,})[-/]([A-Z][A-Z0-9]{1,})\b")
_SYMBOL = re.compile(r"^([A-Z][A-Z0-9]*)")


def parse(gene_field: str) -> Variant:
    """Type one gene field. Never returns ``bare_gene`` for something it merely
    failed to understand — that case is ``unparsed`` and gets reported."""
    raw = (gene_field or "").strip()
    if not raw:
        raise VariantError("empty gene field; a topic may not default to one")

    symbol_match = _SYMBOL.match(raw)
    symbol = symbol_match.group(1) if symbol_match else ""
    lowered = raw.lower()

    # Order matters: the specific shapes are tried before the general ones.
    m = _POINT.search(raw)
    if m:
        return Variant(
            kind=POINT, gene=symbol, reference=m.group(1), position=m.group(2),
            substitution=m.group(3), remainder=_remainder(raw, m.group(0), symbol), raw=raw,
        )

    m = _POINT_NO_REF.search(raw)
    if m:
        return Variant(
            kind=POINT_NO_REF, gene=symbol, position=m.group(1),
            substitution=m.group(2), remainder=_remainder(raw, m.group(0), symbol), raw=raw,
        )

    for kind, words in WORDS.items():
        if any(re.search(rf"\b{w}\b", lowered) for w in words):
            partners: tuple[str, ...] = ()
            if kind == FUSION:
                fm = _FUSION.search(raw)
                if fm:
                    partners = (fm.group(1), fm.group(2))
                    symbol = fm.group(1)
            return Variant(
                kind=kind, gene=symbol, partners=partners,
                remainder=_remainder(raw, "", symbol), raw=raw,
            )

    # A bare gene symbol, possibly with nothing else at all.
    if re.fullmatch(r"[A-Z][A-Z0-9]*", raw):
        return Variant(kind=BARE_GENE, gene=raw, raw=raw)

    return Variant(kind=UNPARSED, gene=symbol, remainder=raw, raw=raw)


def _remainder(raw: str, consumed: str, symbol: str = "") -> str:
    """What the field carried beyond the gene and the variant.

    Topic 10 is `KIT (L576P), KIT amplification` and topic 15 is
    `KRAS (G12V), high tumor mutational burden`: both name a variant *and*
    something else. That something else is kept rather than discarded, so a
    later milestone can see it was there.
    """
    rest = raw.replace(consumed, "", 1)
    if symbol:
        rest = re.sub(rf"\b{re.escape(symbol)}\b", "", rest)
    return re.sub(r"[\s(),/-]+", " ", rest).strip()


def parse_all(gene_fields: dict[int, str]) -> tuple[dict[int, Variant], list[int]]:
    """Parse every topic, returning the variants and the topics left unparsed."""
    out = {n: parse(f) for n, f in gene_fields.items()}
    unparsed = sorted(n for n, v in out.items() if v.is_unparsed)
    return out, unparsed
