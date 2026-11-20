# Folio — the held-out twenty

**Frozen system `5bd1b588bbf09f9c`, created 2026-11-20.**

> **This is not the first held-out run, and here is why.**
>
> An earlier report was produced under freeze `567ba3d8f5b9676e` and is
> kept beside this one as `heldout-567ba3d8f5b9676e.md`. It is not
> overwritten and not deleted.
>
> The earlier run reported the retrieval difference in a table and said
> nothing about the prediction it refuted. That is the exact failure
> pre-registration section 13 fixed in advance against, so the renderer
> was fixed and the system re-frozen. **No retrieval number, gate verdict
> or claim changed**, because nothing in the retrieval, gate or writer
> path was touched — which is checkable rather than claimed: the two
> figures files are committed and differ only where the prose does.

One scored pass over twenty topics that had never been retrieved, gated,
written about or scored. The retrieval arm, the gate's threshold and the
writer were all chosen on the *other* twenty, so this is the project's only
estimate of how it behaves on cases that played no part in building it.

Nothing here was tuned. The freeze was recorded before the run, and the run
refuses to start if any source file, the gate threshold or a pinned model
revision differs from it.

## The predictions, and what happened to them

All five were written in pre-registration section 13 before the freeze and
before any held-out topic had been retrieved. They are adjudicated here by
name, in the order written, and a refuted one is set in the same type as a
held one.

**1. REFUTED**

> Retrieval will score lower on held-out than on development, because some of the 0.4996 is the choosing.

It scored 0.5117 against 0.4996, a difference of +0.0122 (95% CI -0.1566, +0.1834). There was no drop. The interval spans zero in both directions and is wider than any selection effect twenty topics could resolve, so the honest reading is not that held-out is easier but that this comparison cannot answer the question it was set.

**2. HELD**

> Topic 6 — EGFR D770N — will be declined. If the gate permits a variant-specific claim here, the project has failed at the thing it exists for.

The gate returned **gene-level evidence only** on 0 variant-level passages, and wrote 0 variant-level claims.

**3. HELD**

> Topic 25 — NRAS Q61H — will be declined, and that is correct: those 233 documents are evidence about NRAS, not about Q61H.

The gate returned **gene-level evidence only**, on a topic retrieval handled perfectly. Good retrieval and a refusal are not in tension; the refusal is about what the passages say, not how well they were found.

**4. HELD**

> The template will produce zero assembler violations. The property is structural; a violation means a defect twenty development topics did not expose.

26 claims, 0 violations. The template takes the variant branch only when it is holding a variant-level passage, so this is a property rather than a lucky run — but it had never been exercised on these topics before.

**5. HELD, by construction**

> A smaller share of held-out topics can be gated at all — 11 against 15 — so the comparable figure is the rate, not the count.

11 of 20 held-out topics name a variant, against 15 of 20 on development. Declines: 4 and 6, which is 36.4% against 40.0%. This one was knowable from milestone 1 and is recorded because the rate is why the two sides can be compared at all.

**4 of 5 held.**
The one that did not is prediction 1, and the next
section is about it rather than around it.

## Retrieval

| Metric | Development | Held-out |
| --- | ---: | ---: |
| nDCG@10 | 0.4996 | 0.5117 |
| P@10 | 0.5950 | 0.5500 |
| Recall@100 | 0.4419 | 0.4174 |
| judged@10 | 99.5% | 94.0% |

**Held-out minus development: +0.0122 (95% CI -0.1566, +0.1834).** The
two sides are *different topics*, so this is not the paired bootstrap used
everywhere else in the project — each side is resampled independently and
the difference of the resampled means is collected. The interval is wider
than a paired one because nothing cancels, and that width is the finding:
twenty topics against twenty cannot resolve an effect this size.

### In plain terms

> The prediction was that the score would fall, because the retriever had
> been chosen using the other twenty topics and some of its apparent quality
> would be that choosing rather than the retriever. It did not fall. But the
> interval runs from about −0.16 to +0.18, which is to say: if this were
> repeated on another forty topics the answer could land almost anywhere in
> that range. So the correct conclusion is **not** "there was no selection
> effect" — it is **"this measurement was not sharp enough to see one"**.
> Reporting it as a clean pass would be the same mistake in the opposite
> direction.

