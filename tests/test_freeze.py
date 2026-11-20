"""The freeze, the refusals it exists for, and the leak check that precedes it.

Three things are tested here, and the first two are the whole point:

* **a changed byte is caught.** The freeze is worth nothing if it only records
  a commit hash, because a commit hash says what you *meant* to run. So the
  test edits a source file and asserts the verifier names it.
* **a second run against the same freeze is refused.** The failure mode is not
  dishonesty; it is seeing a disappointing number, noticing a real bug while
  looking at it, fixing the bug because it *is* a bug, and running again. Each
  step is defensible and the result is a tuned held-out score.
* **the held-out topics have not leaked.** Decision D62 says to check the claim
  rather than assert it, so the check is exercised against artefacts that do
  leak, because a check that has never been seen to fire is indistinguishable
  from no check.
"""

import json
import tempfile
import unittest
from pathlib import Path

from folio import freeze, heldout
from folio.freeze import Freeze, FreezeError
from folio.gate import GENE_ONLY, NO_EVIDENCE, NO_VARIANT, PERMITTED, TopicVerdict
from folio.heldout import CAUSES, HeldoutError
from folio.variants import BARE_GENE, POINT

MODELS = {"bio": "rev-a", "bio.article": "rev-b"}


def _src(tmp: Path) -> Path:
    src = tmp / "src"
    src.mkdir()
    (src / "index.py").write_text("x = 1\n", encoding="utf-8")
    (src / "gate.py").write_text("THRESHOLD = 1\n", encoding="utf-8")
    (src / "prompt.md").write_text("be careful\n", encoding="utf-8")
    (src / "notes.txt").write_text("not source\n", encoding="utf-8")
    return src


def _build(src: Path, **kw) -> Freeze:
    opts = dict(models=dict(MODELS), gate_threshold=1,
                retrieval_run="hybrid-bio", writer="template",
                created="2026-11-20")
    opts.update(kw)
    return freeze.build(src, **opts)


class TestWhatTheFreezeCovers(unittest.TestCase):
    def test_it_hashes_the_python_and_the_prompt_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            names = set(freeze.source_hashes(src))
        self.assertEqual(names, {"index.py", "gate.py", "prompt.md"})

    def test_the_prompt_is_covered_even_though_no_model_runs(self):
        """Leaving it out would mean a freeze that does not cover what ships."""
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            self.assertIn("prompt.md", _build(src).sources)

    def test_the_digest_ignores_the_date_and_the_commit(self):
        """Two freezes of the same system are the same system."""
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            a = _build(src, created="2026-01-01", note="first")
            b = _build(src, created="2099-12-31", note="second")
        self.assertEqual(a.digest, b.digest)

    def test_the_digest_moves_when_the_threshold_does(self):
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            self.assertNotEqual(_build(src).digest,
                                _build(src, gate_threshold=2).digest)

    def test_the_digest_moves_when_the_retrieval_arm_does(self):
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            self.assertNotEqual(_build(src).digest,
                                _build(src, retrieval_run="bm25-s2").digest)

    def test_a_round_trip_through_disk_preserves_the_digest(self):
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            frozen = _build(src)
            path = frozen.write(Path(d) / "freeze.json")
            self.assertEqual(Freeze.load(path).digest, frozen.digest)

    def test_a_missing_freeze_says_what_to_do(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FreezeError) as ctx:
                Freeze.load(Path(d) / "freeze.json")
        self.assertIn("folio freeze", str(ctx.exception))


