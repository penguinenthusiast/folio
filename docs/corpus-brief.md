# Folio — corpus brief

Scope for the whole project, written in milestone 1 and fixed by
[Plan 01](plans/plan-01-corpus-audit.html), approved 18 November 2026.

## The question Folio answers

Given one precision-oncology case — a disease, a gene variant and a patient's age
and sex — **what does the published literature support, and where does it not?**

## The promise

> Folio retrieves published abstracts for one precision-oncology case from a frozen,
> dated corpus and ranks them. It reports retrieval quality against relevance
> judgments **it did not write**, never against its own labels. Every claim it
> states must point at a passage it actually retrieved, and it declines to
> synthesise at all when nothing it retrieved names both the disease and the
> variant. It reports recall beside the ceiling the judgments allow, never as
> though the ceiling were 100%.

Folio is a research tool. It summarises published literature for human review and
does not recommend treatment.

## The benchmark

**TREC Precision Medicine 2019**, abstracts task. Decision D1, settled by
measurement on 18 November 2026 rather than by preference.

| | |
| --- | --- |
| Topics | 40, each `<disease>` + `<gene>` + `<demographic>` |
| Judgments | 18,316 topic–document pairs |
| Judged documents | 14,103 unique PubMed records |
| Label scale | 0 not relevant · 1 partially relevant · 2 definitely relevant |
| Source of labels | NIST assessors, 2019 |
| Access | `trec.nist.gov/data/precmed/` and NCBI E-utilities — no account, no key |

The topics span 29 diseases and 38 genes. Four concern lung cancer, so the thread
that runs through Variant and Ligand appears here without the project being confined
to it.

### Why this benchmark and not one we wrote

Variant's README discloses that its held-out labels "were written by a subagent of
the same model family that built the system, so their errors could be correlated
with its own." That caveat appears in every project in this portfolio. The TREC
judgments were made by people with no connection to this work, years before it
existed, which removes the caveat instead of restating it.

## What is in scope

- **Titles and abstracts only.** One record per judged PMID.
- **Ranking the judged pool.** Folio ranks the 14,103 documents the assessors
  actually looked at. It does not search all of PubMed.
- **One language**, English, as the benchmark supplies it.

## What is out of scope

- **Full text and tables** (decision D8). Only 15% of the judged documents are in
  the PMC open-access subset, so a full-text route would cover a shifting sixth of
  the corpus and make every comparison ambiguous.
- **Scoring an individual patient.** Folio ranks literature; it does not estimate
  anything about a person.
- **Treatment recommendations** of any kind.
- **Live search.** Everything reads the frozen snapshot. A result that changes
  because PubMed changed is not a result.

## What Folio refuses, and why it is a new refusal

| Project | The refusal |
| --- | --- |
| Ligand | The *compound* is outside the chemistry it measured |
| Variant | No *record* supports the claim, or the input is doubted |
| Cohort Atlas | Too few observed *deaths* to estimate the difference |
| **Folio** | The *corpus* holds nothing about this variant in this disease |

The benchmark contains that case already. **Topic 6 — non-small cell lung cancer,
EGFR D770N, 54-year-old female — was judged against 734 documents, of which 385 are
only partially relevant and none is definitely relevant.** The EGFR literature in
lung cancer is enormous, so a retriever will return many confident-looking papers,
nearly all about a different mutation. Answering that topic confidently is the
failure Folio exists to avoid, and it is measurable here against someone else's
labels rather than our own judgement of when to keep quiet.

Topic 5 — cervical cancer, ERBB2 S310Y — is the other such case: 537 judged, 0
definitely relevant, 112 partially.

## Milestones

| | | |
| --- | --- | --- |
| M1 | Freeze the corpus | Snapshot, audit, pre-registration. Nothing is fitted or retrieved. |
| M2 | Benchmark retrieval | Keyword search as the bar, then embeddings and reranking, reported as a difference. |
| M3 | Add cited synthesis | Structured evidence behind the coverage gate, every claim checked against a retrieved passage. |
| M4 | Deliver and inspect | Held-out topics, failure review, and the reading room. |

Each milestone gets its own HTML plan, approved before any of its code is written.

## Known limits, stated now

- **20 held-out topics is a small benchmark.** Rates computed on it are indicative,
  not precise, and the project says so wherever it reports one.
- **The judgments are a pool, not the whole truth.** TREC assessors judged the
  documents that participating systems returned in 2019. A document nobody retrieved
  then is unjudged, and unjudged is not the same as irrelevant.
- **The corpus is the judged pool.** Ranking 14,103 pre-filtered documents is an
  easier problem than searching PubMed, and no figure here should be read as
  performance on open search.
- **Abstract text is fetched today, judged in 2019.** A record's text can have been
  edited since. M1 measures how many and the audit reports it.
