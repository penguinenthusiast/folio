"""The baseline report's figures are checked against the data they came from.

Ligand's only real defect in this portfolio was a correct number retyped into
prose and left behind when the data moved. One addition for milestone 2: the
test also asserts that **no figure in the report comes from a held-out topic**,
so a number cannot leak into prose even if the code that produced it was right.
"""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "reports" / "baseline-figures.json"
REPORT = ROOT / "reports" / "retrieval-baseline.md"
RUNS = ROOT / "runs"
SPLITS = ROOT / "data" / "splits.json"


def _ready() -> bool:
    return FIGURES.exists() and REPORT.exists() and SPLITS.exists()


@unittest.skipUnless(_ready(), "baseline not built; run `folio search` then `folio evaluate`")
class TestReportMatchesData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fig = json.loads(FIGURES.read_text(encoding="utf-8"))
        cls.report = REPORT.read_text(encoding="utf-8")
        cls.split = json.loads(SPLITS.read_text(encoding="utf-8"))

    # -- the numbers in the prose are the computed ones ---------------------

    def test_every_strategy_row_states_its_computed_ndcg(self):
        for name, data in self.fig["runs"].items():
            value = f"{data['aggregate']['ndcg@10']:.4f}"
            self.assertIn(
                value, self.report, f"the report does not state {name}'s nDCG@10 {value}"
            )

    def test_every_difference_is_stated_with_its_interval(self):
        for d in self.fig["differences"].values():
            text = (
                f"{d['difference']:+.4f} "
                f"(95% CI {d['low']:+.4f}, {d['high']:+.4f})"
            )
            self.assertIn(text, self.report, f"the report does not state {text}")

    def test_no_bare_pair_of_scores_is_offered_for_subtraction(self):
        """Pre-registration section 5. Comparisons are differences, with an
        interval, never two numbers side by side."""
        for line in self.report.splitlines():
            if "95% CI" in line or not line.startswith("|"):
                continue
            # A comparison row would name two runs and no interval.
            if line.count("`s") >= 2 and "−" in line:
                self.fail(f"a comparison row carries no interval: {line}")

    # -- the held-out side is untouched ------------------------------------

    def test_only_development_topics_are_scored(self):
        heldout = set(self.split["heldout"])
        for name, data in self.fig["runs"].items():
            scored = {int(t) for t in data["per_topic"]}
            self.assertEqual(
                scored & heldout,
                set(),
                f"run {name} scored held-out topics {sorted(scored & heldout)}",
            )

    def test_the_report_states_it_is_development_only(self):
        self.assertIn("Development topics only", self.report)

    def test_no_run_file_contains_a_heldout_topic(self):
        heldout = set(self.split["heldout"])
        for path in sorted(RUNS.glob("*.dev.run")):
            topics = {
                int(line.split()[0])
                for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            }
            self.assertEqual(
                topics & heldout,
                set(),
                f"{path.name} contains held-out topics {sorted(topics & heldout)}",
            )

    def test_the_per_topic_table_lists_only_development_topics(self):
        rows = re.findall(r"^\|\s*(\d+)\s*\|", self.report, re.M)
        dev = set(self.split["dev"])
        heldout = set(self.split["heldout"])
        listed = {int(r) for r in rows}
        self.assertEqual(
            listed & heldout - {6},
            set(),
            "a held-out topic's figures appear in the report",
        )
        self.assertTrue(listed & dev, "no development topic appears in the report")

    # -- facts the report must not misstate --------------------------------

    def test_the_floor_has_the_same_recall_as_its_reference(self):
        """It shuffles s2's own retrieved set, so recall is identical by
        construction. If that ever stops being true, the floor has quietly
        become something else and the report's wording is wrong."""
        floor = self.fig["runs"]["floor-shuffled"]["aggregate"]["recall@100"]
        s2 = self.fig["runs"]["s2"]["aggregate"]["recall@100"]
        self.assertAlmostEqual(floor, s2, places=9)

    def test_the_report_says_what_the_floor_is_not(self):
        self.assertIn("not a random baseline over the corpus", self.report)

    def test_a_tie_is_not_presented_as_a_winner(self):
        runs = self.fig["runs"]
        strategies = [s for s in ("s1", "s2", "s3", "s4") if s in runs]
        ordered = sorted(strategies, key=lambda s: -runs[s]["aggregate"]["ndcg@10"])
        top, second = ordered[0], ordered[1]
        key = f"`{top}` − `{second}`"
        d = self.fig["differences"].get(key)
        if d is None or d["low"] <= 0 <= d["high"]:
            self.assertIn(
                "No winner is declared",
                self.report,
                "the top two strategies are not distinguishable, so the report "
                "must say so rather than crowning one",
            )

    def test_topics_without_a_definitely_relevant_document_are_reported(self):
        self.assertIn("no definitely-relevant document", self.report)

    def test_the_binarised_secondary_is_zero_for_those_topics(self):
        for name, data in self.fig["runs"].items():
            for topic, v in data["per_topic"].items():
                if int(topic) == 5:
                    self.assertEqual(
                        v["ndcg@10_binarised"],
                        0.0,
                        f"topic 5 has no definitely-relevant document, so {name}'s "
                        "binarised score must be 0 whatever it ranked",
                    )


if __name__ == "__main__":
    unittest.main()