class TestTheChangedByte(unittest.TestCase):
    """The test this module exists for."""

    def test_an_edited_source_file_is_named(self):
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            frozen = _build(src)
            self.assertEqual(
                freeze.verify(frozen, src, gate_threshold=1, models=dict(MODELS)), [])

            (src / "index.py").write_text("x = 2\n", encoding="utf-8")
            problems = freeze.verify(frozen, src, gate_threshold=1,
                                     models=dict(MODELS))
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("index.py", problems[0])
        self.assertIn("changed", problems[0])

    def test_a_whitespace_only_edit_is_still_a_change(self):
        """A reformat is a change to the bytes that run. No exceptions tier."""
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            frozen = _build(src)
            (src / "gate.py").write_text("THRESHOLD = 1\n\n", encoding="utf-8")
            problems = freeze.verify(frozen, src, gate_threshold=1,
                                     models=dict(MODELS))
        self.assertTrue(any("gate.py" in p for p in problems), problems)

    def test_a_deleted_file_is_named(self):
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            frozen = _build(src)
            (src / "gate.py").unlink()
            problems = freeze.verify(frozen, src, gate_threshold=1,
                                     models=dict(MODELS))
        self.assertTrue(any("gate.py" in p and "gone" in p for p in problems), problems)

    def test_a_new_file_is_named(self):
        """A module added after the freeze can change behaviour by import alone."""
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            frozen = _build(src)
            (src / "shortcut.py").write_text("y = 3\n", encoding="utf-8")
            problems = freeze.verify(frozen, src, gate_threshold=1,
                                     models=dict(MODELS))
        self.assertTrue(any("shortcut.py" in p and "new" in p for p in problems), problems)

    def test_a_moved_threshold_is_named_with_both_values(self):
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            frozen = _build(src)
            problems = freeze.verify(frozen, src, gate_threshold=3,
                                     models=dict(MODELS))
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("is 3", problems[0])
        self.assertIn("frozen at 1", problems[0])

    def test_an_unpinned_model_revision_is_named(self):
        """A model that silently moved on the hub is the quietest failure here."""
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            frozen = _build(src)
            problems = freeze.verify(frozen, src, gate_threshold=1,
                                     models={"bio": "rev-z", "bio.article": "rev-b"})
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("bio", problems[0])

    def test_every_difference_is_reported_not_just_the_first(self):
        with tempfile.TemporaryDirectory() as d:
            src = _src(Path(d))
            frozen = _build(src)
            (src / "index.py").write_text("x = 9\n", encoding="utf-8")
            (src / "gate.py").unlink()
            problems = freeze.verify(frozen, src, gate_threshold=7,
                                     models={"bio": "rev-z", "bio.article": "rev-b"})
        self.assertEqual(len(problems), 4, problems)


class TestTheSecondRunRefusal(unittest.TestCase):
    def test_a_fresh_directory_permits_the_run(self):
        with tempfile.TemporaryDirectory() as d:
            heldout.check_not_already_run(Path(d), "abc123")  # no raise

    def test_the_same_freeze_twice_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            reports = Path(d)
            (reports / heldout.REPORT).write_text(
                "# report\n\nFrozen system `abc123`.\n", encoding="utf-8")
            with self.assertRaises(HeldoutError) as ctx:
                heldout.check_not_already_run(reports, "abc123")
        self.assertIn("spent once", str(ctx.exception))

    def test_a_new_freeze_is_permitted_against_an_existing_report(self):
        """The point is not to forbid a second measurement. It is to make it
        impossible for one to masquerade as the original."""
        with tempfile.TemporaryDirectory() as d:
            reports = Path(d)
            (reports / heldout.REPORT).write_text(
                "# report\n\nFrozen system `abc123`.\n", encoding="utf-8")
            heldout.check_not_already_run(reports, "def456")  # no raise

    def test_a_report_for_a_later_freeze_says_it_is_not_the_first(self):
        with tempfile.TemporaryDirectory() as d:
            text = _write_minimal_report(Path(d) / heldout.REPORT, is_first=False)
        self.assertIn("not the first held-out run", text)

    def test_a_first_report_makes_no_such_claim(self):
        with tempfile.TemporaryDirectory() as d:
            text = _write_minimal_report(Path(d) / heldout.REPORT, is_first=True)
        self.assertNotIn("not the first", text)


class TestTheCauseList(unittest.TestCase):
    def test_a_cause_fixed_in_the_plan_is_accepted(self):
        self.assertEqual(heldout.assign_cause(CAUSES[0]), CAUSES[0])

    def test_a_cause_invented_while_reading_failures_is_refused(self):
        with self.assertRaises(HeldoutError) as ctx:
            heldout.assign_cause("the benchmark is unfair")
        self.assertIn("while reading the failures", str(ctx.exception))

    def test_the_list_names_both_directions_of_gate_error(self):
        """A list with only 'too cautious' on it would be a list that excuses
        the gate's whole reason for existing."""
        self.assertIn("the gate was too cautious", CAUSES)
        self.assertIn("the gate was too permissive", CAUSES)

    def test_the_list_blames_our_own_harness(self):
        self.assertIn("our harness, not the system", CAUSES)


