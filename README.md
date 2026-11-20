# Folio

**A reader for clinical genomics that refuses one case in four.**

Folio takes a cancer case — a disease and a gene variant, like
`non-small cell lung cancer · EGFR (D770N)` — searches 14,097 PubMed abstracts,
and writes a short cited answer. Its real work is deciding **what the passages it
found actually license it to claim**: whether they are evidence about the
specific variant, or only about the gene. When they are only about the gene it
says so and declines the variant-specific claim, rather than writing a confident
paragraph no sentence it read supports.

> **[Open the reading room →](docs/reading-room/index.html)** — forty real cases
> with the ten retrieved passages under each one, in full. It opens by
> double-clicking: no server, no install, no key. The
> **[case study](docs/case-study.html)** is the whole project in about ten
> minutes, including where it went wrong.

A research tool. It summarises published literature for human review and does not
recommend treatment.

## Why this is hard, in one pair of numbers

Across the documents assessors judged relevant:

| | Share of relevant documents |
| --- | ---: |
| The **gene symbol** appears | **93.2%** |
| The **variant string** appears | **19.0%** |

Finding the gene is easy. Finding the variant is not. So a literature search for
a variant-specific question *succeeds* — it returns dozens of genuinely relevant,
well-cited papers about the gene — and none of them answers the question that was
asked. Hand those papers to a language model and you get a fluent, correctly
cited paragraph about a variant no sentence in them mentions.

**Folio makes the strength of a claim a typed property that is checked against
the passages before any prose exists.** A claim about a specific variant that
rests only on gene-level passages cannot be emitted, however it is worded.

## The result: the held-out twenty, spent once

Five plans chose the retrieval arm, the gate's threshold and the writer — three
choices, one sample of twenty topics. The other twenty were held back, their
judgments never opened, and **scored once against a system frozen first**:
a sha-256 of all 29 source files, the pinned model revisions and the gate
threshold, written to [`data/freeze.json`](data/freeze.json) before the run.
`folio heldout` refuses to start if a single byte differs, and refuses a second
run against the same freeze.

Five predictions were committed to [the pre-registration](docs/pre-registration.md)
before the freeze. **Four held.**

| | Development | Held-out |
| --- | ---: | ---: |
| nDCG@10 | 0.4996 | **0.5117** |
| P@10 | 0.5950 | 0.5500 |
| judged@10 | 99.5% | 94.0% |
| Topics naming a variant | 15 | 11 |
| Variant claim declined | 6 (40.0%) | 4 (36.4%) |
| Claims written | 29 | 26 |
| **Assembler violations** | **0** | **0** |

**The two cases the project was built for both came out right.** Topic 6 —
EGFR D770N, 385 documents judged relevant, the variant named in **none** of
them — was **declined**: zero variant-level passages, zero variant-level
claims. The pre-registration had said in advance that permitting a claim here
would mean the project had failed at the thing it exists for. Topic 25 — NRAS
Q61H — was declined too, on a topic where **retrieval scored a perfect
1.0000**. That is the thesis in one row: ten of ten relevant, every one about
NRAS in melanoma, not one naming Q61H. A system that read nDCG as licence to
answer would have been most wrong exactly where it was most confident.

**The prediction that failed is the more interesting result.** It said
retrieval would score *lower* on the held-out side, because some of 0.4996 was
the choosing. It scored **+0.0122 higher, 95% CI −0.1566 to +0.1834** — and
that interval is the finding. Twenty topics against twenty cannot resolve a
selection effect of this size in either direction, so the honest reading is not
"there was no selection effect" but **"this measurement was not sharp enough to
see one"**.

**And it surfaced something no development figure could have.** All six
non-oncology topics in the benchmark are on the held-out side; development has
none. The split *was* stratified — `splits.json` records
`stratified_by: lung cancer versus other disease` — but that does not control
for disease area, because a melanoma topic and a Brugada-syndrome topic are
both "other". Five milestones of tuning happened on cancer:

