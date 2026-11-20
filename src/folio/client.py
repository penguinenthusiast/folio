"""OpenRouter access, a response cache and a persisted spend ledger.

The conventions are Variant's and Ligand's, kept so the three projects' spend
figures are comparable:

* **temperature 0**, for the most repeatable output available;
* **every response cached** by the exact request, so repeating a run is free and
  a cached rerun cannot overwrite the trace that holds the live timing;
* **a hard cap enforced by a ledger that persists across commands**, because the
  realistic overrun is a dozen small runs rather than one big one.

Decision D46: the cap is **$3.00**. The measured estimate for this milestone is
about five cents, so that is roughly sixty times over. Variant used $10 and
spent $0.98 across 1,274 calls; Ligand used $5.

No key is needed to import this module. It is needed to call it.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

#: Decision D46, a hard cap across every run of every command.
BUDGET_USD = 3.0

ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "deepseek/deepseek-v4.1-flash"
TEMPERATURE = 0

#: Published prices for the model above, per token. Recorded so a cost can be
#: computed from a cached response without asking the provider again.
PRICE_PROMPT = 0.051e-6
PRICE_COMPLETION = 0.203e-6


class ClientError(RuntimeError):
    pass


class BudgetExceeded(ClientError):
    pass


@dataclass
class Reply:
    text: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_ms: int
    cached: bool = False


# ---------------------------------------------------------------------------


class Ledger:
    """Spend, persisted so the cap holds across separate commands."""

    def __init__(self, path: Path, limit_usd: float = BUDGET_USD):
        self.path = path
        self.limit_usd = limit_usd
        self.spent_usd = 0.0
        self.calls = 0
        if path.exists():
            d = json.loads(path.read_text(encoding="utf-8"))
            self.spent_usd = float(d.get("spent_usd", 0.0))
            self.calls = int(d.get("calls", 0))

    def check(self, about_to_spend: float = 0.0) -> None:
        if self.spent_usd + about_to_spend > self.limit_usd:
            raise BudgetExceeded(
                f"spent ${self.spent_usd:.4f} of the ${self.limit_usd:.2f} cap; "
                "this run does not start. Raising the cap is a decision, not a "
                "retry — it belongs in a plan."
            )

    def record(self, cost: float) -> None:
        self.spent_usd += cost
        self.calls += 1
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(
                {"spent_usd": round(self.spent_usd, 6), "calls": self.calls,
                 "limit_usd": self.limit_usd},
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )


# ---------------------------------------------------------------------------


def _key(model: str, system: str, user: str, attempt: int = 1) -> str:
    """Cache key, including which attempt this is.

    Without ``attempt`` the three runs decision D48 asks for would collapse into
    one call and two cache hits, identical by construction — and prediction 4,
    which asks whether repeated runs disagree, would be unmeasurable while
    appearing to have been measured. Including it keeps re-running a command
    free while making each of the three a genuine separate call.
    """
    digest = hashlib.sha256()
    for part in (model, str(TEMPERATURE), system, user, str(attempt)):
        digest.update(part.encode())
        digest.update(b"\0")
    return digest.hexdigest()[:32]


class Client:
    """One chat completion per call. No loop, no tools, nothing to decide."""

    def __init__(
        self,
        cache_dir: Path,
        ledger: Ledger,
        *,
        model: str = MODEL,
        api_key: str | None = None,
    ):
        self.cache_dir = cache_dir
        self.ledger = ledger
        self.model = model
        self._key = api_key or os.environ.get("OPENROUTER_API_KEY", "")

    @property
    def has_key(self) -> bool:
        return bool(self._key)

    def complete(self, system: str, user: str, attempt: int = 1) -> Reply:
        cache_key = _key(self.model, system, user, attempt)
        cached = self.cache_dir / f"{cache_key}.json"
        if cached.exists():
            d = json.loads(cached.read_text(encoding="utf-8"))
            return Reply(
                text=d["text"], prompt_tokens=d["prompt_tokens"],
                completion_tokens=d["completion_tokens"], cost_usd=0.0,
                latency_ms=d.get("latency_ms", 0), cached=True,
            )

        if not self._key:
            raise ClientError(
                "no OPENROUTER_API_KEY. Decision D44 leaves the key to the "
                "project owner: put it in folio/.env, which is gitignored.\n"
                "The template arm needs no key and runs offline."
            )

        self.ledger.check()
        payload = json.dumps({
            "model": self.model,
            "temperature": TEMPERATURE,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }).encode()
        request = urllib.request.Request(
            ENDPOINT, data=payload,
            headers={
                "Authorization": f"Bearer {self._key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/folio",
                "X-Title": "folio",
            },
        )
        started = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                body = json.load(response)
        except urllib.error.HTTPError as exc:
            raise ClientError(f"OpenRouter returned HTTP {exc.code}: {exc.read()[:200]}") from exc
        latency_ms = int((time.monotonic() - started) * 1000)

        try:
            text = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            raise ClientError(f"unexpected response shape: {str(body)[:200]}") from exc
        usage = body.get("usage", {})
        pt = int(usage.get("prompt_tokens", 0))
        ct = int(usage.get("completion_tokens", 0))
        cost = pt * PRICE_PROMPT + ct * PRICE_COMPLETION

        self.ledger.record(cost)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cached.write_text(
            json.dumps({
                "text": text, "prompt_tokens": pt, "completion_tokens": ct,
                "latency_ms": latency_ms, "model": self.model,
            }, indent=2) + "\n",
            encoding="utf-8",
        )
        return Reply(text=text, prompt_tokens=pt, completion_tokens=ct,
                     cost_usd=cost, latency_ms=latency_ms)


class ScriptedClient:
    """A client that returns prepared replies. Used by the tests, so the suite
    stays offline and free — as Variant's agent tests do."""

    def __init__(self, replies: list[str]):
        self._replies = list(replies)
        self.calls: list[tuple[str, str]] = []
        self.has_key = True

    def complete(self, system: str, user: str, attempt: int = 1) -> Reply:
        self.calls.append((system, user))
        if not self._replies:
            raise ClientError("the scripted client ran out of replies")
        return Reply(text=self._replies.pop(0), prompt_tokens=0,
                     completion_tokens=0, cost_usd=0.0, latency_ms=0)
