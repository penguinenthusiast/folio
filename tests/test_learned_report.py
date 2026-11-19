"""The learned-arms report is checked against the data it came from.

The important one here is the reranker's recall identity. Prediction 3 says
reranking reorders and nothing else, so its recall@100 must equal the bar's
exactly. That is asserted against the real committed runs, not a fixture — if
it ever stops holding, the reranker is adding or dropping documents and every
figure it produces is measuring something other than reordering.
"""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "reports" / "learned-figures.json"
REPORT = ROOT / "reports" / "learned-retrieval.md"
SPLITS = ROOT / "data" / "splits.json"
RUNS = ROOT / "runs"
EMBEDDINGS = ROOT / "data" / "embeddings"


def _ready() -> bool:
    return FIGURES.exists() and REPORT.exists() and SPLITS.exists()


@unittest.skipUnless(_ready(), "learned arms not run; see `folio learned`")
class TestLearnedReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fig = json.loads(FIGURES.read_text(encoding="utf-8"))
        cls.report = REPORT.read_text(encoding="utf-8")
        cls.split = json.loads(SPLITS.read_text(encoding="utf-8"))
        cls.runs = cls.fig["runs"]

    # -- prediction 3's invariant, on the real runs ------------------------

    def test_the_reranker_leaves_recall_exactly_unchanged(self):
        """Pre-registration section 11, prediction 3.

        The reranker only reorders the bar's own top 100, so the proportion of
        relevant documents among them cannot move. Any change means documents
        were added or dropped — a defect, not a result.
        """
        bar = self.runs["bm25-s2"]["aggregate"]["recall@100"]
        rerank = self.runs["rerank-bio"]["aggregate"]["recall@100"]
        self.assertAlmostEqual(bar, rerank, places=12)

    def test_the_reranked_run_holds_the_same_documents_per_topic(self):
        def docs_of(name):
            out = {}
            for line in (RUNS / f"{name}.dev.run").read_text(encoding="utf-8").splitlines():
                if line.strip():
                    topic, _q0, pmid, *_ = line.split()
                    out.setdefault(int(topic), set()).add(pmid)
            return out

        before, after = docs_of("bm25-s2"), docs_of("rerank-bio")
        self.assertEqual(set(before), set(after))
        for topic in before:
            self.assertEqual(before[topic], after[topic], f"topic {topic} changed")

    def test_the_reranked_run_is_not_merely_the_same_order(self):
        """If nothing moved, the cross-encoder did nothing and the gain is a lie."""
        def order_of(name):
            out = {}
            for line in (RUNS / f"{name}.dev.run").read_text(encoding="utf-8").splitlines():
                if line.strip():
                    topic, _q0, pmid, *_ = line.split()
                    out.setdefault(int(topic), []).append(pmid)
            return out

        before, after = order_of("bm25-s2"), order_of("rerank-bio")
        changed = sum(1 for t in before if before[t] != after[t])
        self.assertGreater(changed, 0, "the reranker left every ranking untouched")

    # -- the held-out side is still untouched ------------------------------

    def test_no_learned_run_contains_a_heldout_topic(self):
        heldout = set(self.split["heldout"])
        for path in sorted(RUNS.glob("*.dev.run")):
            topics = {
                int(line.split()[0])
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            }
            self.assertEqual(
                topics & heldout, set(), f"{path.name} contains held-out topics"
            )

    def test_every_scored_arm_covers_only_development_topics(self):
        heldout = set(self.split["heldout"])
        for name, data in self.runs.items():
            scored = {int(t) for t in data["per_topic"]}
            self.assertEqual(scored & heldout, set(), f"{name} scored held-out topics")

    # -- the prose matches the figures -------------------------------------

    def test_every_arm_states_its_computed_score(self):
        for name, data in self.runs.items():
            if name.endswith("-control"):
                continue
            self.assertIn(
                f"{data['aggregate']['ndcg@10']:.4f}", self.report,
                f"the report does not state {name}'s nDCG@10",
            )

    def test_every_difference_is_stated_with_its_interval(self):
        for d in self.fig["differences"].values():
            text = f"{d['difference']:+.4f} (95% CI {d['low']:+.4f}, {d['high']:+.4f})"
            self.assertIn(text, self.report, f"the report does not state {text}")

    def test_an_improvement_whose_interval_contains_zero_is_not_claimed_as_proven(self):
        """Every arm's gain here straddles zero. The report must say so rather
        than presenting the best number as a demonstrated improvement."""
        straddles = [
            k for k, d in self.fig["differences"].items() if d["low"] <= 0 <= d["high"]
        ]
        if straddles:
            self.assertIn("interval includes zero", self.report)

    def test_each_arm_is_reported_beside_its_control(self):
        for name in self.runs:
            if name.endswith("-control") or name == "bm25-s2":
                continue
            self.assertIn(
                f"{name}-control", self.runs,
                f"{name} was scored without the control section 6 requires",
            )

    # -- the pinned models are recorded ------------------------------------

    def test_the_embedding_manifests_record_a_full_revision_sha(self):
        for manifest in sorted(EMBEDDINGS.glob("*/manifest.json")):
            data = json.loads(manifest.read_text(encoding="utf-8"))
            for part in data["revision"].split("+"):
                self.assertRegex(
                    part, r"^[0-9a-f]{40}$",
                    f"{manifest.parent.name} is not pinned to a revision SHA",
                )

    def test_the_vectors_themselves_are_not_committed(self):
        """Decision D30: reproducible from committed inputs, so not in git."""
        ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("data/embeddings/*/vectors.f32", ignored)
        self.assertIn("data/embeddings/*/pmids.txt", ignored)


if __name__ == "__main__":
    unittest.main()
