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

## 11. Predictions for the learned arms

**Added 18 November 2026, when Plan 03 was approved — before any model was
downloaded, encoded with, or scored.** Milestone 2 part one is complete and its
bar is nDCG@10 **0.4318** on development topics. Plan 03 adds four arms. These
are what I expect, written down so that the outcome is capable of surprising
anyone.

1. **Dense retrieval alone may well lose to BM25.** The bar's score rests almost
   entirely on matching one rare literal token: adding the gene symbol is worth
   +0.3196 (95% CI +0.2187, +0.4391), and scrambling that gene drops the score to
   0.1076 against 0.1122 for the disease alone. Exact rare-token matching is
   BM25's strength and dense retrieval's known weakness, because `EGFR`, `KRAS`
   and `BRAF` all mean "a gene implicated in cancer" while being completely
   different answers. **If dense loses, it is published as readily as a win**
   (section 10). If it wins by a large margin, prediction 4 is read first.
2. **The hybrid should beat both arms**, because keyword and dense retrieval fail
   differently — one misses paraphrase, the other misses exact identifiers.
3. **The reranker should improve nDCG@10 and leave recall@100 exactly equal to
   the bar's.** It only reorders the bar's top 100, so it cannot find anything
   BM25 missed. Any change in recall@100 is a defect, not a result, and a test
   asserts the equality.
4. **The scrambled-gene control is more informative for the dense arms than it
   was for BM25.** Give BM25 the wrong gene and the literal token stops matching.
   Give a dense model the wrong gene and it may not notice. **If a dense arm's
   control does not drop toward the disease-only level (≈0.11), that arm is
   ignoring the gene and scoring on the disease**, and its headline number means
   nothing regardless of how good it looks.
5. **Domain pretraining should matter.** A general-web model is run beside the
   biomedical one so this is a measurement rather than an assumption. If they
   tie, the biomedical model is not earning its download and the simpler one is
   preferred.

Nothing in Plan 03 is fine-tuned. All models are pretrained and used as-is, so
there is no training set and no fitted model file. Models are pinned by revision
SHA (decision D25), because a hub tag can be moved and a corpus frozen against a
floating model is not frozen.

## 12. The synthesis comparison, and what counts as the model losing

**Added 19 November 2026, when Plan 05 was approved — before any API key was
used and before either writer existed.**

Milestone 3 part one built the gate: 82.5% of what retrieval returns is
gene-level, and six of twenty development topics are declined. Part two writes
the answer twice, with a **template** that uses no model and a **bounded
language model**, both checked by one assembler.

**The losing condition, fixed now.** If the model matches the template on every
checkable measure — claims produced, assembler violations, gate fidelity,
citation relevance — then **the template ships** and the model stays out of the
system milestone 4 freezes. Fluency is not on the scorecard. Ligand reached
exactly this outcome, published it, and kept a language model out of its
shipped path; that is a legitimate result and it is recorded as one here before
either arm is built.

### Predictions

1. **The template will not be beaten on correctness.** The gate has already
   settled what may be claimed and the passages are already classified;
   composing that into sentences is bookkeeping. Any advantage the model has
   will be in fluency.

2. **The model will violate the assembler sometimes.** Variant measured 6
   forbidden claims in 447; Ligand had 1 run in 9 write a value into a field
   typed for identifiers. A non-zero violation rate is expected. **Zero would be
   more suspicious than a few**, and would send me looking for a check that
   never fires.

3. **Gate fidelity will be perfect, because it is structural.** No claim can be
   made at variant level on a declined topic, since the assembler refuses it.
   This is a property of the pipeline, not a hope about the model. **If it is
   ever non-zero, the assembler is broken, not the model.**

4. **Three runs will disagree on wording, not on claims.** At temperature 0 a
   model is near-deterministic but not identical across calls. If the *claims*
   vary between runs, the model is unstable on this task and that instability is
   the finding.

### What is not measured

**Factual correctness of the prose.** The assembler checks sourcing — that every
claim cites passages that were retrieved and that license its strength. It
cannot check whether the sentence about those passages is true. A claim can cite
three excellent papers and misstate what they found, and nothing in this
milestone would notice. Variant used model review for its equivalent and
disclosed that a model was marking a model. Folio names the gap instead of
filling it badly.

### A deliberate non-engineering choice

**A malformed model response is not retried.** Retrying until something parses
turns a real failure rate into an apparent zero, and publishes a number about
the retry loop rather than about the model. A product would retry; this is a
measurement, and the case study will say so.

