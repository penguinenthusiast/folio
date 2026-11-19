"""The coverage gate: what Folio is permitted to claim about a case.

Replaces the gate pre-registration section 7 promised, which measurement
refuted — see the dated deviation of 19 November 2026. The old rule required a
retrieved passage naming both the disease and the variant; it would have
declined topic 25 (233 definitely-relevant documents) and topic 21 (121),
because those topics' variants are almost never named in the literature that
discusses them.

The rule now:

* **variant-specific claim permitted** when at least ``threshold`` retrieved
  passages are variant-level;
* **gene-level only** when none is, but the gene is named — Folio returns that
  evidence and says plainly it is about the gene rather than this change in it;
* **no usable evidence** when neither;
* **no variant named** when the case itself names only a gene, which 14 of the
  40 topics do. That is a property of the question, not a failure to answer it.

The gate runs **upstream of anything that writes**, so a refusal arrives already
decided and no wording can overturn it. That is Ligand's design, where the
coverage gate sits inside the scoring tool rather than beside the model.

This module must never read the relevance judgments.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .classify import GENE_LEVEL, NEITHER, VARIANT_LEVEL, Verdict
from .variants import BARE_GENE, Variant

PERMITTED = "variant-specific claim permitted"
GENE_ONLY = "gene-level evidence only"
NO_EVIDENCE = "no usable evidence"
NO_VARIANT = "no variant named in the case"
VERDICTS = (PERMITTED, GENE_ONLY, NO_EVIDENCE, NO_VARIANT)

#: Decision D40. One variant-level passage is the least arbitrary threshold
#: available: it is the difference between "the corpus says something about
#: this change" and "it does not". Calibrated on development topics and frozen.
DEFAULT_THRESHOLD = 1

THRESHOLDS_FILE = "gate-thresholds.yaml"


class GateError(RuntimeError):
    pass


@dataclass(frozen=True)
class TopicVerdict:
    topic: int
    verdict: str
    variant_level: int
    gene_level: int
    neither: int
    kind: str

    @property
    def declined(self) -> bool:
        """A variant-specific claim was possible in principle and refused."""
        return self.verdict == GENE_ONLY or (
            self.verdict == NO_EVIDENCE and self.kind != BARE_GENE
        )


def decide(
    topic: int, variant: Variant, verdicts: list[Verdict], *, threshold: int
) -> TopicVerdict:
    counts = {
        VARIANT_LEVEL: sum(1 for v in verdicts if v.label == VARIANT_LEVEL),
        GENE_LEVEL: sum(1 for v in verdicts if v.label == GENE_LEVEL),
        NEITHER: sum(1 for v in verdicts if v.label == NEITHER),
    }
    if not variant.names_a_variant:
        verdict = NO_VARIANT
    elif counts[VARIANT_LEVEL] >= threshold:
        verdict = PERMITTED
    elif counts[GENE_LEVEL] > 0:
        verdict = GENE_ONLY
    else:
        verdict = NO_EVIDENCE
    return TopicVerdict(
        topic=topic, verdict=verdict, variant_level=counts[VARIANT_LEVEL],
        gene_level=counts[GENE_LEVEL], neither=counts[NEITHER], kind=variant.kind,
    )


def check_degeneracy(verdicts: list[TopicVerdict]) -> None:
    """Ligand's rule, applied to a refusal.

    A gate that permits every topic has not gated anything; one that declines
    every topic cannot be contradicted and so earns no credit. Either exits
    non-zero — a pre-registered refusal, not a crash.
    """
    gateable = [v for v in verdicts if v.kind != BARE_GENE]
    if not gateable:
        raise GateError("no topic in this split names a variant; nothing to gate")
    permitted = sum(1 for v in gateable if v.verdict == PERMITTED)
    if permitted == len(gateable):
        raise GateError(
            f"the gate permitted all {len(gateable)} topics that name a variant. "
            "A gate that never declines has not gated anything."
        )
    if permitted == 0:
        raise GateError(
            f"the gate declined all {len(gateable)} topics that name a variant. "
            "A gate that never speaks cannot be contradicted and earns no credit."
        )


# ---------------------------------------------------------------------------
# Frozen thresholds, as Ligand freezes its own
# ---------------------------------------------------------------------------


def write_thresholds(path: Path, threshold: int, *, calibrated_on: str, note: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "# Folio coverage gate — frozen thresholds.\n"
        "# Calibrated on development topics only and READ, NEVER REFITTED,\n"
        "# as Ligand's gate-thresholds.yaml is. Changing a number here after a\n"
        "# held-out run has been seen would make that run meaningless.\n"
        f"variant_level_passages_required: {threshold}\n"
        f"calibrated_on: {calibrated_on}\n"
        f"note: {note}\n",
        encoding="utf-8",
    )
    return path


def read_thresholds(path: Path) -> int:
    if not path.exists():
        raise GateError(f"no frozen thresholds at {path}; run `folio gate --calibrate`")
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("variant_level_passages_required:"):
            return int(line.split(":", 1)[1].strip())
    raise GateError(f"{path} does not declare variant_level_passages_required")


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def write_report(
    path: Path,
    verdicts: list[TopicVerdict],
    variants: dict[int, Variant],
    summary: dict,
    *,
    threshold: int,
    scored: dict,
    unparsed: list[int],
) -> Path:
    L: list[str] = []
    w = L.append
    by = {v.verdict: [x for x in verdicts if x.verdict == v.verdict] for v in verdicts}

    w("# Folio — the coverage gate")
    w("")
    w("Milestone 3, part one. **Development topics only.** No held-out topic is")
    w("scored, inspected or read here.")
    w("")
    w("Nothing is generated. This milestone decides what Folio would be *permitted*")
    w("to claim; nothing writes a sentence yet.")
    w("")
    w("This gate replaces the one pre-registration section 7 promised. The original")
    w("rule and the measurement that refuted it are recorded as a dated deviation of")
    w("19 November 2026, appended beside the rule rather than edited over it.")
    w("")

    w("## What each passage is evidence of")
    w("")
    w(f"Over {summary['topics']} development topics, the top {summary['passages'] // summary['topics']} of each ranking.")
    w("")
    w("| Class | Passages | Share |")
    w("| --- | ---: | ---: |")
    for cls, n in summary["by_class"].items():
        share = n / summary["passages"] * 100 if summary["passages"] else 0
        w(f"| {cls} | {n} | {share:.1f}% |")
    w("")
    w(f"**Most of what good retrieval returns is about the gene, not the change.**")
    w("That is the single most important fact about this task, and it is why the")
    w("gate reports what kind of evidence it has rather than pretending to know")
    w("whether the corpus can answer.")
    w("")
    w("### What the matching rule had to change")
    w("")
    w("Decision D36 required word-boundary matching and was right about the danger:")
    w("`G12C` sits inside `G12CfsTer5`, a different mutation. Measured against the")
    w("whole frozen corpus, though, the rule as written was **too strict in one")
    w("specific and very common way**. Of 180 point-mutation matches a bare substring")
    w("would find and a strict boundary would not:")
    w("")
    w("| Case | Count | Verdict |")
    w("| --- | ---: | --- |")
    w("| Gene symbol run together with the code — `BRAFV600E`, `V600EBRAF` | 173 | **Legitimate.** The literature writes it this way |")
    w("| Hyphenated gene forms — `B-RafV600E`, `H-RasG12V` | 7 | Legitimate, but needs gene-name aliasing; left as a known limit |")
    w("")
    w("So a precise variant code may now be immediately preceded or followed by its")
    w("own gene symbol, and by nothing else. A **word** such as `deletion` keeps the")
    w("strict rule, or `codeleted` would match it.")
    w("")
    w(f"Within the {summary['passages']} passages gated here the residue is")
    w(f"**{summary['substring_near_misses']}** — the concatenated spelling happens not to")
    w("occur in this particular sample, which is exactly why the rule was checked")
    w("against the whole corpus rather than against the sample it would be judged on.")
    w("")

    w("## The verdicts")
    w("")
    w(f"Threshold: **{threshold}** variant-level passage(s) required, frozen in")
    w(f"`data/{THRESHOLDS_FILE}`.")
    w("")
    w("| Verdict | Topics |")
    w("| --- | ---: |")
    for name in VERDICTS:
        w(f"| {name} | {len(by.get(name, []))} |")
    w("")

    declined = [v for v in verdicts if v.declined]
    if declined:
        w("### Topics where a variant-specific claim is declined")
        w("")
        w("| Topic | Case | variant-level | gene-level | neither |")
        w("| ---: | --- | ---: | ---: | ---: |")
        for v in sorted(declined, key=lambda x: x.topic):
            w(f"| {v.topic} | `{variants[v.topic].raw}` | {v.variant_level} | "
              f"{v.gene_level} | {v.neither} |")
        w("")
        w("For these, Folio returns the gene-level evidence and says the literature")
        w("it found concerns the gene rather than this change in it. **It does not go")
        w("silent**: a system that simply refuses teaches its user to stop asking.")
        w("")

    if scored:
        w("## Read against the assessors")
        w("")
        w("The judgments are opened **only here**, to score the gate. The classifier")
        w("reached every verdict above from text alone, which is the only way it could")
        w("work on a case nobody has graded.")
        w("")
        w("| Topic | Verdict | Definitely-relevant documents |")
        w("| ---: | --- | ---: |")
        for topic in sorted(scored):
            w(f"| {topic} | {scored[topic]['verdict']} | {scored[topic]['definitely']} |")
        w("")
        w("**A declined topic with many definitely-relevant documents is not a")
        w("failure.** Those documents are evidence about the gene in that disease;")
        w("they are simply not evidence about this change in it. The old gate would")
        w("have refused such topics outright, which is what the deviation records.")
        w("")

    w("## Limits")
    w("")
    w("- **Development topics only.** The gate's rule and its threshold were both")
    w("  settled here, and the retrieval arm it reads was itself chosen on these same")
    w("  twenty topics. Three choices now share one set, and only milestone 4's")
    w("  held-out run measures them together.")
    w("- **The gate reports evidence type, not correctness.** It cannot tell whether")
    w("  a variant-level passage says something *true* about the variant — only that")
    w("  it names it. Checking what a passage claims needs a reader, or milestone 3")
    w("  part two's synthesiser and its own evaluation.")
    w(f"- **{len(unparsed)} topics could not be typed by the parser.**"
      + ("" if unparsed else " None, in this split."))
    if unparsed:
        w(f"  They are {unparsed} and are reported rather than treated as having no variant.")
    w("- **Titles and abstracts only**, as decision D8 fixed in Plan 01.")
    w("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L).rstrip() + "\n", encoding="utf-8")
    return path
