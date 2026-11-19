"""The leakage guard, written before the code it guards exists.

Pre-registration section 8: no code path that produces a ranking may read the
judgments. The evaluator is the only reader.

Milestone 1 contains no ranking module at all, which is exactly why this test
is written now. Cohort Atlas found a leak that made its result *worse* and so
tripped no alarm — nothing reached the outer test fold, so no leakage test
fired. A guard added after the code it guards is a guard built around it.

When M2 adds a retriever, it will appear in SOURCE_MODULES, will not be in
READERS, and this test will fail the moment it touches the judgments.
"""

import ast
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "folio"

#: The only modules permitted to touch relevance judgments, each with the
#: reason it is allowed. Adding an entry is a deliberate act that shows up in
#: a diff, and the reason has to be written down next to it.
#:
#: What this guard is really for: when M2 adds a retriever, it will not be on
#: this list, and this test fails the moment it reads the answer key.
READERS = {
    "fetch.py": "downloads the qrels file from NIST; never ranks anything",
    "parse.py": "parses the qrels bytes into Judgment records; never ranks anything",
    "records.py": "defines the Judgment model and loads it",
    "audit.py": "analyses the judgments — this is the evaluator's role in M1",
    "cli.py": "orchestrates snapshot, verify and audit",
}

#: Anything that reads the judgments must say so through one of these.
JUDGMENT_MARKERS = ("judgments.jsonl", "load_judgments", "qrels")


def _modules():
    return sorted(p for p in SRC.glob("*.py") if p.name != "__init__.py")


class TestLeakageGuard(unittest.TestCase):
    def test_only_declared_readers_mention_the_judgments(self):
        offenders = []
        for path in _modules():
            if path.name in READERS:
                continue
            text = path.read_text(encoding="utf-8")
            # Strip the module docstring: prose may discuss the rule.
            tree = ast.parse(text)
            body = tree.body[1:] if (
                tree.body
                and isinstance(tree.body[0], ast.Expr)
                and isinstance(tree.body[0].value, ast.Constant)
                and isinstance(tree.body[0].value.value, str)
            ) else tree.body
            code = "\n".join(ast.unparse(node) for node in body)
            for marker in JUDGMENT_MARKERS:
                if marker in code:
                    offenders.append(f"{path.name} mentions {marker!r}")
        self.assertEqual(
            offenders,
            [],
            "a module outside READERS touches the relevance judgments:\n  "
            + "\n  ".join(offenders)
            + "\n\nPre-registration section 8: the evaluator is the only reader. "
            "If this is a new ranking module, it must not read the answer key.",
        )

    def test_the_reader_allowlist_is_honest(self):
        """Every name in READERS must exist, so the list cannot rot quietly."""
        names = {p.name for p in _modules()}
        missing = sorted(set(READERS) - names)
        self.assertEqual(missing, [], f"READERS names modules that do not exist: {missing}")

    def test_every_allowed_reader_carries_a_reason(self):
        """An allowlist without reasons is an allowlist that gets padded."""
        blank = sorted(m for m, why in READERS.items() if not why.strip())
        self.assertEqual(blank, [], f"these are allowed with no reason given: {blank}")

    def test_no_ranking_module_is_quietly_on_the_allowlist(self):
        ranking_words = ("rank", "retriev", "index", "embed", "score", "gate")
        sneaky = sorted(m for m in READERS if any(w in m for w in ranking_words))
        self.assertEqual(
            sneaky,
            [],
            f"{sneaky} look like ranking modules and must not read the judgments",
        )

    def test_milestone_one_contains_no_ranking_module(self):
        """M1 retrieves nothing. Plan 01, 'Not in this plan'."""
        forbidden = {"retrieve.py", "rank.py", "index.py", "embed.py", "bm25.py",
                     "rerank.py", "gate.py", "synthesise.py"}
        present = sorted(forbidden & {p.name for p in _modules()})
        self.assertEqual(
            present,
            [],
            f"milestone 1 declared that it retrieves nothing, but {present} exists. "
            "A retriever belongs to M2 and needs its own approved plan first.",
        )

    def test_no_module_reaches_the_network_outside_fetch(self):
        """Only fetch.py may open a socket; everything else reads the snapshot."""
        offenders = []
        for path in _modules():
            if path.name == "fetch.py":
                continue
            code = path.read_text(encoding="utf-8")
            for marker in ("urlopen", "urllib.request", "http.client", "requests."):
                if marker in code:
                    offenders.append(f"{path.name} mentions {marker!r}")
        self.assertEqual(
            offenders,
            [],
            "only fetch.py may reach the network:\n  " + "\n  ".join(offenders),
        )


if __name__ == "__main__":
    unittest.main()