## 13. The held-out run, and what would count as failing

**Added 20 November 2026, when Plan 06 was approved — before the freeze, and
before any held-out topic had been retrieved, gated, written about or scored.
That claim was checked across every committed artefact, not asserted.**

Five plans have been measured on twenty development topics. The retrieval arm
was chosen on them, the gate's threshold was set on them, and the writer was
picked on them: three choices, one sample. The held-out twenty are the
correction, and they are spent once.

### What is known about them, from milestone 1's audit only

* **11 of 20 name a specific variant**, against 15 of 20 on development. Held-out
  leans harder on bare genes, so the gate is reported as a **rate among gateable
  topics**; a raw count would differ for a reason that is only the split.
* **Topic 6 — EGFR D770N — is held-out.** 385 documents judged relevant, **none
  definitely relevant**, the variant named in **0.0%** of them.
* **Topic 25 — NRAS Q61H — is held-out.** **233 definitely-relevant documents**
  with the variant named in **0.8%** of the relevant ones. This is the topic
  whose existence refuted section 7's original gate.

### Predictions

1. **Retrieval will score lower on held-out than on development.** Some of the
   0.4996 is the choosing. **The size of the drop is the result**, and it is the
   only honest estimate of this system's quality the project will produce.

2. **Topic 6 will be declined.** 385 relevant documents and the variant in none
   of them. **If the gate permits a variant-specific claim here, the project has
   failed at the thing it exists for** — and that sentence is written now, while
   the outcome is unknown, so that no later write-up can make it a minor detail.

3. **Topic 25 will be declined, and that is correct.** Those 233 documents are
   evidence about NRAS, not about Q61H. A decline here is the replacement gate
   working on the exact case that forced it.

4. **The template will produce zero assembler violations.** The property is
   structural. A violation means a defect twenty development topics did not
   expose, not a hard topic.

5. **A smaller share of held-out topics can be gated at all** — 11 against 15 —
   so the comparable figure is the rate, not the count.

### Fixed in advance: what happens if the number is bad

**It is reported as it stands.** No tuning, no second freeze, no "we also tried".
A large drop is a real finding about how much of the development score was
selection, and it is more useful than a flattering number. Cohort Atlas
pre-committed to publishing a null and did; that commitment is the only reason
its other results are worth anything.

**Topic 6 gets its own section in the report whatever happens**, decided before
the result exists, so that the disappointing version cannot quietly become a row
in a table.

---

## Deviations

Each entry is dated, states what changed and why, and is appended rather than
replacing the rule above.

### 19 November 2026 — section 12's losing condition had no branch for what happened

Section 12 said: "If the model matches the template on every checkable
measure... then **the template ships**." The measurement does not fit that
shape. The model was **worse** on rejected runs (2 of 60 against 0) and
**better** on citation relevance (62.4% against 58.0%), so it neither matched
nor clearly won, and the rule is silent.

**The rule is not being rewritten to fit the result.** It is recorded here as
too binary, and the decision is made on the evidence with the reasoning stated
in [the comparison](../reports/synthesis-comparison.md): the template ships,
because the model's narrow advantage in coverage is bought with instability on
19 topics of 20 — prediction 4, refuted — and a tool whose claim is that
measurements decide cannot rest on a component that answers differently each
time it is asked.

A future losing condition should name which measures are **decisive** and which
are merely reported, rather than requiring a sweep.

### 19 November 2026 — section 7's coverage gate is replaced, because measurement refuted it

**This is the project's first substantive deviation, and the rule it replaces is
left standing above so the change is visible.**

**What section 7 promised.** "Folio synthesises an answer only when at least one
retrieved passage names both the disease and the variant." It also said the exact
matching rule depended on audit question 5.

**What refuted it.** Two measurements, both on the frozen corpus and both made
before this entry was written.

1. Expanding variant spellings to every standard surface form — `D770N`,
   `p.D770N`, `Asp770Asn` — rescues **12 documents across the entire benchmark**.
   The three-letter forms are essentially absent from this corpus, so a normalizer
   is not what stands between the project and a working gate.

