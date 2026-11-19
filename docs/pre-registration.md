# Folio — pre-registration

**Committed in milestone 1, before any retrieval code existed.**

This file fixes the rules of the experiment while there is nothing to tune them to.
Every later deviation is **dated and recorded below** rather than edited away.

Approved as [Plan 01](plans/plan-01-corpus-audit.html) decisions D1–D11 on
18 November 2026. Written 18 November 2026, when the repository contained no
retriever, no index, no query and no score.

---

## 1. The split

**20 development topics, 20 held-out.** Chosen by `random.Random(20191118).shuffle`
over the sorted topic numbers, stratified so that the four lung-cancer topics do not
all fall on one side. The result is committed to `data/splits.json` in M1 and never
recomputed.

Held-out topics may be scored **once per system**, and only after that system is
frozen. Development topics carry all tuning.

*Why now:* a split chosen after seeing scores is not a split. The seed is committed
so the choice is checkable by anyone.

## 2. Metrics

| Role | Metric |
| --- | --- |
| **Primary** | nDCG@10 on the graded labels, held-out topics |
| Secondary | Recall@100, reported beside each topic's own ceiling |
| Secondary | Precision@10 |
| Secondary | nDCG@10 with labels binarised at 2 (partial credit ignored) |

The primary is named first and does not change. With three metrics available,
whichever is reported last is the one that flattered.

## 3. Partially relevant documents

Label 1 counts as **gain 1**, label 2 as **gain 2**, in the primary. The binarised
variant in §2 is a declared secondary.

*Why now:* topic 6 has 385 partially-relevant documents and no definitely-relevant
one. Whether partial credit counts decides that topic's entire score, so it is
settled before the score exists.

## 4. The two topics with no definitely-relevant document

Topics **5** (cervical cancer, ERBB2 S310Y) and **6** (NSCLC, EGFR D770N) are
**kept in the benchmark and reported separately**. They are never dropped from a
mean, and no headline figure may be computed with them excluded.

A system that declines them earns credit under the abstention measure in §7.

*Why now:* dropping the two hardest topics would raise every headline number.
Keeping them is only credible if it was decided before anyone saw a score.

## 5. How a gain is reported

Any improvement over the keyword baseline is reported as a **difference with a
bootstrap interval over topics** — never as two scores side by side for the reader
to subtract.

Bootstrap: 2,000 resamples over topics, percentile interval, seed `20191118`.

*Inherited from Cohort Atlas, where this rule stopped a reader from subtracting two
numbers whose uncertainty overlapped.*

## 6. The scrambled control

Every topic is rerun with its `<gene>` field replaced by a different topic's, the
disease and demographic unchanged. Retrieval quality **must fall**.

**No pass/fail threshold is declared.** The number is stated and every real result is
read against it. Declaring a threshold once the value is visible is fitting the
control rather than reading it.

*Why it exists:* a system that scores well might understand the question, or might
recognise the disease and ignore the rest. Those are indistinguishable in the final
number. Cohort Atlas ran the same kind of control and it **failed**, exposing a
defect every other test had passed.

## 7. The coverage gate

**Shape, fixed now:** Folio synthesises an answer only when at least one retrieved
passage names both the disease and the variant. Otherwise it returns the ranked
passages with no synthesis and says why.

**Threshold, not fixed now:** the exact matching rule depends on audit question 5 —
whether the variant string appears in relevant documents at all. It is calibrated on
**development topics only** and frozen in a committed file before any held-out run,
as Ligand froze `gate-thresholds.yaml`.

**Degeneracy guard:** a gate that answers every topic, or no topic, earns no credit.
That run exits non-zero, as Ligand's does.

**Abstention is measured**, not assumed: the rate at which Folio declines topics 5
and 6 versus the other 38 is reported for every system.

## 8. Leakage

**No code path that produces a ranking may read the judgments.** The evaluator is
the only reader. A test enforces this and fails the build if a ranking module
imports or opens `judgments.jsonl`.

*Why now:* Cohort Atlas found a leak that made its result **worse** and therefore
tripped no alarm — nothing reached the outer test fold, so no leakage test fired.
A guard written after the code it guards is a guard written around it.

## 9. Documents with no abstract

Kept in the corpus with `empty_abstract: true`, never dropped. The number of
*relevant* documents among them is reported, because they are an upper bound on
what an abstract-only retriever can possibly achieve.

## 10. What counts as a result worth publishing

A null is published as readily as a positive. If embeddings do not beat the keyword
baseline, that is the finding, stated in the README with the same prominence a gain
would get.

*Cohort Atlas pre-registered a null and published it, which is the only reason its
positive findings are worth anything.*

---

## Deviations

Each entry is dated, states what changed and why, and is appended rather than
replacing the rule above.

*(none yet)*

---

## Record of the state at commit

At the time this file was committed the repository contained:

- the frozen snapshot and its manifest
- the corpus audit report
- `src/folio/` — fetch, records, manifest, splits, audit, cli
- tests

and **no retriever, no index, no query, no embedding, no score, and no model of any
kind.**
