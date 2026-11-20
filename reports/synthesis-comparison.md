# Folio — template against model

Milestone 3, part two. **Development topics only.**

The losing condition was fixed in the pre-registration before either arm
existed: if the model matches the template on every checkable measure,
**the template ships**. Fluency is not on the scorecard.

| Measure | template | model |
| --- | ---: | ---: |
| Answers produced | 20 | 60 |
| Claims produced | 29 | 269 |
| Claims per answer | 1.45 | 4.48 |
| Runs the assembler rejected | 0 | 2 |
| ...rejected citations that were formatting slips | 0 | 13 |
| ...rejected citations that were fabricated | 0 | 0 |
| Gate fidelity | perfect | perfect |
| Citations made | 81 | 434 |
| Cited passages judged relevant | 58.0% | 62.4% |
| Median latency (ms) | 0 | 12,184 |
| Cost | $0.0000 | $0.0466 |

### Do repeated runs agree?

Pre-registration section 12, prediction 4: wording was expected to vary,
claims were not. What is compared is each claim's **level and citations** —
the structure the assembler checks and a reader would act on.

| Measure | template | model |
| --- | ---: | ---: |
| Topics run more than once | 0 | 20 |
| ...with identical claims every run | 0 | 1 |
| ...where even the claim count varies | 0 | 18 |

**What the rejected runs actually did.** A citation the assembler refused
is not automatically an invented source. Of the
13 citations it
rejected, **13 were formatting slips** — the bare
PMID *was* among the passages handed to the model, which wrote it with a
`PMID ` prefix — and **0 cited anything that was
never retrieved**. The model did not invent a source; it filled a typed field
untidily, which is the distinction Ligand drew about its own one rejected run.

**The rule is not being relaxed to accommodate this.** Tolerating the prefix
may well be right, and it is a change to decide in a later plan *before* the
next measurement — not one to make now, having seen which way it would move
the number.

**Gate fidelity** is zero variant-level claims on the topics the gate
declined. It is structural rather than behavioural: the assembler refuses
such a claim, so anything other than perfect means the assembler is broken.

## The four predictions, read against what happened

Pre-registration section 12, committed before either writer existed.

**1 — the template will not be beaten on correctness. PARTLY HELD, and the
prediction was too binary.** On the two hard measures the template is equal or
better: 0 rejected runs against 2, and both
arms are perfect on gate fidelity. But the model cites *better* passages —
62.4% of its citations were judged relevant against
58.0% — so it does not merely match. The pre-registered
rule said the template ships *if the model matches on every measure*; the model
neither matched nor clearly won, and the rule has no branch for that. **That is
a defect in the prediction, not in the result.**

**2 — the model will violate the assembler sometimes. HELD.**
2 of 60 runs were rejected. Zero would have
been more suspicious than a few, and would have sent me looking for a check that
never fires. Every rejected citation turned out to be a formatting slip rather
than a fabrication, which is a better outcome than the prediction anticipated.

**3 — gate fidelity will be perfect, because it is structural. HELD.**
Zero variant-level claims on declined topics, from either arm. This was never a
hope about the model's behaviour: the assembler refuses such a claim, so the
only way this number moves is if the assembler breaks.

**4 — three runs will disagree on wording, not on claims. REFUTED, and this is
the milestone's real finding.** Of
20 topics run three times, only
**1** produced the same claims
every time, and on **18** even the *number* of
claims varied between runs. Asked the same question three times with the same
passages at temperature 0, the model gives three different answers nineteen
times out of twenty.

## Which arm milestone 4 should freeze

**The template**, and not because the model failed.

The model's advantage is real but narrow: better-judged citations and about
4.5 claims an answer against the template's
1.4, which is more coverage of the same evidence. It
is bought with instability on nineteen topics in twenty, a rejection on
2 of 60 runs, 12,184 ms
a call, and a cost. The template is instant, free, deterministic and has never
been rejected.

The deciding argument is prediction 4. A tool whose whole claim is that
measurements decide cannot rest on a component that answers differently each
time it is asked — an auditor re-running a case would not see what the reader
saw. **The gate already does the work that matters**; what remains is
composition, and composition is where determinism is cheap and variance is
expensive.

Ligand reached the same conclusion about its own fixed workflow. This is the
second project in the portfolio where measuring the language model is what
kept it out of the shipped path.

## What this does not measure

- **Factual correctness of the prose.** The assembler checks sourcing — that
  every claim cites retrieved passages that license its strength. A claim can
  cite three excellent papers and misstate what they found, and nothing here
  would notice.
- **Development topics only.** The held-out twenty remain unread.
- A malformed model response is **not retried** (decision D49), so the
  violation count is the model's rate, not a retry loop's.
