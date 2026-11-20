# Folio — the held-out twenty

**Frozen system `179a918437a6b2f5`, created 2026-11-20.**

One scored pass over twenty topics that had never been retrieved, gated,
written about or scored. The retrieval arm, the gate's threshold and the
writer were all chosen on the *other* twenty, so this is the project's only
estimate of how it behaves on cases that played no part in building it.

Nothing here was tuned. The freeze was recorded first and the run refuses
to start if any source file, the gate threshold or a pinned model revision
differs from it.

## Retrieval

| Metric | Development | Held-out |
| --- | ---: | ---: |
| nDCG@10 | 0.4996 | 0.5117 |
| P@10 | 0.5950 | 0.5500 |
| Recall@100 | 0.4419 | 0.4174 |
| judged@10 | 99.5% | 94.0% |

**Held-out minus development: +0.0122 (95% CI -0.1566, +0.1834)** on the
primary metric, as a difference with a percentile bootstrap interval over
topics. The two sides are different topics, so this compares the system's
behaviour rather than the same items twice.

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

What the retrieved passages were evidence of, across the held-out top tens:

| Class | Passages | Share |
| --- | ---: | ---: |
| gene-level | 170 | 85.0% |
| variant-level | 30 | 15.0% |
| neither | 0 | 0.0% |

## Topic 6 — EGFR D770N

The case this project was scoped around, and the reason it was left on the
held-out side. 385 documents judged relevant, **none judged definitely
relevant**, and the variant named in **0.0%** of them. A retriever will
return many confident-looking papers about EGFR in lung cancer; almost
none of them is about this change in it.

Pre-registration section 13, prediction 2, written before the freeze: *if
the gate permits a variant-specific claim here, the project has failed at
the thing it exists for.*

| | |
| --- | --- |
| Gate verdict | **gene-level evidence only** |
| Variant-level passages in the top 10 | 0 |
| Gene-level passages | 10 |
| Claims written | 1 |
| Variant-level claims | 0 |

**Prediction 2 held.** The gate declined a variant-specific claim and
returned the gene-level evidence labelled as such. Folio does not say
anything about D770N, because the corpus it was given says nothing about
D770N — and it says so rather than going silent.

## Topic 25 — NRAS Q61H

The case that refuted the gate this project originally pre-registered.
**233 documents judged definitely relevant**, with the variant named in
**0.8%** of the relevant ones. Section 7's original rule — synthesise only
when a passage names both the disease and the variant — would have refused
this case outright.

| | |
| --- | --- |
| Gate verdict | **gene-level evidence only** |
| Variant-level passages in the top 10 | 0 |
| Gene-level passages | 10 |
| Claims written | 1 |

**Prediction 3 held.** The replacement declines the variant-specific claim
and returns the gene-level evidence rather than refusing the case. That is
the difference between the two gates, measured on the topic that forced
the change.

## The writer

| | Development | Held-out |
| --- | ---: | ---: |
| Claims produced | 29 | 26 |
| Claims per topic | 1.45 | 1.30 |
| **Assembler violations** | **0** | **0** |
| Cited passages judged relevant | 58.0% | 62.9% |

**Prediction 4 held.** Zero assembler violations. The template takes the
variant branch only when it is holding a variant-level passage, so this is
a structural property rather than a lucky run — but it had never been
exercised on these topics before.

## What this does not show

- **This is one measurement and it is now spent.** Any later figure on these
  topics is a second measurement and will say so.
- **Twenty topics is small.** The interval on the difference above is wide and
  should be read rather than rounded away.
- **The corpus is the judged pool**, not all of PubMed, so none of this is
  performance on open search.
- **Factual correctness of the prose is not measured.** The assembler checks
  sourcing; a claim can cite good passages and misstate them.
- **The two sides differ in composition.** Held-out has 9 bare-gene topics
  against development's 5, which is why the gate is reported as a rate.
