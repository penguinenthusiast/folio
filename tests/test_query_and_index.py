"""The tokeniser, the four query strategies, the index and the run format."""

import tempfile
import unittest
from pathlib import Path

from folio import query as query_mod
from folio import retrieve
from folio.index import Index
from folio.query import QueryError
from folio.records import Document, Topic
from folio.retrieve import RunError
from folio.tokenise import tokenise, unique_terms


def _topic(n, disease, gene, demo="54-year-old female"):
    return Topic.from_fields(n, disease, gene, demo, source="t")


def _doc(pmid, title, abstract=""):
    return Document(pmid=pmid, title=title, abstract=abstract, journal="J", year=2015)


class TestTokeniser(unittest.TestCase):
    def test_lowercases_and_splits_on_punctuation(self):
        self.assertEqual(tokenise("EGFR, T790M!"), ["egfr", "t790m"])

    def test_a_fusion_is_kept_both_split_and_joined(self):
        """Decision D18: the literature writes fusions both ways."""
        self.assertEqual(
            tokenise("EML4-ALK fusion"), ["eml4", "alk", "eml4alk", "fusion"]
        )

    def test_pd1_and_pdl1_do_not_collapse_together(self):
        """The reason there is no stemming: these are different proteins."""
        got = set(tokenise("PD-1 and PD-L1"))
        self.assertIn("pd1", got)
        self.assertIn("pdl1", got)
        self.assertNotEqual("pd1", "pdl1")

    def test_single_characters_are_dropped(self):
        self.assertNotIn("a", tokenise("a tumour"))

    def test_empty_text_gives_no_tokens(self):
        self.assertEqual(tokenise(""), [])

    def test_unique_terms_keeps_first_seen_order(self):
        self.assertEqual(unique_terms("lung cancer lung"), ["lung", "cancer"])


class TestQueryStrategies(unittest.TestCase):
    def setUp(self):
        self.topic = _topic(6, "non-small cell lung cancer", "EGFR (D770N)")

    def test_s1_is_the_disease_alone(self):
        terms = query_mod.build(self.topic, "s1").terms
        self.assertIn("lung", terms)
        self.assertNotIn("egfr", terms)
        self.assertNotIn("d770n", terms)

    def test_two_topics_with_the_same_disease_get_identical_s1_queries(self):
        """Which is exactly why S1 is a floor for the field question."""
        other = _topic(7, "non-small cell lung cancer", "EGFR (T790M)")
        self.assertEqual(
            query_mod.build(self.topic, "s1").terms, query_mod.build(other, "s1").terms
        )

    def test_s2_adds_the_gene_but_not_the_variant(self):
        terms = query_mod.build(self.topic, "s2").terms
        self.assertIn("egfr", terms)
        self.assertNotIn("d770n", terms)

    def test_s3_adds_the_variant(self):
        self.assertIn("d770n", query_mod.build(self.topic, "s3").terms)

    def test_s4_adds_the_demographic(self):
        terms = query_mod.build(self.topic, "s4").terms
        self.assertIn("female", terms)
        self.assertIn("54", terms)

    def test_a_gene_with_no_parentheses_still_yields_its_symbol(self):
        topic = _topic(3, "prostate cancer", "ATM deletion")
        terms = query_mod.build(topic, "s2").terms
        self.assertIn("atm", terms)
        self.assertNotIn("deletion", terms)
        self.assertIn("deletion", query_mod.build(topic, "s3").terms)

    def test_an_unknown_strategy_raises(self):
        with self.assertRaises(QueryError):
            query_mod.build(self.topic, "s9")


class TestScrambledControl(unittest.TestCase):
    def test_every_topic_gets_a_different_gene(self):
        topics = [
            _topic(1, "melanoma", "BRAF (V600E)"),
            _topic(2, "lung cancer", "EGFR (T790M)"),
            _topic(3, "gastric cancer", "ERBB2 amplification"),
        ]
        mapping = query_mod.scrambled_gene_map(topics)
        for t in topics:
            self.assertNotEqual(mapping[t.number], t.gene)

    def test_topics_sharing_a_gene_still_get_a_real_scramble(self):
        """Topics 2 and 16 are both BRAF V600E in the real benchmark."""
        topics = [
            _topic(1, "melanoma", "BRAF (V600E)"),
            _topic(2, "colon cancer", "BRAF (V600E)"),
            _topic(3, "lung cancer", "EGFR (T790M)"),
        ]
        mapping = query_mod.scrambled_gene_map(topics)
        for t in topics:
            self.assertNotEqual(mapping[t.number], t.gene)

    def test_the_control_keeps_the_disease(self):
        topic = _topic(6, "non-small cell lung cancer", "EGFR (D770N)")
        q = query_mod.build_control(topic, "BRAF (V600E)")
        self.assertIn("lung", q.terms)
        self.assertIn("braf", q.terms)
        self.assertNotIn("egfr", q.terms)

    def test_it_is_deterministic_without_a_seed(self):
        topics = [_topic(i, f"disease {i}", f"GENE{i}") for i in range(1, 6)]
        self.assertEqual(
            query_mod.scrambled_gene_map(topics), query_mod.scrambled_gene_map(topics)
        )

    def test_one_topic_cannot_be_scrambled(self):
        with self.assertRaises(QueryError):
            query_mod.scrambled_gene_map([_topic(1, "melanoma", "BRAF")])