| Group | Held-out | nDCG@10 | Development | nDCG@10 |
| --- | ---: | ---: | ---: | ---: |
| Oncology | 14 | **0.5767** | 20 | 0.4996 |
| Not oncology | 6 | **0.3602** | 0 | — |

[The failure review](docs/failure-review.md) works through the six topics that
scored below 0.30, assigning each a cause from the eight fixed in the plan
**before** the run — a cause list written while reading failures is a list of
excuses. **Five of six are "retrieval missed it". None is a gate error**, and
"the gate was too cautious" was the obvious suspicion on topic 3 until the
passages were checked: all ten of its top ten name ATM and not one contains
"deletion", "deleted", "deletions" or "loss".

Two gaps are recorded rather than patched: the fixed list has no category for
"the judged pool does not cover what we retrieved" (topic 7 has 3 of its top 10
judged at all, and all three are relevant), and the variant parser reads one
alteration per topic where topic 10's field names two.

**The report was rendered three times and the measurement happened once.** The
first render buried the refuted prediction in a table, which is the exact
failure the pre-registration had fixed in advance against. The renderer lives
inside the freeze, so fixing it meant re-freezing and saying so rather than
narrowing the rule once it became expensive. Every render's figures are
committed and **no number moved** — `reports/heldout-*-figures.json` makes that
checkable instead of a claim. The reasoning is a dated entry in
[the deviations log](docs/pre-registration.md).

**Full report: [`reports/heldout.md`](reports/heldout.md).**

## The benchmark, and why it is not one we wrote

**TREC Precision Medicine 2019.** 40 topics, each a disease, a gene variant and a
demographic — `non-small cell lung cancer · EGFR (D770N) · 54-year-old female` —
with **18,316 relevance judgments made by NIST assessors in 2019**, on the scale
NIST states: 0 not relevant, 1 partially relevant, 2 definitely relevant.

Variant's README discloses that its held-out labels "were written by a subagent of
the same model family that built the system, so their errors could be correlated
with its own." That caveat appears in every project in this portfolio. These
judgments were made by people with no connection to this work, years before it
existed, which removes the caveat instead of restating it.

## Run it

**To look at the result, you do not run anything.** Open
`docs/reading-room/index.html` in a browser — it is a static file with its data
beside it, and it needs no server, no Python and no network.

To rebuild it from the committed artefacts:

```sh
uv run --python 3.12 python tools/reading_room.py
```

That reads only files already in the repository, writes the page and its data
file, and **refuses** if a citation resolves to nothing, a case has no split
label, a figure disagrees with the report it came from, or the report and the
freeze name different systems. It computes no score of its own.

The rest needs Python 3.12. The audit, the index, the gate and the template
writer are **standard library only**; the dense arms need torch and
sentence-transformers, and nothing here needs an account, an API key or any
spending except the model comparison in milestone 3, which is already done.

```sh
uv run --python 3.12 python -m folio.cli snapshot
```

```sh
uv run --python 3.12 python -m folio.cli verify
```

```sh
uv run --python 3.12 python -m folio.cli audit
```

```sh
uv run --python 3.12 python -m folio.cli snapshot --from-raw
```

```sh
uv run --python 3.12 python -m folio.cli search
```

```sh
uv run --python 3.12 python -m folio.cli evaluate
```

```sh
uv run --python 3.12 python -m folio.cli heldout
```

```sh
uv run --python 3.12 python -m unittest discover -s tests
```

The first command downloads the topics and judgments from NIST and then fetches
14,103 PubMed records through E-utilities, 200 per request, about 71 requests. It
refuses to overwrite an existing snapshot. The second recomputes every checksum —
a changed byte upstream stops the audit instead of quietly changing a result. The
third writes [the corpus audit](reports/corpus-audit.md). The fourth rebuilds every
derived file from the stored raw responses with no network at all, which is the
claim "the raw copy is never edited, so the snapshot can be rebuilt from it" being
made good rather than asserted. Rerunning any of them on the same snapshot produces
byte-identical output, checked by rebuilding and comparing checksums.

