"""The development / held-out split, and the guard that keeps them apart.

Pre-registration section 1. Committed in milestone 1, by a seed recorded here,
and never recomputed. A split chosen after seeing scores is not a split.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

SEED = 20191118
SPLIT_NAMES = ("dev", "heldout")

#: Stratify on these so that one side does not take every lung-cancer topic.
LUNG = ("lung",)


class SplitError(RuntimeError):
    pass


def _stratum(disease: str) -> str:
    d = disease.lower()
    return "lung" if any(k in d for k in LUNG) else "other"


def build(topics) -> dict:
    """Half the topics to each side, stratified by lung versus other."""
    by_stratum: dict[str, list[int]] = {}
    for t in topics:
        by_stratum.setdefault(_stratum(t.disease), []).append(t.number)

    rng = random.Random(SEED)
    dev: list[int] = []
    heldout: list[int] = []
    for stratum in sorted(by_stratum):
        numbers = sorted(by_stratum[stratum])
        rng.shuffle(numbers)
        half = len(numbers) // 2
        dev.extend(numbers[:half])
        heldout.extend(numbers[half:])

    # An odd stratum can tip the balance; move topics until the sides are level.
    while len(dev) - len(heldout) > 1:
        heldout.append(dev.pop())
    while len(heldout) - len(dev) > 1:
        dev.append(heldout.pop())

    return {
        "seed": SEED,
        "stratified_by": "lung cancer versus other disease",
        "dev": sorted(dev),
        "heldout": sorted(heldout),
        "rule": (
            "Held-out topics may be scored once per system, and only after that "
            "system is frozen. Development topics carry all tuning."
        ),
    }


def write(path: Path, split: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(split, indent=2) + "\n", encoding="utf-8")
    return path


def load(path: Path) -> dict:
    if not path.exists():
        raise SplitError(f"no split at {path} — run `folio snapshot` first")
    return json.loads(path.read_text(encoding="utf-8"))


def topics_in(split: dict, name: str) -> list[int]:
    if name not in SPLIT_NAMES:
        raise SplitError(f"unknown split {name!r}; expected one of {SPLIT_NAMES}")
    return list(split[name])


def guard(split: dict, name: str, topic_numbers) -> None:
    """Raise if topics from the other side of the split slipped in.

    Pre-registration section 1. Asking for a development metric while a
    held-out topic is in the set is a mistake the run must not absorb.
    """
    allowed = set(topics_in(split, name))
    other = set(topics_in(split, "heldout" if name == "dev" else "dev"))
    seen = set(int(n) for n in topic_numbers)
    intruders = sorted(seen & other)
    if intruders:
        raise SplitError(
            f"split guard: asked for '{name}' but these topics belong to the "
            f"other side: {intruders}"
        )
    unknown = sorted(seen - allowed - other)
    if unknown:
        raise SplitError(f"split guard: topics not in any split: {unknown}")