class TestTheGateRate(unittest.TestCase):
    """Decision D56: a rate among gateable topics, not a raw count."""

    @staticmethod
    def _v(topic, verdict, kind=POINT):
        return TopicVerdict(topic=topic, verdict=verdict, variant_level=0,
                            gene_level=0, neither=0, kind=kind)

    def test_bare_gene_topics_are_not_counted_as_gateable(self):
        rates = heldout.gate_rates([
            self._v(1, GENE_ONLY), self._v(2, PERMITTED),
            self._v(3, NO_VARIANT, kind=BARE_GENE),
            self._v(4, NO_VARIANT, kind=BARE_GENE),
        ])
        self.assertEqual(rates["topics"], 4)
        self.assertEqual(rates["gateable"], 2)
        self.assertEqual(rates["declined"], 1)
        self.assertAlmostEqual(rates["decline_rate"], 0.5)

    def test_two_splits_with_different_compositions_compare_as_rates(self):
        """The reason the rate exists: held-out has 11 variant-naming topics
        against development's 15, so a raw count would differ for a reason that
        is only the split."""
        dev = [self._v(i, GENE_ONLY) for i in range(5)] + \
              [self._v(100 + i, PERMITTED) for i in range(10)]
        held = [self._v(i, GENE_ONLY) for i in range(4)] + \
               [self._v(100 + i, PERMITTED) for i in range(7)] + \
               [self._v(200 + i, NO_VARIANT, kind=BARE_GENE) for i in range(9)]
        a, b = heldout.gate_rates(dev), heldout.gate_rates(held)
        self.assertNotEqual(a["declined"], b["declined"])
        self.assertAlmostEqual(a["decline_rate"], 1 / 3)
        self.assertAlmostEqual(b["decline_rate"], 4 / 11)

    def test_no_evidence_on_a_variant_topic_counts_as_declined(self):
        rates = heldout.gate_rates([self._v(1, NO_EVIDENCE)])
        self.assertEqual(rates["declined"], 1)

    def test_no_evidence_on_a_bare_gene_topic_does_not(self):
        rates = heldout.gate_rates([self._v(1, NO_EVIDENCE, kind=BARE_GENE)])
        self.assertEqual(rates["declined"], 0)
        self.assertEqual(rates["gateable"], 0)
        self.assertEqual(rates["decline_rate"], 0.0)

    def test_the_declined_topics_are_listed_so_the_rate_can_be_checked(self):
        rates = heldout.gate_rates([self._v(9, GENE_ONLY), self._v(2, GENE_ONLY),
                                    self._v(5, PERMITTED)])
        self.assertEqual(rates["declined_topics"], [2, 9])


