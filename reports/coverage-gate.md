# Folio — the coverage gate

Milestone 3, part one. **Development topics only.** No held-out topic is
scored, inspected or read here.

Nothing is generated. This milestone decides what Folio would be *permitted*
to claim; nothing writes a sentence yet.

This gate replaces the one pre-registration section 7 promised. The original
rule and the measurement that refuted it are recorded as a dated deviation of
19 November 2026, appended beside the rule rather than edited over it.

## What each passage is evidence of

Over 20 development topics, the top 10 of each ranking.

| Class | Passages | Share |
| --- | ---: | ---: |
| variant-level | 33 | 16.5% |
| gene-level | 165 | 82.5% |
| neither | 2 | 1.0% |

**Most of what good retrieval returns is about the gene, not the change.**
That is the single most important fact about this task, and it is why the
gate reports what kind of evidence it has rather than pretending to know
whether the corpus can answer.

### What the matching rule had to change

Decision D36 required word-boundary matching and was right about the danger:
`G12C` sits inside `G12CfsTer5`, a different mutation. Measured against the
whole frozen corpus, though, the rule as written was **too strict in one
specific and very common way**. Of 180 point-mutation matches a bare substring
would find and a strict boundary would not:

| Case | Count | Verdict |
| --- | ---: | --- |
| Gene symbol run together with the code — `BRAFV600E`, `V600EBRAF` | 173 | **Legitimate.** The literature writes it this way |
| Hyphenated gene forms — `B-RafV600E`, `H-RasG12V` | 7 | Legitimate, but needs gene-name aliasing; left as a known limit |

So a precise variant code may now be immediately preceded or followed by its
own gene symbol, and by nothing else. A **word** such as `deletion` keeps the
strict rule, or `codeleted` would match it.

Within the 200 passages gated here the residue is
**0** — the concatenated spelling happens not to
occur in this particular sample, which is exactly why the rule was checked
against the whole corpus rather than against the sample it would be judged on.

## The verdicts

Threshold: **1** variant-level passage(s) required, frozen in
`data/gate-thresholds.yaml`.

| Verdict | Topics |
| --- | ---: |
| variant-specific claim permitted | 9 |
| gene-level evidence only | 6 |
| no usable evidence | 0 |
| no variant named in the case | 5 |

### Topics where a variant-specific claim is declined

| Topic | Case | variant-level | gene-level | neither |
| ---: | --- | ---: | ---: | ---: |
| 1 | `BRAF (E586K)` | 0 | 10 | 0 |
| 5 | `ERBB2 (S310Y)` | 0 | 9 | 1 |
| 8 | `FGFR3 (S249C)` | 0 | 10 | 0 |
| 21 | `KIT (V654A)` | 0 | 10 | 0 |
| 24 | `PIK3CA (1047H)` | 0 | 10 | 0 |
| 27 | `KRAS (G12C)` | 0 | 9 | 1 |

For these, Folio returns the gene-level evidence and says the literature
it found concerns the gene rather than this change in it. **It does not go
silent**: a system that simply refuses teaches its user to stop asking.

## Read against the assessors

The judgments are opened **only here**, to score the gate. The classifier
reached every verdict above from text alone, which is the only way it could
work on a case nobody has graded.

| Topic | Verdict | Definitely-relevant documents |
| ---: | --- | ---: |
| 1 | gene-level evidence only | 1 |
| 4 | variant-specific claim permitted | 70 |
| 5 | gene-level evidence only | 0 |
| 8 | gene-level evidence only | 9 |
| 12 | variant-specific claim permitted | 3 |
| 14 | variant-specific claim permitted | 49 |
| 15 | variant-specific claim permitted | 158 |
| 17 | variant-specific claim permitted | 41 |
| 18 | variant-specific claim permitted | 2 |
| 19 | variant-specific claim permitted | 59 |
| 20 | no variant named in the case | 38 |
| 21 | gene-level evidence only | 121 |
| 22 | variant-specific claim permitted | 109 |
| 23 | variant-specific claim permitted | 23 |
| 24 | gene-level evidence only | 1 |
| 27 | gene-level evidence only | 22 |
| 32 | no variant named in the case | 20 |
| 35 | no variant named in the case | 142 |
| 36 | no variant named in the case | 85 |
| 38 | no variant named in the case | 63 |

**A declined topic with many definitely-relevant documents is not a
failure.** Those documents are evidence about the gene in that disease;
they are simply not evidence about this change in it. The old gate would
have refused such topics outright, which is what the deviation records.

## Limits

- **Development topics only.** The gate's rule and its threshold were both
  settled here, and the retrieval arm it reads was itself chosen on these same
  twenty topics. Three choices now share one set, and only milestone 4's
  held-out run measures them together.
- **The gate reports evidence type, not correctness.** It cannot tell whether
  a variant-level passage says something *true* about the variant — only that
  it names it. Checking what a passage claims needs a reader, or milestone 3
  part two's synthesiser and its own evaluation.
- **0 topics could not be typed by the parser.** None, in this split.
- **Titles and abstracts only**, as decision D8 fixed in Plan 01.
