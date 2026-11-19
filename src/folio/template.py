"""The template writer: the bar, with no model in it.

It composes claims mechanically from the gate's classification. It is free,
instant, deterministic, and **structurally incapable of violating the
assembler** — it only ever asserts a variant-level claim when it is holding a
variant-level passage, because that is the branch it takes.

That last property is the point. The language model in `synth.py` has to beat
this, and "beat" has been defined in the pre-registration before either exists:
matching it is losing, because this one costs nothing and cannot invent.
"""

from __future__ import annotations

from .claims import GENE, VARIANT, Answer, Claim
from .classify import GENE_LEVEL, NEITHER, VARIANT_LEVEL, Verdict
from .gate import GENE_ONLY, NO_EVIDENCE, NO_VARIANT, PERMITTED, TopicVerdict
from .variants import Variant

ARM = "template"

#: How many passages one claim cites. Enough to show corroboration, few enough
#: that a reader can actually check them.
CITES_PER_CLAIM = 3


def write(
    topic: int, variant: Variant, verdicts: list[Verdict], gate_verdict: TopicVerdict
) -> Answer:
    by_label: dict[str, list[str]] = {VARIANT_LEVEL: [], GENE_LEVEL: [], NEITHER: []}
    for v in verdicts:
        by_label.setdefault(v.label, []).append(v.pmid)

    variant_passages = by_label[VARIANT_LEVEL][:CITES_PER_CLAIM]
    gene_passages = by_label[GENE_LEVEL][:CITES_PER_CLAIM]
    claims: list[Claim] = []
    note = ""

    named = variant.display

    if gate_verdict.verdict == PERMITTED and variant_passages:
        claims.append(Claim(
            text=(
                f"Retrieved literature names {named} directly; "
                f"{len(by_label[VARIANT_LEVEL])} of the {len(verdicts)} passages "
                "examined mention it."
            ),
            level=VARIANT,
            cites=tuple(variant_passages),
        ))
        if gene_passages:
            claims.append(Claim(
                text=(
                    f"Further passages discuss {variant.gene} in this disease "
                    "without naming the specific change."
                ),
                level=GENE,
                cites=tuple(gene_passages),
            ))

    elif gate_verdict.verdict == GENE_ONLY and gene_passages:
        claims.append(Claim(
            text=(
                f"No retrieved passage names {named}. The literature found "
                f"concerns {variant.gene} in this disease rather than this "
                "specific change in it."
            ),
            level=GENE,
            cites=tuple(gene_passages),
        ))
        note = (
            f"Folio declines a claim specific to {named}: of the "
            f"{len(verdicts)} passages retrieved, none names it. "
            f"{len(by_label[GENE_LEVEL])} discuss the gene."
        )

    elif gate_verdict.verdict == NO_VARIANT and gene_passages:
        claims.append(Claim(
            text=(
                f"The case names {variant.gene} without a specific variant, and "
                "the retrieved literature discusses the gene in this disease."
            ),
            level=GENE,
            cites=tuple(gene_passages),
        ))
        note = "No variant was named in the case, so no variant-specific claim applies."

    else:
        note = (
            f"Folio has nothing to say about this case: of the {len(verdicts)} "
            "passages retrieved, none names the gene or the variant."
        )

    return Answer(topic=topic, arm=ARM, claims=tuple(claims), note=note, cost_usd=0.0)
