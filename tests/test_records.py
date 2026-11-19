"""Records, and the rules they refuse to bend.

Half of these feed deliberately broken input and pass only if the code
complains. A validator that accepts everything would sail through the
"real files" tests too.
"""

import tempfile
import unittest
from pathlib import Path

from folio.records import (
    LINE_BREAKING,
    NON_EVIDENCE_TYPES,
    RELEVANCE,
    Document,
    Judgment,
    RecordError,
    Topic,
    read_jsonl,
    write_jsonl,
)


class TestTopic(unittest.TestCase):
    def test_parses_a_well_formed_topic(self):
        t = Topic.from_fields(6, "non-small cell lung cancer", "EGFR (D770N)",
                              "54-year-old female", source="t")
        self.assertEqual(t.number, 6)
        self.assertEqual(t.gene_symbol, "EGFR")
        self.assertIn("D770N", t.variant_tokens)

    def test_gene_symbol_without_parentheses(self):
        t = Topic.from_fields(3, "prostate cancer", "ATM deletion",
                              "50-year-old male", source="t")
        self.assertEqual(t.gene_symbol, "ATM")
        self.assertEqual(t.variant_tokens, ("deletion",))

    def test_whitespace_is_collapsed_not_preserved(self):
        t = Topic.from_fields(1, "  melanoma\n ", "BRAF  (E586K)", "64-year-old female",
                              source="t")
        self.assertEqual(t.disease, "melanoma")
        self.assertEqual(t.gene, "BRAF (E586K)")

    # -- must fail ---------------------------------------------------------

    def test_missing_gene_raises_and_names_the_field(self):
        with self.assertRaises(RecordError) as cm:
            Topic.from_fields(1, "melanoma", "", "64-year-old female", source="topics.xml")
        self.assertIn("gene", str(cm.exception))
        self.assertIn("topics.xml", str(cm.exception))

    def test_missing_disease_raises(self):
        with self.assertRaises(RecordError):
            Topic.from_fields(1, None, "BRAF", "64-year-old female", source="t")

    def test_non_numeric_topic_number_raises(self):
        with self.assertRaises(RecordError):
            Topic.from_fields("six", "melanoma", "BRAF", "64f", source="t")


class TestJudgment(unittest.TestCase):
    def test_parses_a_qrel_line(self):
        j = Judgment.from_qrel_line("6 0 12068308 2", source="q", lineno=3)
        self.assertEqual((j.topic, j.pmid, j.relevance), (6, "12068308", 2))
        self.assertTrue(j.is_relevant)
        self.assertEqual(j.gain, 2)

    def test_partial_relevance_is_relevant_with_gain_one(self):
        j = Judgment.from_qrel_line("6 0 12068308 1", source="q", lineno=1)
        self.assertTrue(j.is_relevant)
        self.assertEqual(j.gain, 1)

    def test_zero_is_not_relevant(self):
        j = Judgment.from_qrel_line("6 0 12068308 0", source="q", lineno=1)
        self.assertFalse(j.is_relevant)

    # -- must fail ---------------------------------------------------------

    def test_label_outside_the_scale_raises_and_names_the_line(self):
        with self.assertRaises(RecordError) as cm:
            Judgment.from_qrel_line("6 0 12068308 3", source="qrels.txt", lineno=42)
        msg = str(cm.exception)
        self.assertIn("qrels.txt:42", msg)
        self.assertIn("relevance", msg)
        self.assertIn("3", msg)

    def test_negative_label_raises(self):
        with self.assertRaises(RecordError):
            Judgment.from_qrel_line("6 0 12068308 -1", source="q", lineno=1)

    def test_wrong_field_count_raises(self):
        with self.assertRaises(RecordError) as cm:
            Judgment.from_qrel_line("6 0 12068308", source="q", lineno=7)
        self.assertIn("4 fields", str(cm.exception))

    def test_non_numeric_pmid_raises(self):
        with self.assertRaises(RecordError) as cm:
            Judgment.from_qrel_line("6 0 PMC12345 2", source="q", lineno=1)
        self.assertIn("pmid", str(cm.exception))

    def test_the_scale_is_exactly_the_one_nist_states(self):
        self.assertEqual(sorted(RELEVANCE), [0, 1, 2])
        self.assertEqual(RELEVANCE[1], "partially relevant")
        self.assertEqual(RELEVANCE[2], "definitely relevant")