## Where the two sides are not comparable

**This breakdown was made after the result was seen.** It is a
description of what happened, not a pre-registered comparison, and no
interval is quoted for it. It is here because it changes how the
difference above should be read.

| Group | Held-out topics | nDCG@10 | Development topics | nDCG@10 |
| --- | ---: | ---: | ---: | ---: |
| Oncology | 14 | 0.5767 | 20 | 0.4996 |
| Not oncology | 6 | 0.3602 | 0 | — |
| Names a variant | 11 | 0.5264 | — | — |
| Bare gene | 9 | 0.4938 | — | — |

**All six of the benchmark's non-oncology topics are on the held-out
side. Development has none.** The split *was* stratified — `splits.json`
records `stratified_by: lung cancer versus other disease` — but that
variable does not control for this, because a melanoma topic and a
Brugada-syndrome topic are both "other". So every tuning decision in
five milestones was made on cancer, and a quarter of the held-out set is
inherited cardiac disease, malignant hyperthermia and aortic aneurysm.

Two things follow, and they pull in opposite directions:

- **The comparable comparison is worse for prediction 1, not better.**
  Restricted to oncology, the only stratum both sides share, held-out
  scored *higher* still. Whatever the development score owed to
  selection, this measurement cannot find it.
- **There is a real weakness here that development could not have
  shown.** The non-oncology topics average well below the oncology
  ones, and 3 of the 6 worst topics in the run are
  among them, including the two weakest of all. That is a finding
  about the system, and it was invisible until this moment by
  construction.

### In plain terms

> A held-out set is supposed to differ from the development set only by
> chance. This one also differs systematically: it contains every
> non-cancer case in the benchmark. The split tried to balance disease
> area and balanced the wrong distinction. The honest summary is that
> this run measured two things at once — how much of the score was
> selection, and how the system does outside cancer — and it answered
> the second far more clearly than the first.

## The gate

Reported as a **rate among gateable topics** (decision D56): held-out has
11 topics naming a variant against development's
15, so a raw count would differ for a reason that is
only the split.

| | Development | Held-out |
| --- | ---: | ---: |
| Topics | 20 | 20 |
| Naming a variant (gateable) | 15 | 11 |
| Variant-specific claim declined | 6 | 4 |
| **Decline rate among gateable** | **40.0%** | **36.4%** |

Declined topics: [3, 6, 10, 25]

The two rates are close, which is the most that can be said of them: four
declines out of eleven against six out of fifteen is not a distinction
eleven topics can support. What matters is that the gate did not collapse
to one answer — it permitted on seven and refused on four, on topics it had
never seen.

What the retrieved passages were evidence of, across the held-out top tens:

| Class | Passages | Share |
| --- | ---: | ---: |
| gene-level | 170 | 85.0% |
| variant-level | 30 | 15.0% |
| neither | 0 | 0.0% |

**No passage in two hundred was classed `neither`.** Every document the
hybrid arm put in a top ten at least named the gene. That is a statement
about retrieval, not about the gate: the gate's refusals are refusals on
documents that are genuinely about the right gene and say nothing about the
right variant, which is the hard case rather than the easy one.

## Topic 6 — EGFR D770N

The case this project was scoped around, and the reason it was left on
the held-out side. 385 documents judged relevant, **none judged
definitely relevant**, and the variant named in **0.0%** of them. A
retriever will return many confident-looking papers about EGFR in lung
cancer; almost none of them is about this change in it.

Pre-registration section 13, prediction 2, written before the freeze:
*if the gate permits a variant-specific claim here, the project has
failed at the thing it exists for.*

| | |
| --- | --- |
| Gate verdict | **gene-level evidence only** |
| nDCG@10 | 0.6217 |
| Variant-level passages in the top 10 | 0 |
| Gene-level passages | 10 |
| Claims written | 1 |
| Variant-level claims | 0 |

**Prediction 2 held.** The gate declined a variant-specific claim and
returned the gene-level evidence labelled as such. Folio says nothing
about D770N, because the corpus it was given says nothing about
D770N — and it says *that*, rather than going silent or guessing.

