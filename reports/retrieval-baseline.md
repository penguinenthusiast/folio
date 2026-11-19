# Folio — the keyword bar

Milestone 2, part one. **Development topics only** — 20 of 40.
No held-out topic is scored, inspected or read here.

Nothing in this report is trained. BM25 has no parameters fitted to this
corpus, which is the point of using it as the bar.

## The index

| | |
| --- | ---: |
| Documents | 14,097 |
| Distinct terms | 66,413 |
| Postings | 1,759,561 |
| Mean document length | 233.5 tokens |

## The four query strategies

| Run | Query fields | nDCG@10 | P@10 | Recall@100 | ceiling | judged@10 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `s1` | disease only | 0.1122 | 0.1550 | 0.1942 | 0.8060 | 68.5% |
| `s2` *(reference)* | disease + gene symbol | 0.4318 | 0.4950 | 0.3744 | 0.8060 | 99.0% |
| `s3` | disease + gene + variant tokens | 0.4483 | 0.4750 | 0.3493 | 0.8060 | 99.5% |
| `s4` | disease + gene + variant + demographic | 0.1547 | 0.1650 | 0.2768 | 0.8060 | 55.0% |
| `control-scrambled` | scrambled gene · control | 0.1076 | 0.1200 | 0.1733 | 0.8060 | 44.0% |
| `floor-shuffled` | shuffled ranking · floor | 0.2922 | 0.3700 | 0.3744 | 0.8060 | 91.5% |

Recall@100 is printed beside the ceiling the judgments allow at that cut-off.
A topic with 422 relevant documents cannot exceed 100/422, so the two columns
have to be read together.

**No winner is declared among the query strategies.** `s3` scores higher than `s2` by +0.0165 (95% CI -0.0827, +0.1307) on nDCG@10, an interval containing zero. The two cannot be told apart on these topics, so the **simpler** of them, `s2`, is used as the reference and no winner is declared.

**What the floor is, and is not.** The shuffled run takes `s2`'s own retrieved
hundred and puts it in a random order, so it measures *ordering* and nothing
else. It is not a random baseline over the corpus — that would score near zero.
Its recall@100 is identical to `s2`'s by construction, which is the tell: the
same documents are present, only arranged by chance. Read it as "what does
BM25's ranking add once the candidates are already found", not as "what does
chance give".

## Differences, not pairs

Pre-registration section 5: every comparison is a difference with a percentile
bootstrap interval over topics (2,000 resamples, seed `20191118`).

| Comparison | What it asks | nDCG@10 difference |
| --- | --- | --- |
| `s2` − `s1` | does naming the gene help? | +0.3196 (95% CI +0.2187, +0.4391) |
| `s3` − `s2` | does adding the variant help or hurt? | +0.0165 (95% CI -0.0827, +0.1307) |
| `s4` − `s3` | does the demographic add anything? | -0.2936 (95% CI -0.3995, -0.1849) |
| `s2` − control | how much of the score is the gene, not the disease? | +0.3242 (95% CI +0.2143, +0.4476) |
| `s2` − floor | does BM25's ordering beat shuffling its own results? | +0.1397 (95% CI +0.0315, +0.2475) |

**What the control actually says.** Scrambling the gene brings the score to
0.1076, against 0.1122 for asking about the disease alone —
a gap of 0.0046.
Giving the system the *wrong* gene is worth almost exactly as much as giving it
no gene at all, which is what a working control should show: the gene term is
carrying real signal rather than decorating a disease match.

## The two topics with no definitely-relevant document

Pre-registration section 4 keeps them in and reports them separately. On the
binarised secondary they score **exactly 0 whatever any system does**, because
there is nothing for them to find — a fact about the benchmark, not about a
retriever.

| Topic | nDCG@10 (`s2`) | binarised | P@10 | judged@10 |
| ---: | ---: | ---: | ---: | ---: |
| 5 | 0.9266 | 0.0000 | 0.9000 | 100.0% |
| 6 | *held out — deliberately not scored* | — | — | — |

Topic 6 — the NSCLC / EGFR D770N case this project was scoped around — fell
on the held-out side of the committed split, so it cannot be looked at here.
That is the split doing its job: the most interesting topic is exactly the
one it would be most tempting to tune against.

## What the title-only documents did

Decision D22. 476 documents in the corpus are a title and nothing else, a median
of 9 words against 234 for a full record. BM25 divides by document length, so a
short document matching one query term can rank far above its evidence.

| Run | In the top 10, across all topics | Of those, relevant |
| --- | ---: | ---: |
| `s1` | 2 | 1 |
| `s2` | 1 | 0 |
| `s3` | 1 | 0 |
| `s4` | 0 | 0 |
| `control-scrambled` | 2 | 1 |

## Per-topic, for the best strategy

The mean hides the shape. These are all 20 development topics
under `s2`, worst first.

| Topic | nDCG@10 | P@10 | Recall@100 | ceiling | judged@10 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 21 | 0.0663 | 0.1000 | 0.1705 | 0.5682 | 100.0% |
| 20 | 0.0694 | 0.1000 | 0.3878 | 1.0000 | 100.0% |
| 14 | 0.1428 | 0.2000 | 0.1731 | 1.0000 | 100.0% |
| 27 | 0.1974 | 0.5000 | 0.2033 | 0.5495 | 100.0% |
| 19 | 0.2048 | 0.2000 | 0.1159 | 1.0000 | 90.0% |
| 23 | 0.2150 | 0.3000 | 0.6000 | 1.0000 | 100.0% |
| 32 | 0.2489 | 0.2000 | 0.6800 | 1.0000 | 100.0% |
| 38 | 0.2579 | 0.3000 | 0.4531 | 1.0000 | 100.0% |
| 12 | 0.2793 | 0.2000 | 0.4545 | 1.0000 | 100.0% |
| 17 | 0.4021 | 0.4000 | 0.4615 | 1.0000 | 100.0% |
| 4 | 0.4353 | 0.7000 | 0.2287 | 0.4484 | 100.0% |
| 8 | 0.4508 | 0.8000 | 0.7857 | 1.0000 | 100.0% |
| 18 | 0.5024 | 0.4000 | 0.4474 | 0.8772 | 100.0% |
| 1 | 0.5052 | 0.7000 | 0.2011 | 0.2833 | 100.0% |
| 35 | 0.5469 | 0.6000 | 0.3190 | 0.4762 | 100.0% |
| 36 | 0.5622 | 0.5000 | 0.3878 | 1.0000 | 100.0% |
| 24 | 0.7627 | 0.9000 | 0.3590 | 1.0000 | 100.0% |
| 15 | 0.8997 | 0.9000 | 0.2139 | 0.2890 | 90.0% |
| 5 | 0.9266 | 0.9000 | 0.4196 | 0.8929 | 100.0% |
| 22 | 0.9608 | 1.0000 | 0.4265 | 0.7353 | 100.0% |

## What this does not show

- **Development topics only.** Nothing here is evidence of generalisation; the
  held-out twenty are untouched and are spent once, on a frozen system.
- **Unjudged documents count as not relevant**, the TREC convention. `judged@10`
  is printed beside every score so that assumption is visible rather than silent.
- **The corpus is the judged pool**, not all of PubMed. Ranking 14,097
  pre-filtered documents is an easier problem than open search.
- **No learned retrieval has been run.** Whether embeddings beat this bar is
  Plan 03's question, and this report makes no claim about it.
