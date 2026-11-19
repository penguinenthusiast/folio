"""One tokeniser, used by the index and the query builder alike.

Every choice here silently decides what can be found, so they are written
down rather than left to a default.

Decision D18:

* lowercase, split on non-alphanumeric characters;
* **no stemming** — in biomedicine small differences in a name are different
  molecules, and ``PD-1`` and ``PD-L1`` must not be merged;
* a hyphenated run such as ``EML4-ALK`` is emitted **both split and joined**,
  because the literature writes fusions both ways. The audit found three
  fusion topics (12, 13, 18) whose gene symbol appears in as few as 1 of 114
  relevant documents, which is what this rule is for.

This module must never read the relevance judgments, and does not import
anything that could.
"""

from __future__ import annotations

import re

#: Runs of letters and digits. Everything else is a separator.
_WORD = re.compile(r"[a-z0-9]+")

#: Two or more alphanumeric runs joined by hyphens: ``eml4-alk``, ``pd-l1``.
_HYPHENATED = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)+")

#: Tokens shorter than this carry no retrieval signal and bloat the postings.
MIN_LENGTH = 2


def tokenise(text: str) -> list[str]:
    """Return the index terms for a piece of text, in order of appearance.

    >>> tokenise("EML4-ALK fusion in NSCLC")
    ['eml4', 'alk', 'eml4alk', 'fusion', 'in', 'nsclc']
    """
    if not text:
        return []
    lowered = text.lower()

    # Map the END offset of each hyphenated run to its joined form, so the
    # scan below stays linear. (An earlier version checked every hyphenated
    # run at every word, which made indexing the corpus take 4.2 s instead
    # of 1.7 s — correct, but quadratic in a document's hyphen count.)
    joined_at_end: dict[int, str] = {}
    for match in _HYPHENATED.finditer(lowered):
        joined_at_end[match.end()] = match.group(0).replace("-", "")

    out: list[str] = []
    for match in _WORD.finditer(lowered):
        token = match.group(0)
        if len(token) >= MIN_LENGTH:
            out.append(token)
        joined = joined_at_end.get(match.end())
        if joined is not None and len(joined) >= MIN_LENGTH:
            out.append(joined)
    return out


def unique_terms(text: str) -> list[str]:
    """Tokenise, then drop repeats while keeping first-seen order."""
    seen: set[str] = set()
    out: list[str] = []
    for token in tokenise(text):
        if token not in seen:
            seen.add(token)
            out.append(token)
    return out