class TestTheLeakCheck(unittest.TestCase):
    """Decision D62. Exercised against artefacts that do leak."""

    HELD = {2, 3, 6, 25}

    def test_a_clean_tree_reports_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "runs").mkdir()
            (root / "runs" / "bm25-s2.dev.run").write_text(
                "1 Q0 123 1 9.0 bm25-s2\n4 Q0 456 1 8.0 bm25-s2\n", encoding="utf-8")
            self.assertEqual(freeze.heldout_leaks(root, self.HELD), [])

    def test_a_run_file_holding_a_held_out_topic_is_caught(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "runs").mkdir()
            (root / "runs" / "bm25-s2.dev.run").write_text(
                "1 Q0 123 1 9.0 bm25-s2\n6 Q0 456 1 8.0 bm25-s2\n", encoding="utf-8")
            problems = freeze.heldout_leaks(root, self.HELD)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("[6]", problems[0])

    def test_an_answers_file_holding_a_held_out_topic_is_caught(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            answers = root / "runs" / "answers"
            answers.mkdir(parents=True)
            (answers / "template.dev.jsonl").write_text(
                json.dumps({"topic": 1, "arm": "template", "claims": []}) + "\n"
                + json.dumps({"topic": 25, "arm": "template", "claims": []}) + "\n",
                encoding="utf-8")
            problems = freeze.heldout_leaks(root, self.HELD)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("[25]", problems[0])

    def test_a_figures_file_carrying_a_held_out_topic_is_caught(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "reports").mkdir()
            (root / "reports" / "baseline-figures.json").write_text(
                json.dumps({"per_topic": {"1": {"ndcg@10": 0.4},
                                          "3": {"ndcg@10": 0.6}}}),
                encoding="utf-8")
            problems = freeze.heldout_leaks(root, self.HELD)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("baseline-figures.json", problems[0])

    def test_an_artefact_merely_named_heldout_is_caught_before_the_freeze(self):
        """A file named for the split is a dress rehearsal, which spends it."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "runs").mkdir()
            (root / "runs" / "hybrid-bio.heldout.run").write_text(
                "6 Q0 123 1 9.0 hybrid-bio\n", encoding="utf-8")
            problems = freeze.heldout_leaks(root, self.HELD)
        self.assertTrue(any("already names the held-out split" in p for p in problems),
                        problems)

    def test_a_relevance_label_is_not_read_as_a_topic_number(self):
        """The bug this check shipped with. The M1 audit counts labels 0, 1 and
        2; the first version of the scan reported label 2 as topic 2, and a
        check that cries wolf gets switched off."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "reports").mkdir()
            (root / "reports" / "gate-figures.json").write_text(
                json.dumps({"label_spread": {"labels": {"0": 12772, "1": 2973,
                                                        "2": 2571}}}),
                encoding="utf-8")
            self.assertEqual(freeze.heldout_leaks(root, self.HELD), [])

    def test_a_digit_keyed_block_it_cannot_classify_is_reported_not_passed(self):
        """A scan that quietly understands nothing looks exactly like a clean
        tree. A figures file keyed by topic under an unfamiliar name is the
        leak this check exists for, so it comes back as a problem."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "reports").mkdir()
            (root / "reports" / "new-figures.json").write_text(
                json.dumps({"by_case": {"6": {"ndcg@10": 0.9}}}), encoding="utf-8")
            problems = freeze.heldout_leaks(root, self.HELD)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("cannot tell", problems[0])
        self.assertIn("by_case", problems[0])

    def test_a_list_of_topic_numbers_is_scanned_too(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "reports").mkdir()
            (root / "reports" / "gate-figures.json").write_text(
                json.dumps({"declined_topics": [1, 5, 25]}), encoding="utf-8")
            problems = freeze.heldout_leaks(root, self.HELD)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("[25]", problems[0])

    def test_the_audit_is_exempt_with_a_written_reason(self):
        """The one report allowed to cover all forty, because the held-out
        predictions are *about* two of those topics and could not have been
        written otherwise."""
        self.assertIn("audit-figures.json", freeze.EXEMPT_REPORTS)
        self.assertTrue(freeze.EXEMPT_REPORTS["audit-figures.json"].strip())
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "reports").mkdir()
            (root / "reports" / "audit-figures.json").write_text(
                json.dumps({"per_topic": {"6": {"relevant": 385}}}), encoding="utf-8")
            self.assertEqual(freeze.heldout_leaks(root, self.HELD), [])

    def test_a_rehearsal_before_the_first_run_is_refused(self):
        """A rehearsal spends the set as surely as the real thing."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "runs").mkdir()
            (root / "runs" / "hybrid-bio.heldout.run").write_text(
                "6 Q0 123 1 9.0 hybrid-bio\n", encoding="utf-8")
            problems = freeze.heldout_leaks(root, self.HELD, after_run=False)
        self.assertTrue(any("already names the held-out split" in p for p in problems),
                        problems)

    def test_the_same_artefact_after_a_recorded_run_is_not(self):
        """Otherwise the check would be armed against its own output and the
        supersede path the plan designed could never be used."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "runs").mkdir()
            (root / "runs" / "hybrid-bio.heldout.run").write_text(
                "6 Q0 123 1 9.0 hybrid-bio\n", encoding="utf-8")
            self.assertEqual(freeze.heldout_leaks(root, self.HELD, after_run=True), [])

    def test_a_development_artefact_still_leaks_after_a_run(self):
        """The relaxation is narrow: only artefacts named for the split."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "runs").mkdir()
            (root / "runs" / "bm25-s2.dev.run").write_text(
                "6 Q0 123 1 9.0 bm25-s2\n", encoding="utf-8")
            problems = freeze.heldout_leaks(root, self.HELD, after_run=True)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("[6]", problems[0])

    def test_no_development_artefact_in_this_project_names_a_held_out_topic(self):
        """Run against the real tree, because D62 is a claim about this repo.

        The held-out set has now been spent, so artefacts named for the split
        exist and are expected. What must still hold -- and what the whole
        project rests on -- is that nothing on the development side ever saw a
        held-out topic.
        """
        root = Path(__file__).resolve().parents[1]
        split = json.loads((root / "data" / "splits.json").read_text(encoding="utf-8"))
        held = set(split["heldout"])
        spent = (root / "reports" / heldout.REPORT).exists()
        self.assertEqual(freeze.heldout_leaks(root, held, after_run=spent), [])

    def test_the_artefacts_named_for_the_split_are_the_expected_ones(self):
        """A file named for the held-out split that no run produced would mean
        a rehearsal happened. There are exactly two, and both are outputs."""
        root = Path(__file__).resolve().parents[1]
        if not (root / "reports" / heldout.REPORT).exists():
            self.skipTest("the held-out set has not been spent yet")
        named = sorted(p.name for p in (root / "runs").rglob("*")
                       if p.is_file() and "heldout" in p.name)
        self.assertEqual(named, ["hybrid-bio.heldout.run", "template.heldout.jsonl"],
                         f"unexpected held-out artefacts: {named}")


class TestEveryModuleIsClassified(unittest.TestCase):
    """The leakage guard sorts modules into readers and rankers. M4 adds two
    that are neither, so they are named here rather than left unsorted — an
    unsorted module is one the guard has an opinion about and no record of.
    """

    HARNESS = {
        "freeze.py": "records which bytes will run; reads no judgments",
        "heldout.py": "formats the single held-out report from numbers handed to it",
        "manifest.py": "hashes the snapshot; knows nothing about relevance",
        "splits.py": "holds the topic split; never sees a document or a label",
    }

    def test_no_module_is_left_unsorted(self):
        from tests.test_leakage_guard import RANKING_MODULES, READERS

        src = Path(__file__).resolve().parents[1] / "src" / "folio"
        present = {p.name for p in src.glob("*.py") if p.name != "__init__.py"}
        unsorted = sorted(present - set(READERS) - RANKING_MODULES - set(self.HARNESS))
        self.assertEqual(
            unsorted, [],
            f"{unsorted} belong to no category. A module that produces a ranking "
            "goes in RANKING_MODULES; one that reads the judgments goes in READERS "
            "with a reason; one that does neither goes in HARNESS here.",
        )

    def test_the_harness_list_does_not_rot(self):
        src = Path(__file__).resolve().parents[1] / "src" / "folio"
        present = {p.name for p in src.glob("*.py")}
        missing = sorted(set(self.HARNESS) - present)
        self.assertEqual(missing, [], f"HARNESS names modules that do not exist: {missing}")

    def test_the_harness_modules_do_not_read_the_judgments(self):
        src = Path(__file__).resolve().parents[1] / "src" / "folio"
        offenders = []
        for name in sorted(self.HARNESS):
            code = (src / name).read_text(encoding="utf-8")
            body = code.split('"""', 2)[-1] if code.startswith('"""') else code
            for marker in ("judgments.jsonl", "load_judgments", "qrels"):
                if marker in body:
                    offenders.append(f"{name} mentions {marker!r}")
        self.assertEqual(offenders, [], "\n  ".join(offenders))


def _write_minimal_report(path: Path, *, is_first: bool) -> str:
    """Enough arguments to render, nothing that pretends to be a result."""
    gates = heldout.gate_rates([TopicVerdict(topic=1, verdict=GENE_ONLY,
                                             variant_level=0, gene_level=3,
                                             neither=7, kind=POINT)])
    heldout.write_report(
        path,
        freeze_digest="abc123", freeze_created="2026-11-20",
        retrieval={"ndcg@10": 0.5, "p@10": 0.4, "recall@100": 0.4, "judged@10": 0.9},
        dev_retrieval={"ndcg@10": 0.5, "p@10": 0.4, "recall@100": 0.4, "judged@10": 0.9},
        difference={"difference": 0.0, "low": -0.1, "high": 0.1, "topics": 20,
                    "excludes_zero": False},
        gates=gates, dev_gates=gates,
        answers={"claims": 1, "claims_per_topic": 1.0, "violations": 0,
                 "citation_relevance": 0.5, "dev_claims": 1,
                 "dev_claims_per_topic": 1.0, "dev_violations": 0,
                 "dev_citation_relevance": 0.5},
        topic_six=None, topic_twentyfive=None,
        classes={"gene-level": 3, "variant-level": 0, "neither": 7},
        is_first=is_first,
    )
    return path.read_text(encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