class TestDocument(unittest.TestCase):
    def test_empty_abstract_is_flagged_not_dropped(self):
        d = Document(pmid="1", title="A title", abstract="", journal="J", year=2001)
        self.assertTrue(d.empty_abstract)
        self.assertEqual(d.text, "A title")
        self.assertIn("empty_abstract", d.to_json())
        self.assertTrue(d.to_json()["empty_abstract"])

    def test_whitespace_only_abstract_counts_as_empty(self):
        d = Document(pmid="1", title="T", abstract="   \n  ", journal="J", year=2001)
        self.assertTrue(d.empty_abstract)

    def test_retraction_is_flagged_as_non_evidence(self):
        d = Document(pmid="1", title="T", abstract="A", journal="J", year=2001,
                     publication_types=("Journal Article", "Retracted Publication"))
        self.assertTrue(d.is_non_evidence)
        self.assertEqual(d.non_evidence_types, ("Retracted Publication",))

    def test_an_ordinary_article_is_not_flagged(self):
        d = Document(pmid="1", title="T", abstract="A", journal="J", year=2001,
                     publication_types=("Journal Article",))
        self.assertFalse(d.is_non_evidence)

    def test_every_declared_non_evidence_type_actually_flags(self):
        for kind in NON_EVIDENCE_TYPES:
            d = Document(pmid="1", title="T", abstract="A", journal="J", year=2001,
                         publication_types=(kind,))
            self.assertTrue(d.is_non_evidence, kind)

    # -- must fail ---------------------------------------------------------

    def test_bad_pmid_raises(self):
        with self.assertRaises(RecordError) as cm:
            Document.from_json({"pmid": "not-a-pmid"}, source="abstracts.jsonl")
        self.assertIn("pmid", str(cm.exception))

    def test_non_integer_year_raises(self):
        with self.assertRaises(RecordError) as cm:
            Document.from_json({"pmid": "123", "year": "2001"}, source="abstracts.jsonl")
        self.assertIn("year", str(cm.exception))

    def test_null_year_is_allowed(self):
        d = Document.from_json({"pmid": "123", "year": None}, source="s")
        self.assertIsNone(d.year)


class TestJsonlStaysOneRecordPerLine(unittest.TestCase):
    """Forty abstracts in this corpus contain U+2029.

    `json.dumps(ensure_ascii=False)` leaves it raw, and Python's
    `str.splitlines()` treats it as a line break — so 14,097 records read as
    14,137 broken ones for any consumer that splits on lines. The writer
    escapes it; this is the test that keeps it escaped.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "rows.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_paragraph_separator_does_not_split_a_record(self):
        rows = [{"pmid": "1", "abstract": "before\u2029after"}, {"pmid": "2", "abstract": "x"}]
        write_jsonl(self.path, rows)
        text = self.path.read_text(encoding="utf-8")
        self.assertEqual(len([l for l in text.split("\n") if l.strip()]), 2)
        self.assertEqual(len([l for l in text.splitlines() if l.strip()]), 2)

    def test_every_line_breaking_separator_is_escaped(self):
        for ch in LINE_BREAKING:
            write_jsonl(self.path, [{"pmid": "1", "abstract": f"a{ch}b"}])
            text = self.path.read_text(encoding="utf-8")
            self.assertNotIn(ch, text, f"{ch!r} survived unescaped")
            self.assertEqual(len([l for l in text.splitlines() if l.strip()]), 1)

    def test_the_value_survives_the_round_trip(self):
        """Escaping must not lose the character, only stop it breaking lines."""
        write_jsonl(self.path, [{"pmid": "1", "abstract": "before\u2029after"}])
        back = list(read_jsonl(self.path))
        self.assertEqual(back[0]["abstract"], "before\u2029after")

    def test_ordinary_unicode_is_still_written_readably(self):
        """ensure_ascii=False is kept: only the line-breakers are escaped."""
        write_jsonl(self.path, [{"pmid": "1", "title": "Tumour heterogeneity — \u03b1/\u03b2"}])
        self.assertIn("\u03b1/\u03b2", self.path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
