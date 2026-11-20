"""Recording exactly which code will run, so the freeze is checkable.

"The system was frozen before the held-out run" is a claim, and claims in this
project are supposed to be verifiable. So the freeze is a committed file
holding a sha-256 of every source file, plus the pinned model revisions and the
gate threshold, and ``folio heldout`` refuses to run against anything else.

A git tag says which commit you *meant*; a hash says what will actually run,
and they differ more often than is comfortable — an uncommitted edit, a stale
installed copy, a file touched after the tag was cut. Since the entire value of
a held-out number rests on the system being the one that was frozen, the check
is made against the bytes that do the work.

The failure mode this prevents is not dishonesty. It is the entirely reasonable
sequence of seeing a disappointing number, noticing a real bug while looking at
it, fixing the bug because it *is* a bug, and running again. Each step is
defensible and the result is a tuned held-out score. The freeze does not stop
the fix; it stops the fix from being invisible.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

FREEZE_FILE = "freeze.json"

#: Files whose bytes decide what the pipeline does. The prompt is included even
#: though the frozen system has no model arm, because leaving it out would mean
#: a freeze that does not cover everything shipped.
SOURCE_GLOB = "*.py"
EXTRA_FILES = ("prompt.md",)


class FreezeError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_hashes(src_dir: Path) -> dict[str, str]:
    files = sorted(src_dir.glob(SOURCE_GLOB))
    files += [src_dir / name for name in EXTRA_FILES if (src_dir / name).exists()]
    return {p.name: _sha256(p) for p in sorted(set(files))}


def _commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10
        )
        return out.stdout.strip() or "unknown"
    except Exception:  # pragma: no cover - git absence is not a reason to fail
        return "unknown"


@dataclass
class Freeze:
    created: str
    commit: str
    sources: dict[str, str]
    models: dict[str, str]
    gate_threshold: int
    retrieval_run: str
    writer: str
    note: str = ""

    @property
    def digest(self) -> str:
        """One short fingerprint for the whole freeze, to stamp a report with."""
        payload = json.dumps(
            {
                "sources": self.sources,
                "models": self.models,
                "gate_threshold": self.gate_threshold,
                "retrieval_run": self.retrieval_run,
                "writer": self.writer,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest()[:16]

    def to_json(self) -> dict:
        return {
            "created": self.created,
            "commit": self.commit,
            "digest": self.digest,
            "retrieval_run": self.retrieval_run,
            "writer": self.writer,
            "gate_threshold": self.gate_threshold,
            "models": self.models,
            "sources": self.sources,
            "note": self.note,
        }

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json(), indent=2, sort_keys=False) + "\n",
                        encoding="utf-8")
        return path

    @staticmethod
    def load(path: Path) -> "Freeze":
        if not path.exists():
            raise FreezeError(
                f"no freeze at {path}. The held-out set is spent once, against a "
                "recorded system — run `folio freeze` first."
            )
        d = json.loads(path.read_text(encoding="utf-8"))
        return Freeze(
            created=d["created"], commit=d["commit"], sources=d["sources"],
            models=d["models"], gate_threshold=int(d["gate_threshold"]),
            retrieval_run=d["retrieval_run"], writer=d["writer"], note=d.get("note", ""),
        )


def build(src_dir: Path, *, models: dict[str, str], gate_threshold: int,
          retrieval_run: str, writer: str, created: str, note: str = "") -> Freeze:
    return Freeze(
        created=created, commit=_commit(), sources=source_hashes(src_dir),
        models=models, gate_threshold=gate_threshold, retrieval_run=retrieval_run,
        writer=writer, note=note,
    )


def verify(frozen: Freeze, src_dir: Path, *, gate_threshold: int,
           models: dict[str, str]) -> list[str]:
    """Every way the current system differs from the frozen one."""
    problems: list[str] = []
    now = source_hashes(src_dir)

    for name, digest in sorted(frozen.sources.items()):
        if name not in now:
            problems.append(f"{name} was in the freeze and is gone")
        elif now[name] != digest:
            problems.append(
                f"{name} has changed since the freeze "
                f"({digest[:12]}… -> {now[name][:12]}…)"
            )
    for name in sorted(set(now) - set(frozen.sources)):
        problems.append(f"{name} is new since the freeze")

    if gate_threshold != frozen.gate_threshold:
        problems.append(
            f"the gate threshold is {gate_threshold}, frozen at {frozen.gate_threshold}"
        )
    for key, revision in sorted(models.items()):
        if frozen.models.get(key) != revision:
            problems.append(
                f"model {key} is pinned at {revision[:12]}…, frozen at "
                f"{str(frozen.models.get(key))[:12]}…"
            )
    return problems


# ---------------------------------------------------------------------------
# The held-out set must be untouched before any of this means anything
# ---------------------------------------------------------------------------


#: Figures files whose digit keys are *relevance labels* (0, 1, 2), not topic
#: numbers. Named so the scan below does not read "label 2" as "topic 2" — it
#: did, on the first run of this check, and a check that cries wolf gets
#: switched off.
LABEL_KEYED = ("labels",)

#: Keys under which a digit is a topic number. Anything else digit-keyed is
#: reported rather than passed, because a figures file keyed by topic under a
#: name this list has not heard of is exactly the leak the check is for.
TOPIC_KEYED = ("per_topic", "scored", "verdicts")

#: Reports allowed to cover all forty topics, each with the reason.
#:
#: The corpus audit is the one place the judgments are read whole, and it had
#: to be: the held-out predictions in pre-registration section 13 are *about*
#: topics 6 and 25, and they could only be written because M1 counted labels
#: across all forty. What the split protects is the use of held-out topics to
#: *choose* a retriever, a threshold or a writer. Counting their labels before
#: any of those existed is the opposite of that, and it is the reason the
#: predictions could be falsifiable at all.
EXEMPT_REPORTS = {
    "audit-figures.json": "the M1 audit counts labels across all forty topics; "
                          "it produces no ranking, no verdict and no score",
}


def heldout_leaks(root: Path, heldout: set[int], *, after_run: bool = False) -> list[str]:
    """Decision D62: check the claim rather than asserting it.

    Scans every committed run file, answers file and report figure for a
    per-topic *result* on a held-out topic. The time to find a leak is before
    the measurement, not after.

    The check reports what it cannot classify. A digit-keyed block under a key
    it does not recognise comes back as a problem, not a pass, because a scan
    that quietly understands nothing is indistinguishable from a clean tree.

    ``after_run`` says a held-out report already exists, which changes what an
    artefact named for the split means. Before the first run it means a dress
    rehearsal, and a rehearsal spends the set as surely as the real thing. Once
    a run is on record it means the run happened, and refusing on it would make
    the supersede path the plan designed impossible to use — the check would
    have been armed against its own output. A held-out topic appearing in a
    *development* artefact is a leak either way, and is still refused.
    """
    problems: list[str] = []

    runs = root / "runs"
    if runs.exists():
        if not after_run:
            for path in sorted(runs.rglob("*")):
                if path.is_file() and "heldout" in path.name:
                    problems.append(
                        f"an artefact already names the held-out split: {path.name}"
                    )
        for path in sorted(runs.glob("*.run")):
            if "heldout" in path.name:
                continue
            topics = {
                int(line.split()[0])
                for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
            }
            leaked = sorted(topics & heldout)
            if leaked:
                problems.append(f"{path.name} contains held-out topics {leaked}")
        answers = runs / "answers"
        if answers.exists():
            for path in sorted(answers.glob("*.jsonl")):
                if "heldout" in path.name:
                    continue
                topics = {
                    json.loads(line)["topic"]
                    for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
                }
                leaked = sorted(topics & heldout)
                if leaked:
                    problems.append(f"{path.name} contains held-out topics {leaked}")

    reports = root / "reports"
    if reports.exists():
        for path in sorted(reports.glob("*figures.json")):
            if path.name in EXEMPT_REPORTS or "heldout" in path.name:
                continue
            problems.extend(_scan_figures(path, heldout))
    return problems


def _scan_figures(path: Path, heldout: set[int]) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    leaked: list[str] = []
    unknown: list[str] = []

    def walk(node, where: str, parent: str) -> None:
        if isinstance(node, dict):
            digits = sorted((k for k in node if k.isdigit()), key=int)
            if digits:
                if parent in TOPIC_KEYED:
                    hit = sorted(int(k) for k in digits if int(k) in heldout)
                    if hit:
                        leaked.append(f"{where} carries results for topics {hit}")
                elif parent not in LABEL_KEYED:
                    unknown.append(f"{where} ({len(digits)} digit keys)")
            for key, value in node.items():
                if not key.isdigit():
                    walk(value, f"{where}/{key}", key)
        elif isinstance(node, list):
            if "topic" in parent and all(isinstance(x, int) for x in node):
                hit = sorted(x for x in node if x in heldout)
                if hit:
                    leaked.append(f"{where} lists held-out topics {hit}")
            for item in node:
                walk(item, where, parent)

    walk(data, path.name, "")
    out = [f"{path.name}: {x}" for x in leaked]
    out += [
        f"{path.name}: cannot tell whether {x} is keyed by topic; name the key in "
        "freeze.TOPIC_KEYED or freeze.LABEL_KEYED so this check keeps meaning "
        "something" for x in unknown
    ]
    return out