2. **Low variant presence does not mean the corpus cannot answer.** Across the 15
   topics naming a point mutation:

   | Topic | Variant | Variant in relevant documents | Definitely-relevant documents |
   | --- | --- | ---: | ---: |
   | 6 | EGFR D770N | 0.0% | 0 |
   | 1 | BRAF E586K | 0.3% | 1 |
   | 5 | ERBB2 S310Y | 0.9% | 0 |
   | **25** | **NRAS Q61H** | **1.2%** | **233** |
   | **21** | **KIT V654A** | **4.5%** | **121** |

   The promised gate would have declined topics 25 and 21, which hold **354
   definitely-relevant documents between them** by independent assessors' judgment.
   A refusal rule that turns away that much confirmed evidence is not conservative,
   it is wrong — and it would have been hard to notice, because over-refusal is
   silent: nobody reports an answer they were never shown.

**What replaces it.** The gate stops trying to predict whether the corpus can
answer, which it demonstrably cannot do from text, and instead reports what each
retrieved passage is evidence **of**:

* **variant-level** — the passage names the variant, in any recognised form;
* **gene-level** — it names the gene but not the variant;
* **neither**.

**Folio declines the variant-specific *claim* when nothing retrieved is
variant-level.** It does not go silent: it returns the gene-level evidence and
states that the literature it found concerns the gene rather than this change in
it. A reader is never shown a blank, and never shown a claim stronger than its
source.

**What is unchanged.** The gate still runs upstream of anything that writes, so a
refusal arrives already decided and no wording can overturn it. Its one threshold
is still calibrated on development topics only and frozen in a committed file
before any held-out run. The degeneracy guard still applies: a gate that permits
every topic, or declines every one, earns no credit.

**What this costs.** The new gate is a weaker promise than the old one. It no
longer claims to know when the corpus can answer a case — only what kind of
evidence it retrieved. That is the honest limit of what text matching can
establish, and claiming more was the error.

**Recorded before any gate code existed.** Plan 04 was approved on 19 November
2026 and this entry was committed in the same act, ahead of `variants.py`,
`classify.py` and `gate.py`.

### 18 November 2026 — the development/held-out split is spent across two plans, not one

Section 1 says held-out topics may be scored once per system, after that system
is frozen. Milestone 2 was split into two approved plans (Plan 02's bar, Plan 03's
learned arms) and **neither touches the held-out topics**. The split is unchanged;
this entry records only that the development side now carries two plans' worth of
choices, which makes the eventual held-out run the first and only measurement of
generalisation. It is noted here so that nobody later mistakes a development
figure for a held-out one.

### 20 November 2026 — the held-out set was scored once; the report was rendered three times

Section 13 says the held-out twenty are spent once. They were: **one retrieval
run, one set of gate verdicts, one set of claims, one scoring pass.** The run
artefacts are byte-identical across every render, and the figures files for all
three are committed so that this is checkable rather than asserted.

What happened three times is the *rendering of the report*, under three freezes:

| Freeze | What it rendered | Why it was superseded |
| --- | --- | --- |
| `179a918437a6b2f5` | the first report | It put the retrieval difference in a table and **said nothing about prediction 1, which it refuted.** That is the exact failure this section fixed in advance against. |
| `567ba3d8f5b9676e` | the fixed report | Nested bold broke every prediction heading, and a sentence claimed five of the six worst topics were non-oncology when it is three. |
| `5bd1b588bbf09f9c` | the report that ships | — |

**Why this needed three freezes and not zero.** The freeze covers a sha-256 of
every file in `src/folio/`, and the report renderer lives there. Editing it
breaks verification, by design: `verify()` is byte-exact and the test suite
asserts that even a whitespace-only edit counts as a change. That rule became
inconvenient the moment a defect was in the renderer rather than in the
pipeline, and the available moves were to narrow the freeze's scope so the
renderer fell outside it, or to re-freeze and say so. **Narrowing a rule because
it has just become expensive is the thing this project is built to not do**, so
the rule held and the churn is on the record.

**What a reader should take from it.** Not that the measurement was repeated —
no number moved, and the proof is committed. What it shows is the cost of
drawing the freeze boundary around prose as well as computation, which is a
design decision worth doing differently next time and was not worth changing
mid-run.

**Every earlier report is kept**, named for the freeze that produced it, beside
the one that ships. The first version of the code overwrote them while the
module docstring promised they were kept; that was a false promise and is now
true code.

---

## Record of the state at commit

At the time this file was committed the repository contained:

- the frozen snapshot and its manifest
- the corpus audit report
- `src/folio/` — fetch, records, manifest, splits, audit, cli
- tests

and **no retriever, no index, no query, no embedding, no score, and no model of any
kind.**
