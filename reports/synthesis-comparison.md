# Folio — template against model

Milestone 3, part two. **Development topics only.**

The losing condition was fixed in the pre-registration before either arm
existed: if the model matches the template on every checkable measure,
**the template ships**. Fluency is not on the scorecard.

| Measure | template |
| --- | ---: |
| Answers produced | 20 |
| Claims produced | 29 |
| Assembler violations | 0 |
| Gate fidelity | perfect |
| Citations made | 81 |
| Cited passages judged relevant | 58.0% |
| Median latency (ms) | 0 |
| Cost | $0.0000 |

**Gate fidelity** is zero variant-level claims on the topics the gate
declined. It is structural rather than behavioural: the assembler refuses
such a claim, so anything other than perfect means the assembler is broken.

## What this does not measure

- **Factual correctness of the prose.** The assembler checks sourcing — that
  every claim cites retrieved passages that license its strength. A claim can
  cite three excellent papers and misstate what they found, and nothing here
  would notice.
- **Development topics only.** The held-out twenty remain unread.
- A malformed model response is **not retried** (decision D49), so the
  violation count is the model's rate, not a retry loop's.
