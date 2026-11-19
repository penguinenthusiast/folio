"""Every figure in the prose is checked against the data it came from.

Ligand's only real defect in this portfolio was a correct number, correctly
computed, retyped into prose and left behind when the data moved — prose was
the one place where nothing checked. This test is that check.

It reads the README, the audit report and Plan 01, pulls the figures back out
of them, and compares them with a fresh computation from the frozen snapshot.
If the snapshot has not been built, the whole case is skipped rather than
passing vacuously.
"""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "trec-pm-2019"
FIGURES = ROOT / "reports" / "audit-figures.json"
README = ROOT / "README.md"
REPORT = ROOT / "reports" / "corpus-audit.md"
PLAN = ROOT / "docs" / "plans" / "plan-01-corpus-audit.html"


def _snapshot_ready() -> bool:
    return FIGURES.exists() and (DATA / "abstracts.jsonl").exists()


@unittest.skipUnless(_snapshot_ready(), "snapshot not built; run `folio snapshot` first")
class TestProseMatchesData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fig = json.loads(FIGURES.read_text(encoding="utf-8"))
        cls.readme = README.read_text(encoding="utf-8")
        cls.report = REPORT.read_text(encoding="utf-8")
        cls.plan = PLAN.read_text(encoding="utf-8")

    # -- the figures the prose states must be the computed ones ------------

    def test_headline_counts_appear_in_the_readme(self):
        ls = self.fig["label_spread"]
        for value in (
            f"{ls['judgments']:,}",
            f"{ls['labels']['0']:,}",
            f"{ls['labels']['1']:,}",
            f"{ls['labels']['2']:,}",
        ):
            self.assertIn(value, self.readme, f"README does not state {value}")

    def test_document_counts_appear_in_the_readme(self):
        it = self.fig["integrity"]
        self.assertIn(f"{it['judged']:,}", self.readme)
        self.assertIn(f"{it['fetched']:,}", self.readme)
        self.assertIn(str(it["missing"]), self.readme)

    def test_unanswerable_topics_are_stated_with_their_real_counts(self):
        un = self.fig["unanswerable"]
        self.assertEqual(un["count"], 2)
        for row in un["topics"]:
            self.assertIn(f"{row['judged']:,}", self.readme)
            self.assertIn(f"{row['partially']:,}", self.readme)

    def test_empty_abstract_figures_are_stated(self):
        ea = self.fig["empty_abstracts"]
        self.assertIn(f"{ea['empty']:,}", self.readme)
        self.assertIn(str(ea["empty_and_relevant"]), self.readme)
        self.assertIn(str(ea["empty_and_definitely_relevant"]), self.readme)

    def test_non_evidence_figures_are_stated(self):
        ne = self.fig["non_evidence"]
        self.assertIn(str(ne["flagged"]), self.readme)
        self.assertIn(str(ne["flagged_and_relevant"]), self.readme)
        for kind, n in ne["kinds"].items():
            self.assertIn(str(n), self.readme, f"README omits the count for {kind}")

    def test_variant_literacy_figures_are_stated(self):
        vl = self.fig["variant_literacy"]
        self.assertIn(str(vl["topics_naming_a_variant"]), self.readme)
        self.assertIn(str(vl["topics_naming_no_variant"]), self.readme)
        self.assertIn(str(vl["topics_where_a_named_variant_never_appears"]), self.readme)
        self.assertIn(
            f"{vl['median_variant_share_where_named'] * 100:.1f}%", self.readme
        )
        self.assertIn(f"{vl['median_gene_share'] * 100:.1f}%", self.readme)

    def test_ceiling_figures_are_stated(self):
        ce = self.fig["ceilings"]
        self.assertIn(str(ce["relevant_min"]), self.readme)
        self.assertIn(str(ce["relevant_max"]), self.readme)
        self.assertIn(str(ce["topics_under_10_definitely"]), self.readme)

    def test_shared_document_figures_are_stated(self):
        sd = self.fig["shared_documents"]
        self.assertIn(f"{sd['judged_under_more_than_one_topic']:,}", self.readme)
        self.assertIn(str(sd["multi_topic_with_differing_labels"]), self.readme)

    # -- the report and the computation must agree -------------------------

    def test_the_report_states_the_computed_label_counts(self):
        ls = self.fig["label_spread"]
        for value, count in ls["labels"].items():
            self.assertRegex(
                self.report,
                rf"\|\s*{value}\s*\|[^|]*\|\s*{count:,}\s*\|",
                f"the report's row for label {value} does not say {count:,}",
            )

    def test_topic_6_is_reported_exactly(self):
        """The finding the whole project hangs on."""
        row = next(r for r in self.fig["variant_literacy"]["rows"] if r["topic"] == 6)
        self.assertEqual(row["variant_present"], 0)
        self.assertEqual(row["gene_present"], 381)
        self.assertEqual(row["relevant"], 385)
        self.assertIn("381", self.readme)
        self.assertIn("385", self.readme)

    # -- the plan's own claims about itself --------------------------------

    def test_the_plan_pill_is_honest(self):
        """The status pill may not claim approval the plan does not have."""
        pills = re.findall(r'class="pill (\w+)[^"]*"[^>]*>([^<]+)<', self.plan)
        self.assertTrue(pills, "no status pill found in Plan 01")
        kinds = {kind for kind, _ in pills}
        self.assertNotIn(
            "wait",
            kinds,
            "Plan 01 still shows an 'awaiting approval' pill although M1 is built",
        )

    def test_the_plan_still_says_milestone_one_retrieves_nothing(self):
        self.assertIn("trains nothing and retrieves nothing", self.plan)

    # -- the snapshot itself -----------------------------------------------

    def test_the_committed_jsonl_is_one_record_per_line_under_any_split(self):
        """Forty abstracts contain U+2029. Unescaped it breaks lines, and any
        consumer using splitlines() reads 14,137 broken records instead of
        14,097 whole ones."""
        for name in ("abstracts.jsonl", "judgments.jsonl", "topics.jsonl"):
            text = (DATA / name).read_text(encoding="utf-8")
            by_newline = [l for l in text.split("\n") if l.strip()]
            by_splitlines = [l for l in text.splitlines() if l.strip()]
            self.assertEqual(
                len(by_newline), len(by_splitlines), f"{name} splits inconsistently"
            )
            for line in by_splitlines:
                json.loads(line)   # every line must stand alone as JSON

    def test_the_corpus_balances(self):
        """Audit question 8, asserted independently of the audit run."""
        judged = {
            json.loads(line)["pmid"]
            for line in (DATA / "judgments.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        fetched = {
            json.loads(line)["pmid"]
            for line in (DATA / "abstracts.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        missing = set(json.loads((DATA / "missing.json").read_text(encoding="utf-8")))
        self.assertEqual(
            judged - fetched - missing,
            set(),
            "a judged PMID is neither in the snapshot nor explained",
        )

    def test_documents_with_no_abstract_are_still_present(self):
        """A future tidy-up that drops them must fail here."""
        empty = sum(
            1
            for line in (DATA / "abstracts.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip() and json.loads(line)["empty_abstract"]
        )
        self.assertEqual(empty, self.fig["empty_abstracts"]["empty"])
        self.assertGreater(empty, 0, "the empty-abstract records have been dropped")


if __name__ == "__main__":
    unittest.main()
