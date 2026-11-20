"""The reading room generator, and the four refusals it exists for.

The generator computes nothing. Its entire job is to join committed artefacts
and to **stop** when they disagree, so the tests that matter are the ones that
make it refuse. A generator that cannot refuse is a generator that will publish
anything, which at this point in the project would be the one remaining way to
undo six milestones of discipline at the last step.

``tools/reading_room.py`` is deliberately outside ``src/folio/`` (decision
D73), because ``freeze.py`` hashes the package and the held-out number is
published under a freeze that must keep verifying. So it is loaded by path
here rather than imported, and one test asserts that it has not quietly moved
inside.
"""

import importlib.util
import json
import re
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "reading_room.py"


def _load():
    spec = importlib.util.spec_from_file_location("reading_room", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["reading_room"] = module
    spec.loader.exec_module(module)
    return module


room = _load()


def _case(topic=1, split="heldout", **kw):
    base = dict(
        topic=topic, split=split, disease="melanoma", gene="NRAS (Q61H)",
        demographic="55-year-old", variant={"kind": "point_mutation"},
        verdict={"verdict": "gene-level evidence only", "declined": True},
        passages=[{"pmid": "111", "rank": 1, "title": "t", "abstract": "a",
                   "title_only": False, "label": "gene-level", "matched": [],
                   "judged": 2}],
        claims=[{"text": "c", "level": "gene", "cites": ["111"]}],
        note="", scores={"ndcg@10": 1.0, "judged@10": 1.0},
    )
    base.update(kw)
    return room.Case(**base)


class TestWhereItLives(unittest.TestCase):
    def test_the_generator_is_outside_the_frozen_package(self):
        """D73. If this ever moves into src/folio/, the freeze that certifies
        a number nobody can measure again stops verifying."""
        self.assertTrue(TOOL.exists(), f"{TOOL} is missing")
        self.assertFalse((ROOT / "src" / "folio" / "reading_room.py").exists(),
                         "the generator has moved inside the freeze")

    def test_the_freeze_still_verifies(self):
        """The check that makes D73 real rather than a stated intention."""
        sys.path.insert(0, str(ROOT / "src"))
        from folio import embed, freeze, gate

        frozen = freeze.Freeze.load(ROOT / "data" / "freeze.json")
        models = {k: v["revision"] for k, v in embed.MODELS.items()}
        for k, v in embed.MODELS.items():
            if v.get("article_revision"):
                models[f"{k}.article"] = v["article_revision"]
        problems = freeze.verify(
            frozen, ROOT / "src" / "folio",
            gate_threshold=gate.read_thresholds(ROOT / "data" / gate.THRESHOLDS_FILE),
            models=models,
        )
        self.assertEqual(problems, [], "\n  ".join(problems))


class TestItRefuses(unittest.TestCase):
    """The four checks, each exercised against an input that must fail it."""

    # 1 — the stamp -------------------------------------------------------

    def test_a_report_and_freeze_that_disagree(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "reports").mkdir()
            (root / "data").mkdir()
            (root / "reports" / "heldout.md").write_text(
                "# r\n\n**Frozen system `aaaaaaaaaaaaaaaa`, created 2026-11-20.**\n",
                encoding="utf-8")
            (root / "data" / "freeze.json").write_text(
                json.dumps({"digest": "bbbbbbbbbbbbbbbb"}), encoding="utf-8")
            with self.assertRaises(room.RoomError) as ctx:
                room.check_digest(root)
        msg = str(ctx.exception)
        self.assertIn("aaaaaaaaaaaaaaaa", msg)
        self.assertIn("bbbbbbbbbbbbbbbb", msg)

    def test_a_matching_stamp_passes_and_returns_it(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "reports").mkdir()
            (root / "data").mkdir()
            (root / "reports" / "heldout.md").write_text(
                "# r\n\n**Frozen system `abc123`, created 2026-11-20.**\n",
                encoding="utf-8")
            (root / "data" / "freeze.json").write_text(
                json.dumps({"digest": "abc123"}), encoding="utf-8")
            self.assertEqual(room.check_digest(root), "abc123")

    def test_no_report_at_all_says_the_set_is_unspent(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(room.RoomError) as ctx:
                room.check_digest(Path(d))
        self.assertIn("has not been spent", str(ctx.exception))

    def test_a_report_with_no_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "reports").mkdir()
            (root / "data").mkdir()
            (root / "reports" / "heldout.md").write_text("# r\n", encoding="utf-8")
            (root / "data" / "freeze.json").write_text('{"digest": "x"}',
                                                       encoding="utf-8")
            with self.assertRaises(room.RoomError) as ctx:
                room.check_digest(root)
        self.assertIn("no freeze digest", str(ctx.exception))

    # 2 — the split label -------------------------------------------------

    def test_a_case_with_no_split_label(self):
        """An unlabelled case is one a reader assumes is held-out — the
        flattering assumption, so not one to leave to chance."""
        cases = [_case(1, split="heldout"), _case(2, split="")]
        with self.assertRaises(room.RoomError) as ctx:
            room.check_splits(cases, {"dev": [], "heldout": [1, 2]})
        self.assertIn("[2]", str(ctx.exception))

    def test_a_topic_in_the_split_that_the_page_would_not_show(self):
        cases = [_case(1, split="heldout")]
        with self.assertRaises(room.RoomError) as ctx:
            room.check_splits(cases, {"dev": [9], "heldout": [1]})
        self.assertIn("[9]", str(ctx.exception))

    def test_both_labels_are_accepted(self):
        cases = [_case(1, split="heldout"), _case(2, split="dev")]
        room.check_splits(cases, {"dev": [2], "heldout": [1]})  # no raise

    # 3 — citations -------------------------------------------------------

    def test_a_citation_that_resolves_to_nothing(self):
        cases = [_case(7, claims=[{"text": "c", "level": "gene",
                                   "cites": ["999"]}])]
        with self.assertRaises(room.RoomError) as ctx:
            room.check_citations(cases)
        msg = str(ctx.exception)
        self.assertIn("topic 7", msg)
        self.assertIn("999", msg)

    def test_the_milestone_three_formatting_slip_is_caught(self):
        """All 13 citations the assembler rejected in M3 were this: the
        identifier *was* retrieved, written as 'PMID 26578706'."""
        cases = [_case(7, passages=[{"pmid": "26578706", "rank": 1, "title": "t",
                                     "abstract": "a", "title_only": False,
                                     "label": "gene-level", "matched": [],
                                     "judged": 2}],
                       claims=[{"text": "c", "level": "gene",
                                "cites": ["PMID 26578706"]}])]
        with self.assertRaises(room.RoomError):
            room.check_citations(cases)

    def test_a_resolving_citation_passes(self):
        room.check_citations([_case(1)])  # no raise

    # 4 — figures ---------------------------------------------------------

    def test_a_figure_that_disagrees_with_the_report(self):
        """The project's whole discipline at its last step: no number may
        appear on the page that is not in a committed report."""
        cases = [_case(25, scores={"ndcg@10": 0.9, "judged@10": 1.0})]
        figures = {"per_topic": {"25": {"ndcg@10": 1.0, "judged@10": 1.0}}}
        with self.assertRaises(room.RoomError) as ctx:
            room.check_figures(cases, figures)
        msg = str(ctx.exception)
        self.assertIn("topic 25", msg)
        self.assertIn("0.9", msg)

    def test_a_held_out_topic_missing_from_the_figures(self):
        cases = [_case(25)]
        with self.assertRaises(room.RoomError) as ctx:
            room.check_figures(cases, {"per_topic": {}})
        self.assertIn("no entry", str(ctx.exception))

    def test_development_topics_are_not_checked_against_heldout_figures(self):
        """They are not in that file, and demanding they be there would make
        the check fire on correct input."""
        room.check_figures([_case(1, split="dev")], {"per_topic": {}})  # no raise

    def test_matching_figures_pass(self):
        cases = [_case(25, scores={"ndcg@10": 1.0, "judged@10": 1.0})]
        room.check_figures(cases, {"per_topic": {"25": {"ndcg@10": 1.0,
                                                        "judged@10": 1.0}}})


class TestTheRealFile(unittest.TestCase):
    """Against the committed data file, because it is what ships."""

    @classmethod
    def setUpClass(cls):
        path = ROOT / "docs" / "reading-room" / room.DATA_FILE
        if not path.exists():
            raise unittest.SkipTest("the data file has not been generated yet")
        text = path.read_text(encoding="utf-8")
        body = text.split("window.FOLIO = ", 1)[1].rsplit(";", 1)[0]
        cls.data = json.loads(body)

    def test_it_is_a_plain_script_assignment_not_json(self):
        """A fetch() of a local JSON file is blocked by the file:// origin
        policy, which is how a self-contained page quietly stops working on
        someone else's machine."""
        text = (ROOT / "docs" / "reading-room" / room.DATA_FILE).read_text(
            encoding="utf-8")
        self.assertIn("window.FOLIO = ", text)
        self.assertTrue(text.rstrip().endswith(";"))

    def test_forty_cases_and_four_hundred_passage_slots(self):
        self.assertEqual(len(self.data["cases"]), 40)
        self.assertEqual(
            sum(len(c["passages"]) for c in self.data["cases"]), 400)

    def test_every_case_carries_its_split(self):
        self.assertEqual(
            sorted({c["split"] for c in self.data["cases"]}), ["dev", "heldout"])
        held = [c for c in self.data["cases"] if c["split"] == "heldout"]
        self.assertEqual(len(held), 20)

    def test_the_data_file_does_not_duplicate_the_passage_text(self):
        """The abstracts live in index.html, once. Shipping them here as well
        would duplicate most of a 900 KB payload for nothing — see the note in
        tools/room_page.py and Plan 07's revision card."""
        for case in self.data["cases"]:
            for p in case["passages"]:
                self.assertNotIn("abstract", p,
                                 f"topic {case['topic']} duplicates passage text")

    def test_every_passage_has_text_or_is_marked_title_only(self):
        """476 documents in the corpus have no abstract. They may be shown;
        they may not be shown as though they had one. Checked against the
        page, because the page is what ships."""
        page = (ROOT / "docs" / "reading-room" / room.PAGE_FILE).read_text(
            encoding="utf-8")
        empty = re.findall(r'<p class="abs[^"]*">\s*</p>', page)
        self.assertEqual(empty, [], "a passage renders an empty abstract")
        self.assertIn("This record has no abstract in the snapshot", page,
                      "no title-only passage is labelled as such, but the "
                      "corpus has 476 of them and the top tens include some")

    def test_abstracts_are_not_clipped_in_the_page(self):
        """D65. A clipped abstract can cut the sentence that decides a
        refusal, which makes the refusal unfalsifiable. The CSS clamps long
        ones for reading and a button opens them; the text is always whole."""
        page = (ROOT / "docs" / "reading-room" / room.PAGE_FILE).read_text(
            encoding="utf-8")
        lengths = [len(m) for m in re.findall(r'<p class="abs[^"]*">(.*?)</p>',
                                              page, re.S)]
        self.assertGreater(max(lengths), 2000,
                           "no abstract over 2000 characters suggests clipping")
        self.assertNotIn("\u2026</p>", page, "an abstract ends in an ellipsis")

    def test_the_page_carries_every_case(self):
        page = (ROOT / "docs" / "reading-room" / room.PAGE_FILE).read_text(
            encoding="utf-8")
        self.assertEqual(len(re.findall(r'<article data-topic="\d+">', page)), 40)
        # Two guided walkthroughs plus one stage per case.
        self.assertEqual(len(re.findall(r'class="stage"', page)), 42)

    def test_the_page_is_complete_without_javascript(self):
        """D69. The content is written into the markup, not fetched."""
        page = (ROOT / "docs" / "reading-room" / room.PAGE_FILE).read_text(
            encoding="utf-8")
        self.assertIn(".js #all-cases > article { display: none; }", page,
                      "cases must be visible by default and hidden only once "
                      "the picker that replaces them is working")
        self.assertIn('<html lang="en" class="no-js">', page)

    def test_the_counts_reproduce_the_verdict(self):
        """The page shows arithmetic. It has to add up."""
        for case in self.data["cases"]:
            labels = [p["label"] for p in case["passages"]]
            v = case["verdict"]
            self.assertEqual(labels.count("variant-level"), v["variant_level"],
                             f"topic {case['topic']}")
            self.assertEqual(labels.count("gene-level"), v["gene_level"],
                             f"topic {case['topic']}")
            self.assertEqual(labels.count("neither"), v["neither"],
                             f"topic {case['topic']}")

    def test_the_two_decisive_cases_are_declined(self):
        """Topics 6 and 25 — the pre-registered pass/fail case, and the one
        where retrieval scored a perfect 1.0000 and the gate refused anyway."""
        by_topic = {c["topic"]: c for c in self.data["cases"]}
        for topic in (6, 25):
            case = by_topic[topic]
            self.assertEqual(case["split"], "heldout")
            self.assertTrue(case["verdict"]["declined"], f"topic {topic}")
            self.assertEqual(case["verdict"]["variant_level"], 0, f"topic {topic}")
            self.assertEqual(
                [c for c in case["claims"] if c["level"] == "variant"], [],
                f"topic {topic} wrote a variant-level claim")
        self.assertEqual(by_topic[25]["scores"]["ndcg@10"], 1.0)

    def test_the_headline_numbers_come_from_the_report(self):
        figures = json.loads(
            (ROOT / "reports" / "heldout-figures.json").read_text(encoding="utf-8"))
        head = self.data["headline"]
        self.assertEqual(head["heldout_ndcg"], figures["retrieval"]["ndcg@10"])
        self.assertEqual(head["dev_ndcg"], figures["dev_retrieval"]["ndcg@10"])
        self.assertEqual(head["difference"], figures["difference"])

    def test_the_file_names_the_freeze_it_was_built_under(self):
        frozen = json.loads(
            (ROOT / "data" / "freeze.json").read_text(encoding="utf-8"))
        self.assertEqual(self.data["freeze"], frozen["digest"])

    def test_no_line_breaking_separator_survived(self):
        """U+2029 reads as a line break to str.splitlines and bit this project
        once already, in milestone 1's corpus."""
        text = (ROOT / "docs" / "reading-room" / room.DATA_FILE).read_text(
            encoding="utf-8")
        self.assertNotIn(" ", text)
        self.assertNotIn(" ", text)


class TestDeterminism(unittest.TestCase):
    def test_regenerating_over_unchanged_inputs_produces_no_diff(self):
        """So a diff on room-data.js always means an input moved."""
        if not (ROOT / "reports" / "heldout.md").exists():
            self.skipTest("the held-out set has not been spent")
        payload = room.build(ROOT)
        with tempfile.TemporaryDirectory() as d:
            fresh = room.write(payload, Path(d))
            committed = ROOT / "docs" / "reading-room" / room.DATA_FILE
            if not committed.exists():
                self.skipTest("the data file has not been generated yet")
            self.assertEqual(fresh.read_text(encoding="utf-8"),
                             committed.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
