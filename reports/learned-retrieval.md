# Folio — the learned arms

Milestone 2, part two. **Development topics only** — 20 of 40.
No held-out topic is scored, inspected or read here.

Every model is pretrained and used as published. Nothing is fine-tuned on this
corpus, so there is no training set and no fitted model file. Each model is
pinned by revision SHA (decision D25).

The bar is `bm25-s2` at nDCG@10 **0.4318**.

## Every arm, and its control

| Arm | nDCG@10 | P@10 | Recall@100 | judged@10 | its control |
| --- | ---: | ---: | ---: | ---: | ---: |
| `bm25-s2` *(the bar)* | 0.4318 | 0.4950 | 0.3744 | 99.0% | 0.1076 |
| `dense-bio` | 0.4225 | 0.5100 | 0.4554 | 90.5% | 0.1223 |
| `dense-general` | 0.3811 | 0.4600 | 0.3617 | 90.0% | 0.0978 |
| `hybrid-bio` | 0.4996 | 0.5950 | 0.4419 | 99.5% | 0.1467 |
| `rerank-bio` | 0.4939 | 0.5750 | 0.3744 | 95.5% | 0.1198 |

A control is the same arm asked about the right disease with **another topic's
gene** (pre-registration section 6). Milestone 2 part one measured what a
collapsed control looks like: BM25's fell to 0.1076 against 0.1122 for the
disease alone. **An arm whose control does not fall toward that level is
scoring on the disease and ignoring the gene**, whatever its headline says.

## Differences from the bar

Pre-registration section 5: a difference with a percentile bootstrap interval
over topics (2,000 resamples, seed `20191118`), never two
scores side by side.

| Comparison | What it asks | nDCG@10 difference |
| --- | --- | --- |
| `dense-bio` − `bm25-s2` | does a learned embedding beat exact keyword matching here? | -0.0093 (95% CI -0.1114, +0.0889) |
| `dense-general` − `bm25-s2` | does a learned embedding beat exact keyword matching here? | -0.0507 (95% CI -0.1571, +0.0438) |
| `hybrid-bio` − `bm25-s2` | do keyword and dense recover more together than apart? | +0.0677 (95% CI -0.0040, +0.1480) |
| `rerank-bio` − `bm25-s2` | does reading query and document together improve the order? | +0.0621 (95% CI -0.0158, +0.1403) |

## What the predictions said, and what happened

- **Prediction 1 held: dense retrieval alone does not beat the bar.** `dense-bio` scores 0.4225 against the bar's 0.4318, a difference of -0.0093 (95% CI -0.1114, +0.0889). The interval contains zero, so the honest statement is that the two cannot be told apart — not that keyword search wins. The reason the prediction was made still stands: the bar's score rests on matching a rare literal token, which is what embeddings are worst at.
- **Prediction 2 held in direction: the hybrid is the best arm** at 0.4996, +0.0677 (95% CI -0.0040, +0.1480) over the bar. **The interval includes zero by 0.0040**, so this is the best arm rather than a demonstrated improvement, and twenty development topics is not enough to settle it. It is also the highest-scoring arm overall.
- **Prediction 3 held exactly: the reranker reorders and nothing else.** Its recall@100 is 0.374421 against the bar's 0.374421 — identical to the last decimal, as it must be, since it only reorders the bar's own top 100. On ordering it gains +0.0621 (95% CI -0.0158, +0.1403).
- `dense-bio`'s control falls to 0.1223 against 0.1122 for the disease alone, so the gene is carrying real signal in this arm.
- `dense-general`'s control falls to 0.0978 against 0.1122 for the disease alone, so the gene is carrying real signal in this arm.
- `hybrid-bio`'s control falls to 0.1467 against 0.1122 for the disease alone, so the gene is carrying real signal in this arm.
- `rerank-bio`'s control falls to 0.1198 against 0.1122 for the disease alone, so the gene is carrying real signal in this arm.
- **Prediction 5 held in direction: the biomedical model beats the general one** by +0.0414 (95% CI -0.0583, +0.1450) on nDCG@10 (0.4225 against 0.3811). The interval contains zero, so on twenty topics this is a direction rather than a settled margin — but it is the direction the download was bought for.
- **Not predicted, and the most useful thing here: `dense-bio` finds 22% more relevant documents than the bar** (recall@100 0.4554 against 0.3744) while ranking them slightly worse (0.4225 against 0.4318). That is the mechanism behind prediction 2 made visible: the dense arm contributes coverage and the keyword arm contributes order, which is exactly why fusing them beats either. It also says what a milestone 3 gate should read — the dense arm is the better source of candidates even though it is the worse ranker.

## What this does not show

- **Development topics only.** Four arms were tried here; trying several and
  keeping the best is how a result gets invented by luck. The held-out twenty
  are unread and are spent once, in milestone 4, on a frozen system.
- **No fine-tuning**, so none of these numbers reflects adaptation to this
  corpus — but the *choice* among four arms was made on these topics, and that
  choice is itself a form of fitting.
- **The corpus is the judged pool**, not all of PubMed.
- **Unjudged documents count as not relevant.** `judged@10` is printed beside
  every score so that assumption stays visible.