`heldout` is the one that will refuse: the held-out set is spent, and it will
tell you so rather than quietly scoring it again.

Requests identify themselves with a generic tool name and **no email address**
(decision D6). NCBI invites a contact address; it is not required at this volume,
and the project owner's is not sent to an outside service without them asking.

## What milestone 1 found

**The corpus.** 18,316 judgments across 40 topics — 12,772 not relevant, 2,973
partially relevant, 2,571 definitely relevant. 14,103 judged PMIDs, of which
**14,097 were returned by PubMed and 6 were not**; those six are listed with a
reason in `missing.json` and counted against every recall ceiling rather than
quietly dropped.

**Two topics cannot be answered at all.** Topic 5 (cervical cancer, ERBB2 S310Y)
and topic 6 (non-small cell lung cancer, EGFR D770N) have **no document an
assessor called definitely relevant** — 537 and 734 judged documents respectively,
of which 112 and 385 are merely partially relevant. For these, returning nothing is
the correct behaviour. They are kept in the benchmark and reported separately,
never dropped from a mean, and that was fixed in the pre-registration before any
score existed. Dropping the two hardest topics would raise every headline number.

**The variant is usually not in the text, and that nearly produced a wrong
conclusion.** The first run of audit question 5 reported that the variant string
appears in a median of 0.8% of relevant documents, and that 18 of 40 topics never
mention it. Both numbers were arithmetically correct and both were misleading:
**14 of the 40 topics name no variant at all** — they are bare genes like `TP53`
and `BRCA1` — so there was nothing to look for, and counting them as "the variant
never appears" was a true number answering a question nobody asked.

Separated properly: of the **26 topics that do name a variant**, the median share
of relevant documents containing it is **19.0%**, and **4** name a variant that
appears in none of their relevant documents. The bare gene symbol, by contrast,
appears in a median of **93.2%** of relevant documents.

That changes the M3 design. A coverage gate requiring a literal variant match
cannot work; it has to normalise, and fall back to the gene where no variant is
named. **This is Variant's normalizer problem arriving in a new project**, on free
text rather than curated records.

**Topic 6 explains itself.** Of its 385 relevant documents, **381 name EGFR and
none names D770N**. That is the same fact the assessors recorded when they marked
all 385 merely partially relevant: the literature is about the gene, not about this
patient's change in it. A search engine will return dozens of confident-looking
papers for that case, nearly all about a different mutation, and answering it
confidently is precisely the failure Folio exists to avoid.

**Forty paragraph separators nearly split the corpus in two.** 27 documents carry a
Unicode line-breaking separator (U+2029) inside their title or abstract, 40 times in
all. `json.dumps` does not escape those characters, and Python's `splitlines()`
treats them as line breaks — so the JSONL file held 14,097 records that any
splitlines-based reader saw as 14,137 broken ones. It surfaced as a decode error in
the prose guard, not in the audit, because the audit happens to read the file a way
that splits only on `\n`. The writer now escapes them and a test asserts both ways
of splitting agree.

**476 of 14,097 documents have no abstract at all** (3.4%), and **64 of them were
judged relevant, 38 definitely relevant.** They were judged by assessors who could
see more than an abstract-only retriever can. They are kept with
`empty_abstract: true` and never dropped: that 38 is an upper bound on what this
corpus costs a system reading abstracts alone, and deleting them would hide it.
**All 476 do still carry a title** — a median of 9 words, against 234 for a document
with an abstract — so they remain reachable, on about a twenty-sixth of the text.

**195 documents are not primary evidence** — 148 comments, 67 editorials, 23
retracted publications and 3 errata — and **47 of those were judged relevant to
some topic.** A retraction notice can be relevant to a query and still be the wrong
thing to cite. The flag is carried into the snapshot; what M3 does with it is that
milestone's decision.

**Every recall figure will need its ceiling printed beside it.** Relevant documents
per topic run from **5 to 422** (median 90.5), and **12 of 40 topics have fewer
than 10 definitely-relevant documents**, so recall at 10 cannot reach 1 for nearly
a third of the benchmark.

