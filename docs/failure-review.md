# Folio — the failure review

**Written after the held-out run, against the eight causes fixed in Plan 06
(decision D58) before it.** The list cannot be extended now. Where a failure
does not fit it, that is recorded as a shortcoming of the list rather than
patched by adding a ninth cause — a cause list written while reading failures
is a list of excuses.

The eight:

1. retrieval missed it
2. the gate was too cautious
3. the gate was too permissive
4. the corpus cannot answer
5. the variant was mistyped
6. the matching rule missed a spelling
7. the judgment looks wrong
8. our harness, not the system

> **In plain terms.** Before running the system on the twenty topics it had
> never seen, the project wrote down the only eight explanations it would be
> allowed to give for a bad result. The reason is simple: once you are looking
> at a disappointing number, every explanation that occurs to you is one that
> makes the number less your fault. Fixing the vocabulary first means the
> explanation has to be chosen rather than invented.

---

## The headline: it is retrieval, not the gate

Six topics scored below 0.30 on nDCG@10. **Five of them are retrieval
failures. Not one is a gate error.**

| Topic | Case | nDCG@10 | judged@10 | Cause |
| --- | --- | ---: | ---: | --- |
| 40 | malignant hyperthermia / RYR1 | 0.0793 | 100% | retrieval missed it |
| 33 | long QT syndrome / KCNQ1 | 0.1312 | 100% | retrieval missed it |
| 7 | non-small cell lung cancer / EGFR (T790M) | 0.1864 | 30% | our harness, not the system |
| 3 | prostate cancer / ATM deletion | 0.2141 | 100% | retrieval missed it |
| 31 | aortic aneurysm / ACTA2 | 0.2499 | 100% | retrieval missed it |
| 10 | mucosal melanoma / KIT (L576P), KIT amplification | 0.2967 | 100% | retrieval missed it |

Causes 2 and 3 — *the gate was too cautious*, *the gate was too permissive* —
were both on the list, and neither was used. That is worth stating plainly
because the gate is the part of this project that is novel, and the part a
reader should be most sceptical of. On its one unseen outing it permitted
seven variant-specific claims and refused four, and no topic's poor score is
attributable to the decision it made.

This is not the gate being vindicated. It is the gate not being the binding
constraint: a refusal costs nothing in nDCG, because nDCG scores the ranking
and the gate does not touch the ranking. What the table says is narrower and
still useful — **when the system did badly, it did badly at finding documents,
and the part that decides what may be claimed was not implicated.**

---

## Topic 40 — malignant hyperthermia / RYR1 — nDCG@10 0.0793

The worst topic in the run, and the one with no excuse available.

Eight documents are judged relevant. **All eight contain the string "malignant
hyperthermia". Seven of the eight contain "RYR1".** The query carries both
terms. Two of the eight reached the top 100; one reached the top 10.

**Cause: retrieval missed it.** Not the corpus (the documents are there), not
the matching rule (the gate never got the chance), not the judgments. BM25 and
a biomedical bi-encoder, fused, failed to rank eight lexically obvious
documents out of 14,103.

The likely mechanism, stated as a hypothesis and not a measurement: the corpus
is the pooled judgment set across all forty topics and is therefore dominated
by oncology abstracts, many of which discuss *hyperthermia* as a treatment
modality and *ryanodine receptors* in other contexts. A topic with eight
relevant documents in a corpus built around other topics is a needle in
somebody else's haystack. Testing that would mean measuring on a corpus this
project does not have, so it stays a hypothesis.

---

## Topic 33 — long QT syndrome / KCNQ1 — nDCG@10 0.1312

The most interesting failure in the run, because the retrieval looks right and
is wrong.

**The top five retrieved documents all name long QT syndrome and KCNQ1. All
five were judged explicitly not relevant.** Two of them are literally titled
`Gene symbol: KCNQ1. Disease: Long QT syndrome.` Meanwhile the five documents
that *are* relevant are genotype–phenotype studies — the effect of genotype on
clinical course, the effectiveness of beta-blockers by genotype — and two of
them never name KCNQ1 in title or abstract at all.

So the assessor's notion of relevance for this topic is "evidence that bears on
how to treat *this patient*", and the retriever's notion is "documents about
this disease and this gene". Those come apart completely here.

**Cause: retrieval missed it.** It is tempting to reach for *the judgment looks
wrong* — a document titled with exactly the disease and exactly the gene,
marked irrelevant, feels like an error. It is not one. TREC Precision Medicine
asks for documents useful for treating a described patient, and a gene-symbol
stub is useful to nobody. The retriever answered a different question well.

> **In plain terms.** The system found papers that match the words in the
> question. The question was not really about words — it was about which
> papers would help a doctor decide what to do. On this topic those two things
> had almost no overlap, and nothing in Folio's design notices the difference.

---

## Topic 7 — NSCLC / EGFR T790M — nDCG@10 0.1864

**Only 3 of the top 10 documents carry a relevance label at all** (judged@10 =
30%, against 100% on sixteen of the twenty topics). All three judged documents
are relevant, at labels 1, 2 and 1. The other seven were never assessed, and
nDCG scores an unassessed document as irrelevant.

So the score of 0.1864 is not a measurement of this topic's retrieval. Among
documents anybody judged, precision is 3 of 3.