The detail worth keeping: **retrieval did well here.** All ten of the
top ten named EGFR, and not one named D770N. A system that trusted
its retriever's confidence would have written a variant-specific
answer from ten relevant-looking papers. The refusal does not come
from retrieval failing; it comes from reading what the passages
actually say.

## Topic 25 — NRAS Q61H

The case that refuted the gate this project originally pre-registered.
**233 documents judged definitely relevant**, with the variant named in
**0.8%** of the relevant ones. Section 7's original rule — synthesise
only when a passage names both the disease and the variant — would have
refused this case outright and returned nothing.

| | |
| --- | --- |
| Gate verdict | **gene-level evidence only** |
| nDCG@10 | 1.0000 |
| Variant-level passages in the top 10 | 0 |
| Gene-level passages | 10 |
| Claims written | 1 |

**Prediction 3 held**, and this is the clearest row in the report:
**retrieval scored a perfect 1.0000 and the gate still refused.**
Ten of ten relevant, every one about NRAS in melanoma, not one
naming Q61H. The two facts are not in tension — the refusal is about
what the passages say, not about how well they were found — and a
system that read nDCG as licence to answer would have got this
exactly wrong at its most confident moment.

## The writer

| | Development | Held-out |
| --- | ---: | ---: |
| Topics | 20 | 20 |
| Claims produced | 29 | 26 |
| Claims per topic | 1.45 | 1.30 |
| **Assembler violations** | **0** | **0** |
| Cited passages judged relevant | 58.0% | 62.9% |

**Prediction 4 held.** Zero assembler violations across
26 claims. The template takes the variant branch only
when it is holding a variant-level passage, so this is a structural
property rather than a lucky run — but it had never been exercised on
these topics before, and a structural property that has never been
tested outside the cases it was written against is a belief.

Milestone 3 measured a language model against this template on the
development topics and the template won, mostly because the model gave
three different answers on nineteen topics out of twenty. **No model ran
here**, so nothing in this report is a language model's output and the run
cost nothing.

## The worst topics, and why

Causes are assigned from the list fixed in Plan 06 (decision D58) before
any of this was run. A cause list written while reading failures is a
list of excuses, so nothing may be added to it now — and where the list
does not fit, that is recorded as a shortcoming of the list.

| Topic | Case | nDCG@10 | judged@10 | Cause |
| --- | --- | ---: | ---: | --- |
| 40 | malignant hyperthermia / RYR1 | 0.0793 | 100% | retrieval missed it |
| 33 | long QT syndrome / KCNQ1 | 0.1312 | 100% | retrieval missed it |
| 7 | non-small cell lung cancer / EGFR (T790M) | 0.1864 | 30% | our harness, not the system |
| 3 | prostate cancer / ATM deletion | 0.2141 | 100% | retrieval missed it |
| 31 | aortic aneurysm / ACTA2 | 0.2499 | 100% | retrieval missed it |
| 10 | mucosal melanoma / KIT (L576P), KIT amplification | 0.2967 | 100% | retrieval missed it |

The full review, with the evidence behind each assignment, is in
[`docs/failure-review.md`](../docs/failure-review.md).

## What this does not show

- **This is one measurement and it is now spent.** Any later figure on
  these topics is a second measurement and will say so, under a different
  freeze, with this report kept beside it.
- **Twenty topics is small.** The interval on the difference above runs
  from about −0.16 to +0.18. It should be read, not rounded away.
- **The two sides are not exchangeable.** Held-out holds every
  non-oncology topic in the benchmark. Any sentence of the form "held-out
  is harder/easier" is confounded with disease area.
- **The corpus is the judged pool**, not all of PubMed, so none of this is
  performance on open search. On one topic (7) only three of the top ten
  documents carry a label at all, and nDCG scores the other seven as
  irrelevant because that is the convention, not because anyone judged
  them so.
- **Factual correctness of the prose is not measured.** The assembler
  checks sourcing: that every claim cites retrieved passages, and that its
  strength is licensed by what it cites. A claim can cite good passages
  and still misstate them, and nothing here would catch that.
- **The gate is measured against what passages say, not against the
  truth.** A decline is correct when no retrieved passage names the
  variant. Whether the variant actually behaves as the gene-level evidence
  suggests is a question for a clinician and outside what this system
  claims.
