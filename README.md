# Folio

Folio is an evidence-first reading room for precision-oncology literature.

> **What Folio will promise.** It retrieves published abstracts for one
> precision-oncology case — a disease, a gene variant and a demographic — from a
> frozen, dated corpus, and ranks them. It reports retrieval quality against
> relevance judgments **it did not write**, never against its own labels. Every
> claim it states must point at a passage it actually retrieved, and it declines
> to synthesise at all when nothing it retrieved names both the disease and the
> variant. It reports recall beside the ceiling the judgments allow, never as
> though the ceiling were 100%.

A research tool. It summarises published literature for human review and does not
recommend treatment.

The scope is in the [corpus brief](docs/corpus-brief.md), and what the later
milestones are allowed to do is fixed in the
[pre-registration](docs/pre-registration.md), committed before any retrieval code
existed. Each build step has an HTML plan approved before any of its code was
written: [01 freezing the corpus and auditing the judgments](docs/plans/plan-01-corpus-audit.html).

**Milestone 1 fits nothing and retrieves nothing.** It ends with a frozen corpus,
an audit report and a pre-registration file. There is no retriever, no index, no
query and no score anywhere in this repository, and a test fails if one appears
before its plan is approved.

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

From the Folio folder, with Python 3.12. **No dependencies** — the audit is
standard library only, and nothing here needs an account, an API key or any
spending.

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
uv run --python 3.12 python -m unittest discover -s tests
```

213 tests, no dependencies, no network. The ones worth reading are the tests that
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
| `tests/` | 213 tests, including the leakage guard written before the code it guards |

## What this does not show

- **The corpus is the judged pool.** Folio ranks the 14,103 documents TREC
  assessors looked at, not all of PubMed. That is an easier problem, and no figure
  here should be read as performance on open search.
- **The judgments are a pool, not the whole truth.** Assessors judged what
  participating systems returned in 2019. A document nobody retrieved then is
  unjudged, and unjudged is not the same as irrelevant.
- **20 held-out topics is small.** Rates computed on it will be indicative, not
  precise, and will be reported that way.
- **The text is today's, the labels are 2019's.** A record's title or abstract can
  have been edited since it was judged.
- **Nothing has been retrieved or scored yet.** Milestone 1 makes no claim about
  how well anything works, because nothing works yet.

## Roadmap

1. **Freeze the corpus.** Done: snapshot, audit, pre-registration, split. No model.
2. **Benchmark retrieval.** Part one done: the evaluator, four query strategies,
   the BM25 bar, a floor and the control. Part two is built and tested but not
   yet run — the encoder and the pairwise scorer are injected, so fusion,
   caching, dense ranking and the rerank invariant are all covered offline
   against fakes. The arms that need a model wait on one install
   (`uv add torch sentence-transformers`), which is the project owner's to run.
3. **Add cited synthesis.** Structured evidence behind the coverage gate, every
   claim checked against a retrieved passage.
4. **Deliver and inspect.** Held-out topics, a failure review, and the reading room.

Each needs its own approved plan before any of its code is written.
