"""The bounded model arm.

One call. Ten passages. Typed claims back. There is no loop, no tool and
nothing for the model to decide to do next — the gate already settled the only
judgement that matters, which is whether a variant-specific claim is permitted
at all.

The prompt lives in ``prompt.md`` rather than in a string here, so a change to
the rules the model is given shows up in a diff.
"""

from __future__ import annotations

from pathlib import Path

from .claims import Answer, Claim, ClaimError, ResponseError, parse_response
from .classify import NEITHER, VARIANT_LEVEL, Verdict
from .gate import GENE_ONLY, NO_EVIDENCE, TopicVerdict
from .records import Document
from .variants import Variant

ARM = "model"

PROMPT_PATH = Path(__file__).with_name("prompt.md")


class SynthesisError(RuntimeError):
    pass


def system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def build_user_message(
    variant: Variant,
    disease: str,
    demographic: str,
    verdicts: list[Verdict],
    documents: dict[str, Document],
    gate_verdict: TopicVerdict,
) -> str:
    """The closed world: the case, the gate's decision, and these passages only."""
    permitted = gate_verdict.verdict not in (GENE_ONLY, NO_EVIDENCE)
    lines = [
        "## The case",
        f"- disease: {disease}",
        f"- gene and variant: {variant.raw}",
        f"- demographic: {demographic}",
        "",
        "## The gate's verdict",
        f"- {gate_verdict.verdict}",
        f"- variant-specific claims permitted: {'yes' if permitted else 'NO'}",
        "",
        "## The passages, and what each is evidence of",
        "",
    ]
    for v in verdicts:
        doc = documents.get(v.pmid)
        if doc is None:
            continue
        lines.append(f"### PMID {v.pmid} — {v.label}")
        lines.append(doc.title.strip())
        abstract = doc.abstract.strip()
        if abstract:
            lines.append(abstract)
        lines.append("")
    return "\n".join(lines)


def write(
    topic: int,
    variant: Variant,
    disease: str,
    demographic: str,
    verdicts: list[Verdict],
    documents: dict[str, Document],
    gate_verdict: TopicVerdict,
    client,
    attempt: int = 1,
) -> tuple[Answer | None, str]:
    """Ask once. Returns (answer, failure reason).

    A response that does not parse is a **failed run** (decision D49). It is not
    repaired and it is not asked for again, because retrying until something
    parses publishes a number about the retry loop rather than about the model.
    """
    user = build_user_message(
        variant, disease, demographic, verdicts, documents, gate_verdict
    )
    reply = client.complete(system_prompt(), user, attempt=attempt)
    try:
        claims, note = parse_response(reply.text)
    except ResponseError as exc:
        return None, f"unparseable response: {exc}"
    except ClaimError as exc:
        return None, f"malformed claim: {exc}"

    try:
        answer = Answer(
            topic=topic, arm=ARM, claims=tuple(claims), note=note,
            latency_ms=reply.latency_ms, cost_usd=reply.cost_usd, cached=reply.cached,
        )
    except ClaimError as exc:
        return None, f"malformed claim: {exc}"
    return answer, ""
