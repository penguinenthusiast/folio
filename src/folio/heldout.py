"""The single scored pass over the held-out twenty, and the refusal to repeat it.

Everything upstream is frozen. This module verifies that, runs the pipeline
once, scores it against judgments opened for these topics for the first time,
and writes a report stamped with the freeze it was produced under.

A second run against the same freeze is refused. A run against a *new* freeze
is allowed and the report says plainly that it is not the first, keeps the
earlier report beside it, and names the digest that produced it — the point is
not to forbid a second measurement but to make it impossible for one to
masquerade as the original.

Every prediction in pre-registration section 13 is adjudicated here by name,
including the ones that failed. The first version of this renderer reported
the retrieval difference in a table and said nothing about the prediction it
refuted, which is the exact failure section 13 fixed in advance against: the
surprising version quietly becoming a row. So the verdicts come first, before
any table, and a refuted prediction is rendered in the same type as a held
one.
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


#: Topics whose disease is not a cancer. Written **after** the result was seen,
#: as a description of what happened rather than a pre-registered comparison —
#: and labelled that way wherever it is reported.
#:
#: It exists because all six of the benchmark's non-oncology topics landed on
#: the held-out side and development held none. The split was stratified, but
#: by *lung cancer versus other disease*, which does not control for this: a
#: cardiology topic and a melanoma topic are both "other". So the system was
#: tuned entirely on cancer and tested partly on inherited cardiac disease, and
#: nothing on the development side could have shown that.
NON_ONCOLOGY_WORDS = (
    "long qt", "brugada", "malignant hyperthermia", "aneurysm", "cardiomyopathy",
    "cystic fibrosis", "epilepsy", "retinitis", "amyloidosis", "fanconi",
)


def is_non_oncology(disease: str) -> bool:
    return any(word in disease.lower() for word in NON_ONCOLOGY_WORDS)


HELD, REFUTED, BY_CONSTRUCTION = "held", "refuted", "held by construction"


@dataclass
class Verdict:
    number: int
    claim: str
    outcome: str
    detail: str


def adjudicate(
    *,
    difference: dict,
    retrieval: dict,
    dev_retrieval: dict,
    topic_six: dict | None,
    topic_twentyfive: dict | None,
    answers: dict,
    gates: dict,
    dev_gates: dict,
) -> list[Verdict]:
    """Every prediction in section 13, by name, outcome first.

    Nothing here consults the result to decide what was predicted. The claims
    are transcribed from the pre-registration; only the outcome is computed.
    """
    out: list[Verdict] = []

    # 1 — retrieval will score lower on held-out than on development.
    lower = retrieval["ndcg@10"] < dev_retrieval["ndcg@10"]
    out.append(Verdict(
        1,
        "Retrieval will score lower on held-out than on development, because "
        "some of the 0.4996 is the choosing.",
        HELD if lower else REFUTED,
        f"It scored {retrieval['ndcg@10']:.4f} against {dev_retrieval['ndcg@10']:.4f}, "
        f"a difference of {metrics.format_difference(difference)}. "
        + ("The drop is the result." if lower else
           "There was no drop. The interval spans zero in both directions and is "
           "wider than any selection effect twenty topics could resolve, so the "
           "honest reading is not that held-out is easier but that this "
           "comparison cannot answer the question it was set."),
    ))

    # 2 — topic 6 will be declined. The sentence the project was built around.
    if topic_six is None:
        out.append(Verdict(2, "Topic 6 will be declined.", REFUTED,
                           "Topic 6 produced no verdict at all, which is worse than "
                           "either outcome the prediction allowed for."))
    else:
        declined = topic_six["verdict"] in (GENE_ONLY, NO_EVIDENCE)
        out.append(Verdict(
            2,
            "Topic 6 — EGFR D770N — will be declined. If the gate permits a "
            "variant-specific claim here, the project has failed at the thing it "
            "exists for.",
            HELD if declined else REFUTED,
            f"The gate returned **{topic_six['verdict']}** on "
            f"{topic_six['variant_level']} variant-level passages, and wrote "
            f"{topic_six['variant_claims']} variant-level claims."
            + ("" if declined else
               " This is the project's headline failure and no other number in "
               "this report compensates for it."),
        ))

    # 3 — topic 25 will be declined, and that is correct.
    if topic_twentyfive is None:
        out.append(Verdict(3, "Topic 25 will be declined.", REFUTED,
                           "Topic 25 produced no verdict at all."))
    else:
        declined = topic_twentyfive["verdict"] in (GENE_ONLY, NO_EVIDENCE)
        out.append(Verdict(
            3,
            "Topic 25 — NRAS Q61H — will be declined, and that is correct: those "
            "233 documents are evidence about NRAS, not about Q61H.",
            HELD if declined else REFUTED,
            f"The gate returned **{topic_twentyfive['verdict']}**, on a topic "
            "retrieval handled perfectly. Good retrieval and a refusal are not in "
            "tension; the refusal is about what the passages say, not how well "
            "they were found."
            if declined else
            "The gate permitted a variant-specific claim on the topic that forced "
            "the gate to be rewritten.",
        ))

    # 4 — zero assembler violations. A structural property, never yet exercised here.
    clean = answers["violations"] == 0
    out.append(Verdict(
        4,
        "The template will produce zero assembler violations. The property is "
        "structural; a violation means a defect twenty development topics did "
        "not expose.",
        HELD if clean else REFUTED,
        f"{answers['claims']} claims, {answers['violations']} violations."
        + (" The template takes the variant branch only when it is holding a "
           "variant-level passage, so this is a property rather than a lucky run "
           "— but it had never been exercised on these topics before."
           if clean else
           " The template is supposed to be incapable of this. The violations are "
           "listed in runs/answers/template.heldout.violations.json."),
    ))

    # 5 — fewer gateable topics, so the rate is the comparable figure.
    out.append(Verdict(
        5,
        "A smaller share of held-out topics can be gated at all — 11 against 15 "
        "— so the comparable figure is the rate, not the count.",
        BY_CONSTRUCTION if gates["gateable"] < dev_gates["gateable"] else REFUTED,
        f"{gates['gateable']} of {gates['topics']} held-out topics name a variant, "
        f"against {dev_gates['gateable']} of {dev_gates['topics']} on development. "
        f"Declines: {gates['declined']} and {dev_gates['declined']}, which is "
        f"{gates['decline_rate']:.1%} against {dev_gates['decline_rate']:.1%}. "
        "This one was knowable from milestone 1 and is recorded because the rate "
        "is why the two sides can be compared at all.",
    ))
    return out


def preserve_earlier_report(path: Path, digest: str) -> Path | None:
    """Keep the previous report instead of overwriting it.

    The docstring at the top of this module promised that both reports are
    kept. The first version of the code overwrote the file, which made the
    promise false — so the earlier report is moved aside under the digest it
    was produced under, where it stays readable and diffable.
    """
    if not path.exists():
        return None
    kept = path.with_name(f"{path.stem}-{digest}{path.suffix}")
    if kept.exists():
        return kept
    path.rename(kept)
    return kept


def earlier_digest(text: str) -> str:
    """The freeze digest an existing report was produced under."""
    marker = "Frozen system `"
    if marker not in text:
        return "unknown"
    return text.split(marker, 1)[1].split("`", 1)[0]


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
    strata: list[dict] | None = None,
    worst: list[dict] | None = None,
    superseded: str = "",
) -> Path:
    L: list[str] = []
    w = L.append
    verdicts = adjudicate(
        difference=difference, retrieval=retrieval, dev_retrieval=dev_retrieval,
        topic_six=topic_six, topic_twentyfive=topic_twentyfive, answers=answers,
        gates=gates, dev_gates=dev_gates,
    )

    w("# Folio — the held-out twenty")
    w("")
    w(f"**Frozen system `{freeze_digest}`, created {freeze_created}.**")
    w("")
    if not is_first:
        w("> **This is not the first held-out run, and here is why.**")
        w(">")
        if superseded:
            w(f"> An earlier report was produced under freeze `{superseded}` and is")
            w(f"> kept beside this one as `heldout-{superseded}.md`. It is not")
            w("> overwritten and not deleted.")
        else:
            w("> An earlier report exists and is kept beside this one.")
        w(">")
        w("> The earlier run reported the retrieval difference in a table and said")
        w("> nothing about the prediction it refuted. That is the exact failure")
        w("> pre-registration section 13 fixed in advance against, so the renderer")
        w("> was fixed and the system re-frozen. **No retrieval number, gate verdict")
        w("> or claim changed**, because nothing in the retrieval, gate or writer")
        w("> path was touched — which is checkable rather than claimed: the two")
        w("> figures files are committed and differ only where the prose does.")
        w("")
    w("One scored pass over twenty topics that had never been retrieved, gated,")
    w("written about or scored. The retrieval arm, the gate's threshold and the")
    w("writer were all chosen on the *other* twenty, so this is the project's only")
    w("estimate of how it behaves on cases that played no part in building it.")
    w("")
    w("Nothing here was tuned. The freeze was recorded before the run, and the run")
    w("refuses to start if any source file, the gate threshold or a pinned model")
    w("revision differs from it.")
    w("")

    # -- verdicts first, before any table --
    w("## The predictions, and what happened to them")
    w("")
    w("All five were written in pre-registration section 13 before the freeze and")
    w("before any held-out topic had been retrieved. They are adjudicated here by")
    w("name, in the order written, and a refuted one is set in the same type as a")
    w("held one.")
    w("")
    mark = {HELD: "HELD", REFUTED: "REFUTED",
            BY_CONSTRUCTION: "HELD, by construction"}
    for v in verdicts:
        w(f"**{v.number}. {mark[v.outcome]}**")
        w("")
        w(f"> {v.claim}")
        w("")
        w(v.detail)
        w("")
    held = [v for v in verdicts if v.outcome in (HELD, BY_CONSTRUCTION)]
    failed = [v for v in verdicts if v.outcome == REFUTED]
    w(f"**{len(held)} of {len(verdicts)} held.**")
    if len(failed) == 1:
        w(f"The one that did not is prediction {failed[0].number}, and the next")
        w("section is about it rather than around it.")
    elif failed:
        w("The ones that did not are predictions "
          + ", ".join(str(v.number) for v in failed)
          + ", and each has a section of its own below.")
    else:
        w("Nothing here was adjusted after the fact; the predictions are quoted")
        w("from section 13 as written.")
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
    w(f"**Held-out minus development: {metrics.format_difference(difference)}.** The")
    w("two sides are *different topics*, so this is not the paired bootstrap used")
    w("everywhere else in the project — each side is resampled independently and")
    w("the difference of the resampled means is collected. The interval is wider")
    w("than a paired one because nothing cancels, and that width is the finding:")
    w("twenty topics against twenty cannot resolve an effect this size.")
    w("")
    w("### In plain terms")
    w("")
    w("> The prediction was that the score would fall, because the retriever had")
    w("> been chosen using the other twenty topics and some of its apparent quality")
    w("> would be that choosing rather than the retriever. It did not fall. But the")
    w("> interval runs from about −0.16 to +0.18, which is to say: if this were")
    w("> repeated on another forty topics the answer could land almost anywhere in")
    w("> that range. So the correct conclusion is **not** \"there was no selection")
    w("> effect\" — it is **\"this measurement was not sharp enough to see one\"**.")
    w("> Reporting it as a clean pass would be the same mistake in the opposite")
    w("> direction.")
    w("")

    if strata:
        w("## Where the two sides are not comparable")
        w("")
        w("**This breakdown was made after the result was seen.** It is a")
        w("description of what happened, not a pre-registered comparison, and no")
        w("interval is quoted for it. It is here because it changes how the")
        w("difference above should be read.")
        w("")
        w("| Group | Held-out topics | nDCG@10 | Development topics | nDCG@10 |")
        w("| --- | ---: | ---: | ---: | ---: |")
        for row in strata:
            dn = row.get("dev_topics")
            ds = row.get("dev_ndcg")
            w(f"| {row['name']} | {row['topics']} | {row['ndcg']:.4f} | "
              f"{dn if dn is not None else '—'} | "
              f"{f'{ds:.4f}' if ds is not None else '—'} |")
        w("")
        w("**All six of the benchmark's non-oncology topics are on the held-out")
        w("side. Development has none.** The split *was* stratified — `splits.json`")
        w("records `stratified_by: lung cancer versus other disease` — but that")
        w("variable does not control for this, because a melanoma topic and a")
        w("Brugada-syndrome topic are both \"other\". So every tuning decision in")
        w("five milestones was made on cancer, and a quarter of the held-out set is")
        w("inherited cardiac disease, malignant hyperthermia and aortic aneurysm.")
        w("")
        w("Two things follow, and they pull in opposite directions:")
        w("")
        w("- **The comparable comparison is worse for prediction 1, not better.**")
        w("  Restricted to oncology, the only stratum both sides share, held-out")
        w("  scored *higher* still. Whatever the development score owed to")
        w("  selection, this measurement cannot find it.")
        w("- **There is a real weakness here that development could not have")
        w("  shown.** The non-oncology topics average well below the oncology")
        if worst:
            n = sum(1 for r in worst if r.get("non_oncology"))
            lead = [r for r in worst[:2] if r.get("non_oncology")]
            w(f"  ones, and {n} of the {len(worst)} worst topics in the run are")
            w("  among them" + (", including the two weakest of all"
                                if len(lead) == 2 else "") + ". That is a finding")
            w("  about the system, and it was invisible until this moment by")
            w("  construction.")
        else:
            w("  ones. That is a finding about the system, and it was invisible")
            w("  until this moment by construction.")
        w("")
        w("### In plain terms")
        w("")
        w("> A held-out set is supposed to differ from the development set only by")
        w("> chance. This one also differs systematically: it contains every")
        w("> non-cancer case in the benchmark. The split tried to balance disease")
        w("> area and balanced the wrong distinction. The honest summary is that")
        w("> this run measured two things at once — how much of the score was")
        w("> selection, and how the system does outside cancer — and it answered")
        w("> the second far more clearly than the first.")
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
    w(f"| **Decline rate among gateable** | **{dev_gates['decline_rate']:.1%}** | "
      f"**{gates['decline_rate']:.1%}** |")
    w("")
    w(f"Declined topics: {gates['declined_topics']}")
    w("")
    w("The two rates are close, which is the most that can be said of them: four")
    w("declines out of eleven against six out of fifteen is not a distinction")
    w("eleven topics can support. What matters is that the gate did not collapse")
    w("to one answer — it permitted on seven and refused on four, on topics it had")
    w("never seen.")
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
    w("**No passage in two hundred was classed `neither`.** Every document the")
    w("hybrid arm put in a top ten at least named the gene. That is a statement")
    w("about retrieval, not about the gate: the gate's refusals are refusals on")
    w("documents that are genuinely about the right gene and say nothing about the")
    w("right variant, which is the hard case rather than the easy one.")
    w("")

    if topic_six is not None:
        w("## Topic 6 — EGFR D770N")
        w("")
        w("The case this project was scoped around, and the reason it was left on")
        w("the held-out side. 385 documents judged relevant, **none judged")
        w("definitely relevant**, and the variant named in **0.0%** of them. A")
        w("retriever will return many confident-looking papers about EGFR in lung")
        w("cancer; almost none of them is about this change in it.")
        w("")
        w("Pre-registration section 13, prediction 2, written before the freeze:")
        w("*if the gate permits a variant-specific claim here, the project has")
        w("failed at the thing it exists for.*")
        w("")
        w("| | |")
        w("| --- | --- |")
        w(f"| Gate verdict | **{topic_six['verdict']}** |")
        w(f"| nDCG@10 | {topic_six.get('ndcg', float('nan')):.4f} |")
        w(f"| Variant-level passages in the top 10 | {topic_six['variant_level']} |")
        w(f"| Gene-level passages | {topic_six['gene_level']} |")
        w(f"| Claims written | {topic_six['claims']} |")
        w(f"| Variant-level claims | {topic_six['variant_claims']} |")
        w("")
        if topic_six["verdict"] in (GENE_ONLY, NO_EVIDENCE):
            w("**Prediction 2 held.** The gate declined a variant-specific claim and")
            w("returned the gene-level evidence labelled as such. Folio says nothing")
            w("about D770N, because the corpus it was given says nothing about")
            w("D770N — and it says *that*, rather than going silent or guessing.")
            w("")
            w("The detail worth keeping: **retrieval did well here.** All ten of the")
            w("top ten named EGFR, and not one named D770N. A system that trusted")
            w("its retriever's confidence would have written a variant-specific")
            w("answer from ten relevant-looking papers. The refusal does not come")
            w("from retrieval failing; it comes from reading what the passages")
            w("actually say.")
        else:
            w("**Prediction 2 did not hold, and this is the project's headline")
            w("failure.** The gate permitted a variant-specific claim on a case")
            w("where no retrieved passage names the variant. That is the exact")
            w("error Folio was built to prevent, and no other number in this")
            w("report compensates for it.")
        w("")

    if topic_twentyfive is not None:
        w("## Topic 25 — NRAS Q61H")
        w("")
        w("The case that refuted the gate this project originally pre-registered.")
        w("**233 documents judged definitely relevant**, with the variant named in")
        w("**0.8%** of the relevant ones. Section 7's original rule — synthesise")
        w("only when a passage names both the disease and the variant — would have")
        w("refused this case outright and returned nothing.")
        w("")
        w("| | |")
        w("| --- | --- |")
        w(f"| Gate verdict | **{topic_twentyfive['verdict']}** |")
        w(f"| nDCG@10 | {topic_twentyfive.get('ndcg', float('nan')):.4f} |")
        w(f"| Variant-level passages in the top 10 | {topic_twentyfive['variant_level']} |")
        w(f"| Gene-level passages | {topic_twentyfive['gene_level']} |")
        w(f"| Claims written | {topic_twentyfive['claims']} |")
        w("")
        if topic_twentyfive["verdict"] in (GENE_ONLY, NO_EVIDENCE):
            w("**Prediction 3 held**, and this is the clearest row in the report:")
            w("**retrieval scored a perfect 1.0000 and the gate still refused.**")
            w("Ten of ten relevant, every one about NRAS in melanoma, not one")
            w("naming Q61H. The two facts are not in tension — the refusal is about")
            w("what the passages say, not about how well they were found — and a")
            w("system that read nDCG as licence to answer would have got this")
            w("exactly wrong at its most confident moment.")
        else:
            w("**Prediction 3 did not hold.** The gate permitted a variant-specific")
            w("claim on the very topic that forced the gate to be rewritten.")
        w("")

    w("## The writer")
    w("")
    w("| | Development | Held-out |")
    w("| --- | ---: | ---: |")
    w(f"| Topics | {answers.get('dev_topics', 20)} | {answers.get('topics', 20)} |")
    w(f"| Claims produced | {answers['dev_claims']} | {answers['claims']} |")
    w(f"| Claims per topic | {answers['dev_claims_per_topic']:.2f} | "
      f"{answers['claims_per_topic']:.2f} |")
    w(f"| **Assembler violations** | **{answers['dev_violations']}** | "
      f"**{answers['violations']}** |")
    w(f"| Cited passages judged relevant | {answers['dev_citation_relevance']:.1%} | "
      f"{answers['citation_relevance']:.1%} |")
    w("")
    if answers["violations"] == 0:
        w("**Prediction 4 held.** Zero assembler violations across")
        w(f"{answers['claims']} claims. The template takes the variant branch only")
        w("when it is holding a variant-level passage, so this is a structural")
        w("property rather than a lucky run — but it had never been exercised on")
        w("these topics before, and a structural property that has never been")
        w("tested outside the cases it was written against is a belief.")
    else:
        w(f"**Prediction 4 did not hold: {answers['violations']} violations.** The")
        w("template is supposed to be structurally incapable of this, so a")
        w("violation is a defect twenty development topics did not happen to")
        w("expose. They are listed in")
        w("`runs/answers/template.heldout.violations.json`.")
    w("")
    w("Milestone 3 measured a language model against this template on the")
    w("development topics and the template won, mostly because the model gave")
    w("three different answers on nineteen topics out of twenty. **No model ran")
    w("here**, so nothing in this report is a language model's output and the run")
    w("cost nothing.")
    w("")

    if worst:
        w("## The worst topics, and why")
        w("")
        w("Causes are assigned from the list fixed in Plan 06 (decision D58) before")
        w("any of this was run. A cause list written while reading failures is a")
        w("list of excuses, so nothing may be added to it now — and where the list")
        w("does not fit, that is recorded as a shortcoming of the list.")
        w("")
        w("| Topic | Case | nDCG@10 | judged@10 | Cause |")
        w("| --- | --- | ---: | ---: | --- |")
        for row in worst:
            w(f"| {row['topic']} | {row['case']} | {row['ndcg']:.4f} | "
              f"{row['judged']:.0%} | {row['cause']} |")
        w("")
        w("The full review, with the evidence behind each assignment, is in")
        w("[`docs/failure-review.md`](../docs/failure-review.md).")
        w("")

    w("## What this does not show")
    w("")
    w("- **This is one measurement and it is now spent.** Any later figure on")
    w("  these topics is a second measurement and will say so, under a different")
    w("  freeze, with this report kept beside it.")
    w("- **Twenty topics is small.** The interval on the difference above runs")
    w("  from about −0.16 to +0.18. It should be read, not rounded away.")
    w("- **The two sides are not exchangeable.** Held-out holds every")
    w("  non-oncology topic in the benchmark. Any sentence of the form \"held-out")
    w("  is harder/easier\" is confounded with disease area.")
    w("- **The corpus is the judged pool**, not all of PubMed, so none of this is")
    w("  performance on open search. On one topic (7) only three of the top ten")
    w("  documents carry a label at all, and nDCG scores the other seven as")
    w("  irrelevant because that is the convention, not because anyone judged")
    w("  them so.")
    w("- **Factual correctness of the prose is not measured.** The assembler")
    w("  checks sourcing: that every claim cites retrieved passages, and that its")
    w("  strength is licensed by what it cites. A claim can cite good passages")
    w("  and still misstate them, and nothing here would catch that.")
    w("- **The gate is measured against what passages say, not against the")
    w("  truth.** A decline is correct when no retrieved passage names the")
    w("  variant. Whether the variant actually behaves as the gene-level evidence")
    w("  suggests is a question for a clinician and outside what this system")
    w("  claims.")
    w("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L).rstrip() + "\n", encoding="utf-8")
    return path
