"""Typed claims: what both writers emit, instead of prose.

A claim carries its own strength and its own sources, so every check the
assembler performs is a lookup rather than an interpretation. Prose is composed
from claims that have already passed; it is never the thing that gets checked.

The usual shape is the other way round — ask a model for a paragraph, then try
to verify the paragraph. That makes verification an exercise in reading, which
is exactly the thing a machine is worst at and a hurried human skips.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

#: A claim's strength. It must be licensed by what the claim cites.
VARIANT = "variant"
GENE = "gene"
LEVELS = (VARIANT, GENE)


class ClaimError(ValueError):
    """A claim that is malformed — a bad level, no citations, empty text."""


class ResponseError(ValueError):
    """A response that is not usable at all — not JSON, or carrying no claims.

    Kept distinct from ClaimError because the comparison report counts failure
    reasons, and "did not produce JSON" and "produced JSON with a bad claim"
    are different things to know about a model.
    """


@dataclass(frozen=True)
class Claim:
    """One statement, its strength, and the passages it rests on."""

    text: str
    level: str
    cites: tuple[str, ...]

    def __post_init__(self):
        if not self.text.strip():
            raise ClaimError("a claim may not be empty")
        if self.level not in LEVELS:
            raise ClaimError(
                f"unknown level {self.level!r}; expected one of {LEVELS}. A claim "
                "must say how strong it is, so the assembler can check it."
            )
        if not self.cites:
            raise ClaimError(
                f"claim {self.text[:40]!r} cites nothing. An uncited claim cannot "
                "be checked and is therefore not allowed to exist."
            )

    def to_json(self) -> dict:
        d = asdict(self)
        d["cites"] = list(self.cites)
        return d

    @staticmethod
    def from_json(d: dict) -> "Claim":
        return Claim(
            text=str(d.get("text", "")),
            level=str(d.get("level", "")),
            cites=tuple(str(c) for c in (d.get("cites") or ())),
        )


@dataclass(frozen=True)
class Answer:
    """What one writer produced for one topic, before the assembler sees it."""

    topic: int
    arm: str
    claims: tuple[Claim, ...]
    #: The writer's own statement of what it could not say, shown to the reader.
    note: str = ""
    #: Set by the runner, not the writer.
    latency_ms: int = 0
    cost_usd: float = 0.0
    cached: bool = False

    def to_json(self) -> dict:
        return {
            "topic": self.topic,
            "arm": self.arm,
            "claims": [c.to_json() for c in self.claims],
            "note": self.note,
            "latency_ms": self.latency_ms,
            "cost_usd": self.cost_usd,
            "cached": self.cached,
        }

    @staticmethod
    def from_json(d: dict) -> "Answer":
        return Answer(
            topic=int(d["topic"]),
            arm=str(d["arm"]),
            claims=tuple(Claim.from_json(c) for c in d.get("claims", ())),
            note=str(d.get("note", "")),
            latency_ms=int(d.get("latency_ms", 0)),
            cost_usd=float(d.get("cost_usd", 0.0)),
            cached=bool(d.get("cached", False)),
        )


def parse_response(payload: str) -> tuple[list[Claim], str]:
    """Parse a model response into typed claims.

    Deliberately unforgiving. A response that does not parse is a failed run
    (decision D49) — it is not repaired, and it is not asked for again, because
    retrying until something parses publishes a number about the retry loop
    rather than about the model.
    """
    text = payload.strip()
    # Models commonly wrap JSON in a fenced block; that much is tolerated,
    # because it is a formatting habit rather than a content failure.
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ResponseError(f"the response is not JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ResponseError(f"expected an object, got {type(data).__name__}")
    raw = data.get("claims")
    if raw is None or not isinstance(raw, list):
        raise ResponseError("the response carries no 'claims' list")
    return [Claim.from_json(c) for c in raw], str(data.get("note", ""))
