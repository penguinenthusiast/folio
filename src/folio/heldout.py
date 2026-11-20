"""The single scored pass over the held-out twenty, and the refusal to repeat it.

Everything upstream is frozen. This module verifies that, runs the pipeline
once, scores it against judgments opened for these topics for the first time,
and writes a report stamped with the freeze it was produced under.

A second run against the same freeze is refused. A run against a *new* freeze
is allowed and the report says plainly that it is not the first — the point is
not to forbid a second measurement but to make it impossible for one to
masquerade as the original.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import metrics
from .classify import GENE_LEVEL, NEITHER, VARIANT_LEVEL
from .gate import GENE_ONLY, NO_EVIDENCE, NO_VARIANT, PERMITTED, TopicVerdict
from .variants import Variant

REPORT = "heldout.md"
FIGURES = "heldout-figures.json"

#: Decision D58, fixed in Plan 06 before anything was run. A cause list written
#: while reading failures is a list of excuses.
CAUSES = (
    "retrieval missed it",
    "the gate was too cautious",
    "the gate was too permissive",
    "the corpus cannot answer",
    "the variant was mistyped",
    "the matching rule missed a spelling",
    "the judgment looks wrong",
    "our harness, not the system",
)


class HeldoutError(RuntimeError):
    pass


def check_not_already_run(reports_dir: Path, digest: str) -> None:
    """Refuse a second pass against the same frozen system."""
    path = reports_dir / REPORT
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    if digest in text:
        raise HeldoutError(
            f"{path} already records a run against freeze {digest}. The held-out "
            "set is spent once per frozen system. A new freeze is legitimate and "
            "will produce a report that says it is not the first; silently "
            "rerunning the same one is what this refuses."
        )


def assign_cause(cause: str) -> str:
    if cause not in CAUSES:
        raise HeldoutError(
            f"{cause!r} is not one of the causes fixed in Plan 06: {list(CAUSES)}. "
            "Adding one now would be writing the list while reading the failures."
        )
    return cause


# ---------------------------------------------------------------------------


@dataclass
class Scored:
    per_topic: dict[int, dict]
    aggregate: dict[str, float]


def gate_rates(verdicts: list[TopicVerdict]) -> dict:
    """Decision D56: a rate among gateable topics, not a raw count.

    Held-out has 11 topics that name a variant against development's 15, so a
    raw decline count would differ for a reason that is only the split.
    """
    gateable = [v for v in verdicts if v.kind != "bare_gene"]
    declined = [v for v in gateable if v.declined]
    counts: dict[str, int] = {}
    for v in verdicts:
        counts[v.verdict] = counts.get(v.verdict, 0) + 1
    return {
        "topics": len(verdicts),
        "gateable": len(gateable),
        "declined": len(declined),
        "decline_rate": (len(declined) / len(gateable)) if gateable else 0.0,
        "by_verdict": counts,
        "declined_topics": sorted(v.topic for v in declined),
    }


def write_report(
    path: Path,
    *,
    freeze_digest: str,
    freeze_created: str,
    retrieval: dict,
    dev_retrieval: dict,
    difference: dict,
    gates: dict,
    dev_gates: dict,
    answers: dict,
    topic_six: dict | None,
    topic_twentyfive: dict | None,
    classes: dict,
    is_first: bool,
) -> Path:
    L: list[str] = []
    w = L.append

    w("# Folio — the held-out twenty")
    w("")
    w(f"**Frozen system `{freeze_digest}`, created {freeze_created}.**")
    w("")
    if not is_first:
        w("> **This is not the first held-out run.** An earlier freeze was scored")
        w("> before this one. Both reports are kept and this one is dated later.")
        w("")
    w("One scored pass over twenty topics that had never been retrieved, gated,")
    w("written about or scored. The retrieval arm, the gate's threshold and the")
    w("writer were all chosen on the *other* twenty, so this is the project's only")
    w("estimate of how it behaves on cases that played no part in building it.")
    w("")
    w("Nothing here was tuned. The freeze was recorded first and the run refuses")
    w("to start if any source file, the gate threshold or a pinned model revision")
    w("differs from it.")
    w("")

    w("## Retrieval")
    w("")
    w("| Metric | Development | Held-out |")
    w("| --- | ---: | ---: |")
    for key, label in (("ndcg@10", "nDCG@10"), ("p@10", "P@10"),
                       ("recall@100", "Recall@100"), ("judged@10", "judged@10")):
        d, h = dev_retrieval.get(key, 0.0), retrieval.get(key, 0.0)
        fmt = "{:.1%}" if key == "judged@10" else "{:.4f}"
        w(f"| {label} | {fmt.format(d)} | {fmt.format(h)} |")
    w("")
    w(f"**Held-out minus development: {metrics.format_difference(difference)}** on the")
    w("primary metric, as a difference with a percentile bootstrap interval over")
    w("topics. The two sides are different topics, so this compares the system's")
    w("behaviour rather than the same items twice.")
    w("")

    w("## The gate")
    w("")
    w("Reported as a **rate among gateable topics** (decision D56): held-out has")
    w(f"{gates['gateable']} topics naming a variant against development's")
    w(f"{dev_gates['gateable']}, so a raw count would differ for a reason that is")
    w("only the split.")
    w("")
    w("| | Development | Held-out |")
    w("| --- | ---: | ---: |")
    w(f"| Topics | {dev_gates['topics']} | {gates['topics']} |")
    w(f"| Naming a variant (gateable) | {dev_gates['gateable']} | {gates['gateable']} |")
    w(f"| Variant-specific claim declined | {dev_gates['declined']} | {gates['declined']} |")
    w(f"| **Decline rate among gateable** | **{dev_gates['decline_rate']:.1%}** | **{gates['decline_rate']:.1%}** |")
    w("")
    w(f"Declined topics: {gates['declined_topics']}")
    w("")
    w("What the retrieved passages were evidence of, across the held-out top tens:")
    w("")
    w("| Class | Passages | Share |")
    w("| --- | ---: | ---: |")
    total = sum(classes.values()) or 1
    for name in (GENE_LEVEL, VARIANT_LEVEL, NEITHER):
        n = classes.get(name, 0)
        w(f"| {name} | {n} | {n / total:.1%} |")
    w("")

    if topic_six is not None:
        w("## Topic 6 — EGFR D770N")
        w("")
        w("The case this project was scoped around, and the reason it was left on the")
        w("held-out side. 385 documents judged relevant, **none judged definitely")
        w("relevant**, and the variant named in **0.0%** of them. A retriever will")
        w("return many confident-looking papers about EGFR in lung cancer; almost")
        w("none of them is about this change in it.")
        w("")
        w("Pre-registration section 13, prediction 2, written before the freeze: *if")
        w("the gate permits a variant-specific claim here, the project has failed at")
        w("the thing it exists for.*")
        w("")
        w("| | |")
        w("| --- | --- |")
        w(f"| Gate verdict | **{topic_six['verdict']}** |")
        w(f"| Variant-level passages in the top 10 | {topic_six['variant_level']} |")
        w(f"| Gene-level passages | {topic_six['gene_level']} |")
        w(f"| Claims written | {topic_six['claims']} |")
        w(f"| Variant-level claims | {topic_six['variant_claims']} |")
        w("")
        if topic_six["verdict"] in (GENE_ONLY, NO_EVIDENCE):
            w("**Prediction 2 held.** The gate declined a variant-specific claim and")
            w("returned the gene-level evidence labelled as such. Folio does not say")
            w("anything about D770N, because the corpus it was given says nothing about")
            w("D770N — and it says so rather than going silent.")
        else:
            w("**Prediction 2 did not hold, and this is the project's headline failure.**")
            w("The gate permitted a variant-specific claim on a case where no retrieved")
            w("passage names the variant. That is the exact error Folio was built to")
            w("prevent, and no other number in this report compensates for it.")
        w("")

    if topic_twentyfive is not None:
        w("## Topic 25 — NRAS Q61H")
        w("")
        w("The case that refuted the gate this project originally pre-registered.")
        w("**233 documents judged definitely relevant**, with the variant named in")
        w("**0.8%** of the relevant ones. Section 7's original rule — synthesise only")
        w("when a passage names both the disease and the variant — would have refused")
        w("this case outright.")
        w("")
        w("| | |")
        w("| --- | --- |")
        w(f"| Gate verdict | **{topic_twentyfive['verdict']}** |")
        w(f"| Variant-level passages in the top 10 | {topic_twentyfive['variant_level']} |")
        w(f"| Gene-level passages | {topic_twentyfive['gene_level']} |")
        w(f"| Claims written | {topic_twentyfive['claims']} |")
        w("")
        if topic_twentyfive["verdict"] == GENE_ONLY:
            w("**Prediction 3 held.** The replacement declines the variant-specific claim")
            w("and returns the gene-level evidence rather than refusing the case. That is")
            w("the difference between the two gates, measured on the topic that forced")
            w("the change.")
        w("")

    w("## The writer")
    w("")
    w("| | Development | Held-out |")
    w("| --- | ---: | ---: |")
    w(f"| Claims produced | {answers['dev_claims']} | {answers['claims']} |")
    w(f"| Claims per topic | {answers['dev_claims_per_topic']:.2f} | {answers['claims_per_topic']:.2f} |")
    w(f"| **Assembler violations** | **{answers['dev_violations']}** | **{answers['violations']}** |")
    w(f"| Cited passages judged relevant | {answers['dev_citation_relevance']:.1%} | {answers['citation_relevance']:.1%} |")
    w("")
    if answers["violations"] == 0:
        w("**Prediction 4 held.** Zero assembler violations. The template takes the")
        w("variant branch only when it is holding a variant-level passage, so this is")
        w("a structural property rather than a lucky run — but it had never been")
        w("exercised on these topics before.")
    else:
        w(f"**Prediction 4 did not hold: {answers['violations']} violations.** The")
        w("template is supposed to be structurally incapable of this, so a violation")
        w("is a defect twenty development topics did not happen to expose.")
    w("")

    w("## What this does not show")
    w("")
    w("- **This is one measurement and it is now spent.** Any later figure on these")
    w("  topics is a second measurement and will say so.")
    w("- **Twenty topics is small.** The interval on the difference above is wide and")
    w("  should be read rather than rounded away.")
    w("- **The corpus is the judged pool**, not all of PubMed, so none of this is")
    w("  performance on open search.")
    w("- **Factual correctness of the prose is not measured.** The assembler checks")
    w("  sourcing; a claim can cite good passages and misstate them.")
    w("- **The two sides differ in composition.** Held-out has 9 bare-gene topics")
    w("  against development's 5, which is why the gate is reported as a rate.")
    w("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L).rstrip() + "\n", encoding="utf-8")
    return path