**Cause: our harness, not the system** — and this is the nearest fitting cause
rather than a good one.

**The cause list has no category for "the judged pool does not cover what we
retrieved".** That is what happened, and it is neither a harness bug nor a
wrong judgment: it is the standard, documented incompleteness of a pooled test
collection, interacting with a scoring convention this project chose. The
closest of the eight is cause 8 because the convention is ours. Recording the
gap is the honest move; adding a ninth cause now is not.

This is also exactly why `judged@10` is reported beside every nDCG figure in
this project rather than kept in an appendix. Without it, topic 7 looks like
the second-worst retrieval in the run.

---

## Topic 3 — prostate cancer / ATM deletion — nDCG@10 0.2141

A ranking failure rather than a recall failure. 15 of the 18 relevant
documents reached the top 100 — recall@100 of 0.833 against a ceiling of
1.000 — and 3 of them reached the top 10. The documents were found and then
placed below irrelevant ones.

**Cause: retrieval missed it.**

**The gate's refusal here was checked and was correct.** All ten of the top ten
name ATM. **Not one contains "deletion", "deleted", "deletions" or "loss"** —
the four words the deletion matcher looks for. They are papers about ATM
activation, ATM polymorphisms, ATM inhibition and germline ATM mutations. There
was no passage saying ATM was *deleted*, so declining a deletion-specific claim
was reading the evidence correctly, not being timid. Had this been scored as
*the gate was too cautious* without that check, the review would have invented
a gate problem out of a retrieval problem.

---

## Topic 31 — aortic aneurysm / ACTA2 — nDCG@10 0.2499

16 relevant documents, 12 within the top 100 (recall@100 0.750, ceiling 1.000),
2 in the top 10. The same shape as topic 3: found, then ranked badly.

**Cause: retrieval missed it.**

---

## Topic 10 — mucosal melanoma / KIT (L576P), KIT amplification — nDCG@10 0.2967

83 relevant documents, recall@100 0.566 against a ceiling of 1.000, P@10 0.50.
Mediocre rather than broken.

**Cause: retrieval missed it** — for the score.

**But this topic exposes a real limit in the variant parser, and it is not a
retrieval limit.** The gene field names **two alterations**: a point mutation
and an amplification. The parser consumed `L576P`, typed the topic as a point
mutation, and left `amplification` in the remainder, where nothing reads it. So
the gate reasoned about one of the two alterations and could not have licensed
an amplification-level claim however much evidence the corpus held.

That is **cause 8, our harness, not the system**, recorded here rather than in
the table because it did not cause the low nDCG. It is the clearest piece of
scoped-out work the run produced: the parser handles one alteration per topic,
and TREC's topics do not always have one.

---

## The causes nobody used, and what that is worth

* **the gate was too cautious** — unused. Checked explicitly on topic 3, where
  it was the obvious suspicion, and refuted by reading the passages.
* **the gate was too permissive** — unused. Topics 6 and 25, the two cases
  pre-registration section 13 named as the ones that would prove this project
  had failed, were both declined.
* **the corpus cannot answer** — unused, and it is important that it is unused.
  On every topic above, the relevant documents are in the corpus. The failures
  are failures of finding, not of coverage. "The corpus cannot answer" is the
  most available excuse in retrieval work and it was available here; it was not
  true of any of these six.
* **the variant was mistyped** — unused. All eleven variant-naming held-out
  topics parsed. The remainder field on topic 10 is a parser limit, not a
  mistype.
* **the matching rule missed a spelling** — unused on these six. The M2b work
  had already found and fixed the version of this that mattered (173 legitimate
  matches like `BRAFV600E` were failing a strict word boundary); seven
  hyphenated forms remain a stated limit.
* **the judgment looks wrong** — unused, and deliberately so on topic 33, where
  it was tempting.

Five of eight causes went unused. A review that used all eight would be
suspicious; a review that used one would be lazy. What the distribution says is
that this system's weakness is concentrated in one place.

---

## What this review changes, and what it does not

**It changes nothing about the held-out numbers.** They are what they are,
under freeze `567ba3d8f5b9676e`, and the pre-registration fixed in advance that
a bad number would be reported as it stands. Nothing here is a reason to re-run
anything.

**What it hands to the next piece of work**, in order of how much the evidence
supports it:

1. **Retrieval is the binding constraint, and it fails hardest outside
   oncology.** Three of the six worst topics are the non-oncology cases that
   development never contained. Any further work on this system that is not
   about retrieval is work on the wrong part.
2. **The split was stratified on the wrong variable.** `splits.json` records
   `stratified_by: lung cancer versus other disease`, which put all six
   non-oncology topics on the held-out side. This cannot be fixed for this
   project — re-splitting now would mean re-spending a set already spent — but
   it is the first thing to get right in the next one.
3. **The parser handles one alteration per topic.** Topic 10 names two.
4. **The cause list needs a category for pool incompleteness.** Topic 7 was
   forced into "our harness"; the real answer is that the judgments do not
   cover what we retrieved, which is neither our bug nor a wrong judgment.

**What it does not license.** None of this is evidence about the gate's
accuracy in any absolute sense. The gate was measured on eleven variant-naming
topics, of which two were the cases chosen in advance as decisive. Eleven
topics support "it did not collapse and it got the two decisive cases right".
They do not support a decline rate, a precision figure, or a claim that the
approach generalises.