class TestIndex(unittest.TestCase):
    def setUp(self):
        self.docs = {
            "1": _doc("1", "EGFR T790M in lung cancer", "A long abstract about EGFR " * 20),
            "2": _doc("2", "EGFR in lung cancer"),          # title only
            "3": _doc("3", "Unrelated cardiology paper", "Nothing to do with it."),
        }
        self.index = Index.build(self.docs)

    def test_it_finds_the_documents_containing_a_term(self):
        ranked = self.index.score(["egfr"])
        self.assertEqual({p for p, _ in ranked}, {"1", "2"})

    def test_a_term_in_no_document_contributes_nothing(self):
        self.assertEqual(self.index.score(["vemurafenib"]), [])

    def test_title_only_documents_are_tracked(self):
        self.assertEqual(self.index.title_only, frozenset({"2"}))

    def test_a_rarer_term_carries_more_weight(self):
        self.assertGreater(self.index.idf("cardiology"), self.index.idf("egfr"))

    def test_ties_break_by_pmid_so_runs_are_reproducible(self):
        docs = {str(i): _doc(str(i), "identical text here") for i in (3, 1, 2)}
        ranked = Index.build(docs).score(["identical"])
        self.assertEqual([p for p, _ in ranked], ["1", "2", "3"])

    def test_the_limit_is_respected(self):
        docs = {str(i): _doc(str(i), "shared term") for i in range(1, 30)}
        self.assertEqual(len(Index.build(docs).score(["shared"], limit=5)), 5)


class TestRunFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "a.run"

    def tearDown(self):
        self.tmp.cleanup()

    def test_round_trip(self):
        ranked = [retrieve.Ranked(topic=1, pmids=("10", "20"), scores=(2.5, 1.5))]
        retrieve.write_run(self.path, ranked, "tag")
        back = retrieve.read_run(self.path)
        self.assertEqual([p for p, _ in back[1]], ["10", "20"])

    def test_the_floor_keeps_the_same_documents(self):
        """D19: the floor measures ordering, not the ability to find candidates."""
        ranked = [retrieve.Ranked(topic=1, pmids=tuple(str(i) for i in range(20)),
                                  scores=tuple(float(20 - i) for i in range(20)))]
        floor = retrieve.run_floor(ranked)
        self.assertEqual(set(floor[0].pmids), set(ranked[0].pmids))

    def test_the_floor_is_reproducible(self):
        ranked = [retrieve.Ranked(topic=1, pmids=tuple(str(i) for i in range(20)),
                                  scores=tuple(float(20 - i) for i in range(20)))]
        self.assertEqual(retrieve.run_floor(ranked)[0].pmids,
                         retrieve.run_floor(ranked)[0].pmids)

    # -- must fail ---------------------------------------------------------

    def test_a_duplicate_document_in_one_topic_raises(self):
        self.path.write_text("1 Q0 10 1 2.5 tag\n1 Q0 10 2 1.5 tag\n", encoding="utf-8")
        with self.assertRaises(RunError) as cm:
            retrieve.read_run(self.path)
        self.assertIn("twice", str(cm.exception))

    def test_a_malformed_row_raises_with_the_line_number(self):
        self.path.write_text("1 Q0 10 1 2.5\n", encoding="utf-8")
        with self.assertRaises(RunError) as cm:
            retrieve.read_run(self.path)
        self.assertIn(":1", str(cm.exception))

    def test_an_empty_run_raises(self):
        self.path.write_text("\n", encoding="utf-8")
        with self.assertRaises(RunError):
            retrieve.read_run(self.path)


if __name__ == "__main__":
    unittest.main()