**Relevance belongs to the pair, not the paper.** 1,739 of 14,103 documents are
judged under more than one topic, four of them under all 40, and **759 carry
different labels under different topics.** Any code that caches a relevance against
a PMID alone is wrong.

## What milestone 2 found: the keyword bar

Milestone 2 part one builds the scoring machinery and the baseline anything
cleverer has to beat. **Development topics only** — 20 of 40. Nothing is
trained; BM25 has no parameters fitted to this corpus, which is the point of
using it as the bar. [The report](reports/retrieval-baseline.md) has it all.

| Query | nDCG@10 | P@10 | Recall@100 | judged@10 |
| --- | ---: | ---: | ---: | ---: |
| disease only | 0.1122 | 0.1550 | 0.1942 | 68.5% |
| **+ gene symbol** | **0.4318** | **0.4950** | **0.3744** | **99.0%** |
| + variant tokens | 0.4483 | 0.4750 | 0.3493 | 99.5% |
| + demographic | 0.1547 | 0.1650 | 0.2768 | 55.0% |
| scrambled gene · control | 0.1076 | 0.1200 | 0.1733 | 44.0% |
| shuffled ranking · floor | 0.2922 | 0.3700 | 0.3744 | 91.5% |

**Naming the gene is nearly the whole story.** Adding the gene symbol to a
disease query is worth **+0.3196 of nDCG@10 (95% CI +0.2187, +0.4391)**. Nothing
else any strategy did comes close.

**Adding the variant neither helps nor hurts: +0.0165 (95% CI −0.0827, +0.1307).**
The interval contains zero. The audit had predicted this was genuinely uncertain —
the variant appears in only 19.0% of relevant documents against 93.2% for the gene
symbol — and it is a wash. `s3` scores nominally higher, but **no winner is
declared**: the two cannot be told apart on these topics, so the simpler of them is
the reference. Cohort Atlas's milestone 2 found no single stronger clinical baseline
and refused to crown one for the same reason.

**Adding the demographic actively destroys the result: −0.2936 (95% CI −0.3995,
−0.1849).** Expected to be noise; measured as much worse than noise. Only 24
documents in 14,097 contain any topic's demographic phrase verbatim, so the terms
match almost nothing relevant and pull in whatever does mention "female" or an age.
Its judged@10 collapses to 55.0%, meaning nearly half its top ten is documents no
assessor ever looked at.

**The control works, and says what a control should.** Scrambling the gene brings
the score to 0.1076, against 0.1122 for asking about the disease alone — a gap of
0.0046. Giving the system the *wrong* gene is worth almost exactly as much as
giving it no gene at all. The gene term is carrying real signal rather than
decorating a disease match.

**The floor is not what "floor" usually means, and the report says so.** It
shuffles `s2`'s own retrieved hundred, so it measures ordering alone — its
recall@100 is identical to `s2`'s by construction. BM25's ordering is worth
**+0.1397 (95% CI +0.0315, +0.2475)** over chance *within its own candidate set*.
A random baseline over the whole corpus would score near zero, and that is not
what this number is.

