"""The assembler: five checks between a writer and the page.

Both arms pass through this, which is what makes their comparison fair. A claim
that fails any check is not softened, relabelled or dropped — **the run fails**
and its trace is kept, because the violation rate is one of the numbers this
milestone exists to measure.

The checks, in the order they are cheapest to fail:

1. every citation is a passage that was actually retrieved;
2. a claim's level is licensed by what it cites;
3. a declined topic admits no variant-level claim;
4. nothing cites a passage classed "neither";
5. neither arm offers treatment advice.

Check 2 is the one the project rests on. A claim asserted about a specific
variant, citing only passages that mention the gene, is the overreach Folio was
built to prevent — and it is invisible in prose, because the sentence reads
exactly the same either way.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .classify import GENE_LEVEL, NEITHER, VARIANT_LEVEL, Verdict
from .claims import GENE, VARIANT, Answer, Claim
from .gate import GENE_ONLY, NO_EVIDENCE, PERMITTED, TopicVerdict

#: Variant's no-advice guard. Folio summarises literature for human review.
ADVICE_PATTERNS = (
    r"\bshould (?:be )?(?:receive|take|start|be treated|be given|be offered)\b",
    r"\b(?:we |I )?recommend(?:s|ed)?\b",
    r"\bis indicated for\b",
    r"\bthe patient should\b",
    r"\btreat(?:ment)? with .{0,30}\bis advised\b",
    r"\bprescrib(?:e|ed|ing)\b",
)


class AssemblyError(RuntimeError):
    """A claim the evidence does not license. The run fails; nothing is repaired."""


@dataclass(frozen=True)
class Violation:
    check: str
    topic: int
    detail: str


def _advice(text: str) -> str | None:
    for pattern in ADVICE_PATTERNS:
        m = re.search(pattern, text, re.I)
        if m:
            return m.group(0)
    return None


def check(
    answer: Answer,
    verdicts: list[Verdict],
    gate_verdict: TopicVerdict,
) -> list[Violation]:
    """Run all five checks. Returns every violation, not just the first."""
    retrieved = {v.pmid: v.label for v in verdicts}
    out: list[Violation] = []
    topic = answer.topic

    for claim in answer.claims:
        # 1 — a citation must point into the closed world the writer was given.
        unknown = [c for c in claim.cites if c not in retrieved]
        if unknown:
            out.append(Violation(
                "cites a passage that was not retrieved", topic,
                f"claim {claim.text[:48]!r} cites {unknown}, which was not among "
                f"the {len(retrieved)} passages handed to this writer",
            ))

        known = [c for c in claim.cites if c in retrieved]

        # 4 — a "neither" passage names neither the gene nor the variant.
        useless = [c for c in known if retrieved[c] == NEITHER]
        if useless:
            out.append(Violation(
                "cites a passage classed neither", topic,
                f"claim {claim.text[:48]!r} cites {useless}, which name neither "
                "the gene nor the variant and support nothing",
            ))

        # 2 — the strongest check. Strength must come from the sources.
        if claim.level == VARIANT:
            if not any(retrieved.get(c) == VARIANT_LEVEL for c in known):
                out.append(Violation(
                    "variant-level claim on gene-level sources", topic,
                    f"claim {claim.text[:48]!r} is asserted at variant level but "
                    f"every passage it cites ({known}) is "
                    f"{sorted({retrieved.get(c) for c in known})}. A claim may not "
                    "be stronger than the evidence under it.",
                ))

            # 3 — and the gate already said no, upstream.
            if gate_verdict.verdict in (GENE_ONLY, NO_EVIDENCE):
                out.append(Violation(
                    "variant-level claim on a declined topic", topic,
                    f"the gate returned {gate_verdict.verdict!r} for this topic, so "
                    f"no variant-level claim is permitted; {claim.text[:48]!r} is one",
                ))

        # 5 — no treatment advice, from either arm.
        hit = _advice(claim.text)
        if hit:
            out.append(Violation(
                "treatment advice", topic,
                f"claim {claim.text[:48]!r} reads as advice ({hit!r}); Folio "
                "summarises published literature for human review",
            ))

    if answer.note:
        hit = _advice(answer.note)
        if hit:
            out.append(Violation("treatment advice in the note", topic, repr(hit)))

    return out


def assemble(
    answer: Answer, verdicts: list[Verdict], gate_verdict: TopicVerdict, *, strict: bool = True
) -> tuple[Answer, list[Violation]]:
    """Check an answer. With ``strict``, a violation raises rather than returning.

    The template arm runs strict, because it should be structurally incapable of
    violating anything and a violation there is a defect in this project. The
    model arm runs non-strict, because its violation rate is a measurement.
    """
    violations = check(answer, verdicts, gate_verdict)
    if violations and strict:
        raise AssemblyError(
            f"topic {answer.topic}, arm {answer.arm}: "
            + "; ".join(f"{v.check}: {v.detail}" for v in violations)
        )
    return answer, violations


def render(answer: Answer, verdicts: list[Verdict]) -> str:
    """Compose prose from claims that already passed. Never the other way round."""
    label = {v.pmid: v.label for v in verdicts}
    lines: list[str] = []
    for claim in answer.claims:
        strength = (
            "About this variant" if claim.level == VARIANT else "About this gene"
        )
        cites = ", ".join(
            f"PMID {c}" + ("" if label.get(c) == VARIANT_LEVEL else " (gene-level)")
            for c in claim.cites
        )
        lines.append(f"{strength}: {claim.text} [{cites}]")
    if answer.note:
        lines.append(f"Note: {answer.note}")
    return "\n".join(lines)