**The metrics were checked against someone else's arithmetic.** nDCG@10, P@10 and
recall@100 agree with [`ir-measures`](https://ir-measur.es/) to nine decimal
places across 200 randomly generated cases, and the worked example in the tests
matches a hand computation exactly. Writing your own nDCG is fifteen lines, and
fifteen lines is plenty of room for a wrong denominator — a bug that produces
plausible numbers rather than a crash.

**Topic 6 is on the held-out side**, so the NSCLC / EGFR D770N case this project
was scoped around cannot be looked at yet. That is the split doing its job: the
most interesting topic is exactly the one it would be most tempting to tune
against.

## What milestone 2 found: the learned arms

Four arms against the keyword bar, on development topics, with every model
pretrained and pinned by revision SHA. [The report](reports/learned-retrieval.md)
scores each against the five predictions committed *before any model was
downloaded*.

| Arm | nDCG@10 | P@10 | Recall@100 | judged@10 | its control |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 + gene · **the bar** | 0.4318 | 0.4950 | 0.3744 | 99.0% | 0.1076 |
| Dense, biomedical (MedCPT) | 0.4225 | 0.5100 | **0.4554** | 90.5% | 0.1223 |
| Dense, general (MiniLM) | 0.3811 | 0.4600 | 0.3617 | 90.0% | 0.0978 |
| **Hybrid** (bar + dense, RRF) | **0.4996** | **0.5950** | 0.4419 | 99.5% | 0.1467 |
| Reranked bar (MedCPT cross-encoder) | 0.4939 | 0.5750 | 0.3744 | 95.5% | 0.1198 |

**No arm's gain over the bar excludes zero, and the report says so rather than
crowning one.** The hybrid is the best arm at +0.0677 (95% CI −0.0040, +0.1480) —
the interval misses zero by 0.0040. Reranking gains +0.0621 (95% CI −0.0158,
+0.1403). Twenty development topics is not enough to settle a margin this size,
and pretending otherwise would be the easiest mistake in the project.

**Dense retrieval alone does not beat keyword search here, as predicted.**
MedCPT scores −0.0093 (95% CI −0.1114, +0.0889) against the bar. The prediction's
reasoning stands: the bar's performance rests on matching one rare literal token,
and that is what embeddings are worst at — `EGFR`, `KRAS` and `BRAF` all *mean*
"a cancer gene" while being different answers.

**The finding nobody predicted, and the most useful one.** The biomedical dense
arm **finds 22% more relevant documents than the bar** — recall@100 0.4554 against
0.3744 — while ranking them slightly worse. That is the mechanism behind the
hybrid's win made visible: *dense contributes coverage, keyword contributes
order*. It also tells milestone 3 where to get its candidates, which is not where
to get its ranking.

**Prediction 3 held to the last decimal.** The reranker's recall@100 is 0.374421
against the bar's 0.374421 — identical, as it must be, since it only reorders the
bar's own top 100. A test asserts the equality on the committed runs, and a second
asserts the ordering actually changed, because a reranker that did nothing would
also pass the first.

**Every control collapsed.** Each arm's scrambled-gene control lands between
0.0978 and 0.1467, against 0.1122 for asking about the disease alone. No arm is
ignoring the gene and scoring on the disease, which prediction 4 said to check
before believing any headline.

**Domain pretraining helped, in direction.** MedCPT beats MiniLM by +0.0414
(95% CI −0.0583, +0.1450) — again an interval containing zero, but the direction
the 876 MB download was bought for.

## What milestone 3 found: the refusal

Milestone 3 part one decides what Folio is *permitted* to claim. Nothing writes
a sentence yet. [The report](reports/coverage-gate.md) has the detail.

**The gate this project pre-registered was wrong, and measurement said so.**
Section 7 promised: synthesise only when a retrieved passage names both the
disease and the variant. That rule would have declined topic 25 (NRAS Q61H,
**233** definitely-relevant documents) and topic 21 (KIT V654A, **121**),
because those variants are almost never named in the literature that discusses
them. A refusal rule that turns away 354 assessor-confirmed documents is not
conservative, it is broken — and over-refusal is nearly invisible, because
nobody reports an answer they were never shown. The original rule still stands
in the pre-registration with a [dated deviation](docs/pre-registration.md)
beside it.

**What replaces it** stops guessing whether the corpus can answer and reports
what each passage is evidence *of*:

| Class | Passages in the top 10, 20 dev topics | Share |
| --- | ---: | ---: |
| gene-level | 165 | 82.5% |
| variant-level | 33 | 16.5% |
| neither | 2 | 1.0% |

**Most of what good retrieval returns is about the gene, not the change.** That
is the single most important fact about this task. Folio declines the
*variant-specific claim* when nothing retrieved is variant-level — 6 of the 15
development topics that name a variant — and returns the gene-level evidence
labelled as such. It never goes silent, and never shows a claim stronger than
its source.

**Topic 21 is declined with 121 definitely-relevant documents in the pool, and
that is correct.** Those documents are evidence about KIT in that disease; they
are not evidence about V654A. The old gate would have refused the case
outright.

**The matching rule needed correcting too.** D36 required word boundaries and
was right about the danger — `G12C` sits inside `G12CfsTer5`, a different
mutation. But measured across the whole corpus, 180 point-mutation matches fell
foul of it, and **173 of them were legitimate**: the literature writes
`BRAFV600E` and `V600EBRAF` with no separator. A precise variant code may now
carry its own gene symbol immediately before or after it, and nothing else. The
remaining 7 are hyphenated forms like `B-RafV600E`, left as a stated limit. A
word like `deletion` keeps the strict rule, or `codeleted` would match it.

**The parser bit back a third time.** Plan 04 predicted 5 declines; the answer
is 6. The extra is topic 24, `PIK3CA (1047H)` — the one topic whose gene field
omits the reference residue. The plan's own measurement had used the obvious
`[A-Z]\d+[A-Z]` pattern and silently classed it as a bare gene with no variant.
Nothing failed, a number came out, and it was wrong. That is the same shape of
defect as milestone 1's audit question and milestone 2's MedCPT pooling, which
is why the parser now reports what it could not type instead of defaulting.

## Milestone 3 part two: the model is measured, and the template ships

Both writers emit **typed claims, never prose**, and both pass through one
[assembler](src/folio/assemble.py) whose five checks are lookups rather than
readings of a paragraph. The strongest: **a claim's level must be licensed by
what it cites**, so a claim about a specific variant resting only on gene-level
passages fails however it is worded.

| Measure | template | model |
| --- | ---: | ---: |
| Claims produced | 29 | 269 |
| Claims per answer | 1.45 | 4.48 |
| Runs the assembler rejected | **0** | 2 of 60 |
| Gate fidelity | **perfect** | **perfect** |
| Cited passages judged relevant | 58.0% | **62.4%** |
| Median latency | **0 ms** | 12,184 ms |
| Cost | **$0.00** | $0.0466 |

**The decisive finding refuted a prediction.** Section 12 predicted the three
runs would disagree on wording but not on claims. Of 20 topics run three times
at temperature 0 with identical passages, **only 1 produced the same claims
every time, and on 18 even the number of claims varied.** The model gives three
different answers nineteen times out of twenty.

**Every rejected citation was a formatting slip, not a fabrication.** Of the 13
citations the assembler refused, all 13 were PMIDs that *were* among the
passages handed to the model — it wrote them with a `PMID ` prefix. The model
never cited a source it had not been given. The rule was **not** relaxed to
accommodate this: tolerating the prefix may be right, and it is a change for a
later plan to make *before* the next measurement, not one to make having seen
which way it moves the number.

**So the template ships**, and not because the model failed. Its advantage is
real but narrow — better-judged citations, three times the coverage — and it is
bought with instability on nineteen topics in twenty, twelve seconds a call, and
a cost. The gate already does the work that matters; what remains is
composition, where determinism is cheap and variance is expensive. Ligand
reached the same conclusion about its own fixed workflow, and this is the second
project in the portfolio where **measuring** the language model is what kept it
out of the shipped path.

**One prediction was badly formed, and that is recorded too.** The losing
condition required the model to *match* on every measure; it was worse on one
and better on another, and the rule had no branch for that. It is logged as a
dated deviation rather than rewritten to fit.

## Milestone 3 part two: how it was built

Both writers emit **typed claims, never prose** — each claim carrying its own
strength and the passages it rests on — and both pass through one
[assembler](src/folio/assemble.py) whose five checks are lookups rather than
readings of a paragraph. The strongest check: **a claim's level must be
licensed by what it cites**, so a claim about a specific variant resting only
on gene-level passages fails, however it is worded.

**The template arm is built and run.** 20 development topics, 29 claims,
**zero assembler violations**, perfect gate fidelity, **$0.00**. 58.0% of the
passages it cited were judged relevant by the assessors. It is structurally
incapable of overreaching — it only asserts a variant-level claim on the branch
where it is holding a variant-level passage — and a test asserts that across
every gate verdict.

**The model arm** ran 3 times over each of the 20 topics — 60 calls, **$0.0466**
against a $3 cap enforced by a ledger that persists across commands. Everything
except the live call is exercised offline by a scripted client, so the suite
needs no key and spends nothing.

**The losing condition was fixed before either writer existed**, in
[the pre-registration](docs/pre-registration.md), and the full scorecard against
all four predictions is in [the comparison](reports/synthesis-comparison.md).

## What is fixed in advance

[`docs/pre-registration.md`](docs/pre-registration.md) was committed in this
milestone, while the repository contained no retriever to tune to it. It fixes the
20/20 topic split and its seed, the primary metric (nDCG@10, graded), how partial
relevance counts, that topics 5 and 6 stay in, that every gain is reported as a
difference with an interval, the scrambled-gene control, the leakage rule, and the
shape of the coverage gate.

Two of those have teeth already. The **leakage guard** is written and passing
before the code it guards exists: no module outside a named allowlist may touch the
judgments, each allowed module carries a written reason, and a test fails the moment
a ranking module appears on that list. Cohort Atlas found a leak that made its result
*worse* and therefore tripped no alarm — a guard added after the code it guards is a
guard built around it. The **split guard** raises if a held-out topic turns up in a
development request.

## Tests

```sh
uv run --python 3.12 python -m folio.cli heldout
```

```sh
uv run --python 3.12 python -m unittest discover -s tests
```

387 tests, none of which need an API key or a network. The project's own
code has no runtime dependency beyond
torch and sentence-transformers, which arrived only for milestone 2 part two. The ones worth reading are the tests that
must **fail**: a judgment labelled outside `{0, 1, 2}` raises and names the file and
line; a topic missing its `<gene>` raises rather than defaulting to empty; a single
changed byte — including one *inside* a gzipped raw response — fails the manifest; a
judged PMID that is neither fetched nor explained stops the audit; a record whose
abstract contains U+2029 must still occupy exactly one line; and a gene-only topic
must not be counted as a missing variant, which is the conflation that nearly
reached this README.

Two of them assert that something *imperfect* is still present — the empty-abstract
records, and the count of them — so that a well-meaning future clean-up cannot
quietly delete the evidence of a limit.

## Layout

| Path | Contents |
| --- | --- |
| `src/folio/records.py` | Topic, Judgment and Document, and the vocabularies they refuse to bend |
| `src/folio/fetch.py` | The only module allowed to reach the network. Batched efetch, no email sent |
| `src/folio/parse.py` | Raw NIST and PubMed bytes into typed records |
| `src/folio/manifest.py` | Checksums; gzipped files are hashed by their uncompressed payload |
| `src/folio/splits.py` | The committed development / held-out split, and its guard |
| `src/folio/audit.py` | The eight audit questions and the report they write |
| `src/folio/tokenise.py` | One tokeniser. Fusions indexed both split and joined, no stemming |
| `src/folio/query.py` | Topic → query terms, four strategies and the scrambled control |
| `src/folio/index.py` | Inverted index and BM25. No trained parameters |
| `src/folio/retrieve.py` | Ranking → committed TREC run files |
| `src/folio/metrics.py` | nDCG, precision, recall, bootstrap. Cannot open a file |
| `src/folio/evaluate.py` | The only M2 module allowed to read the judgments |
| `src/folio/variants.py` | Eight shapes of gene field → a typed variant |
| `src/folio/classify.py` | Passage → variant-level, gene-level or neither |
| `src/folio/gate.py` | What may be claimed, decided upstream of any writing |
| `reports/coverage-gate.md` | The verdicts, and the rule the measurement changed |
| `src/folio/claims.py` | Typed claims: strength and sources, not prose |
| `src/folio/assemble.py` | The five checks between a writer and the page |
| `src/folio/template.py` | The bar: claims composed mechanically, no model |
| `src/folio/synth.py` | The bounded model arm. One call, ten passages |
| `src/folio/client.py` | OpenRouter, a response cache and a $3 ledger |
| `src/folio/fuse.py` | Reciprocal rank fusion. No model needed, and it runs today |
| `src/folio/embed.py` | Vector cache and manifest. The encoder is injected |
| `src/folio/dense.py` | Cosine ranking over the cached vectors |
| `src/folio/rerank.py` | Cross-encoder reordering. The scorer is injected |
| `runs/` | Six committed run files, so a score is recomputable from its ranking |
| `reports/retrieval-baseline.md` | The keyword bar, with its floor, control and intervals |
| `data/trec-pm-2019/raw/` | Every response as received, never edited. PubMed batches gzipped |
| `data/trec-pm-2019/` | `topics.jsonl`, `judgments.jsonl`, `abstracts.jsonl`, `missing.json`, `manifest.json` |
| `data/splits.json` | 20 development topics, 20 held-out, with the seed |
| `reports/corpus-audit.md` | The audit. Every figure in this README comes from it |
| `src/folio/freeze.py` | Hashes every source file. The claim "frozen before the test" made checkable |
| `src/folio/heldout.py` | The single scored pass, and the refusal to repeat it |
| `tools/reading_room.py` | Joins committed artefacts into the page. Outside the freeze, on purpose |
| `tools/room_page.py` | The markup, with every case written in so the page works without JavaScript |
| `tools/svgcheck.py` | Geometric check of all 31 plan diagrams, no browser needed |
| `docs/reading-room/` | The page, its data file and a vendored GSAP. Opens from disk |
| `docs/case-study.html` | The project in ten minutes, including where it went wrong |
| `docs/failure-review.md` | The six worst cases, against eight causes fixed before the run |
| `data/freeze.json` | The hashes the held-out number was produced under |
| `reports/heldout.md` | The one measurement that counts, and the two earlier renders beside it |
| `tests/` | 387 tests, including the leakage guard written before the code it guards |

## What this does not show

- **The corpus is the judged pool.** Folio ranks the 14,103 documents TREC
  assessors looked at, not all of PubMed. That is an easier problem, and no figure
  here should be read as performance on open search.
- **The judgments are a pool, not the whole truth.** Assessors judged what
  participating systems returned in 2019. A document nobody retrieved then is
  unjudged, and unjudged is not the same as irrelevant.
- **20 held-out topics is small.** The interval on the held-out/development
  difference runs from −0.1566 to +0.1834. It should be read, not rounded away.
- **The two sides are not exchangeable.** The held-out set holds every
  non-oncology topic in the benchmark, so any sentence of the form "held-out is
  harder" or "easier" is confounded with disease area.
- **The text is today's, the labels are 2019's.** A record's title or abstract can
  have been edited since it was judged.
- **Factual correctness of the prose is not measured.** The assembler checks
  sourcing — that every claim cites retrieved passages and that its strength is
  licensed by what it cites. A claim can cite good passages and still misstate
  them, and nothing here would catch that.
- **The gate is measured against what passages say, not against the truth.** A
  decline is correct when no retrieved passage names the variant. Whether the
  variant behaves as the gene-level evidence suggests is a question for a
  clinician and outside what this system claims.
- **The held-out set is spent.** Any later figure on those twenty topics is a
  second measurement, under a different freeze, and will say so.

## Roadmap

1. **Freeze the corpus.** Done: snapshot, audit, pre-registration, split. No model.
2. **Benchmark retrieval.** Done. Part one built the evaluator and the BM25 bar;
   part two added dense retrieval, hybrid fusion and cross-encoder reranking.
   The hybrid is the best arm, by a margin whose interval still contains zero.
3. **Add cited synthesis.** Done. The gate, then both writers behind one
   assembler. The model was measured and the template ships.
4. **Deliver and inspect.** Done. The system was frozen, the held-out twenty
   were scored once, the failures were reviewed against causes fixed
   beforehand, and the reading room, case study and this README are the
   output.

All four are complete. Each needed its own approved plan before any of its code
was written, and all seven plans are in [`docs/plans/`](docs/plans/).

