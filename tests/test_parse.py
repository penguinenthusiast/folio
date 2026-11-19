"""Parsing the raw NIST and PubMed bytes, on small fixtures built in the test."""

import unittest

from folio.parse import parse_pubmed, parse_qrels, parse_topics
from folio.records import RecordError

TOPICS = b"""<topics task="2019 TREC Precision Medicine">
<topic number="1">
<disease>melanoma</disease>
<gene>BRAF (E586K)</gene>
<demographic>64-year-old female</demographic>
</topic>
<topic number="6">
<disease>non-small cell lung cancer</disease>
<gene>EGFR (D770N)</gene>
<demographic>54-year-old female</demographic>
</topic>
</topics>
"""

PUBMED = b"""<?xml version="1.0"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID Version="1">12345678</PMID>
      <Article>
        <Journal><Title>Journal of Examples</Title>
          <JournalIssue><PubDate><Year>2014</Year></PubDate></JournalIssue>
        </Journal>
        <ArticleTitle>EGFR <i>D770N</i> in lung cancer</ArticleTitle>
        <Abstract>
          <AbstractText Label="BACKGROUND">First part.</AbstractText>
          <AbstractText Label="RESULTS">Second part.</AbstractText>
        </Abstract>
        <PublicationTypeList>
          <PublicationType>Journal Article</PublicationType>
        </PublicationTypeList>
      </Article>
    </MedlineCitation>
  </PubmedArticle>
  <PubmedArticle>
    <MedlineCitation>
      <PMID Version="1">87654321</PMID>
      <Article>
        <Journal><Title>Journal of Examples</Title>
          <JournalIssue><PubDate><MedlineDate>1998 Spring</MedlineDate></PubDate></JournalIssue>
        </Journal>
        <ArticleTitle>A record with no abstract at all</ArticleTitle>
        <PublicationTypeList>
          <PublicationType>Retracted Publication</PublicationType>
        </PublicationTypeList>
      </Article>
    </MedlineCitation>
  </PubmedArticle>
</PubmedArticleSet>
"""


class TestParseTopics(unittest.TestCase):
    def test_parses_both_topics(self):
        topics = parse_topics(TOPICS, source="t")
        self.assertEqual([t.number for t in topics], [1, 6])
        self.assertEqual(topics[1].gene_symbol, "EGFR")

    def test_a_topic_missing_an_element_raises(self):
        broken = TOPICS.replace(b"<gene>EGFR (D770N)</gene>", b"")
        with self.assertRaises(RecordError) as cm:
            parse_topics(broken, source="topics.xml")
        self.assertIn("gene", str(cm.exception))

    def test_no_topics_raises(self):
        with self.assertRaises(RecordError):
            parse_topics(b"<topics></topics>", source="t")


class TestParseQrels(unittest.TestCase):
    def test_parses_lines_and_skips_blanks(self):
        js = parse_qrels(b"1 0 111 0\n\n1 0 222 2\n", source="q")
        self.assertEqual(len(js), 2)
        self.assertEqual(js[1].relevance, 2)

    def test_a_bad_label_stops_the_whole_file(self):
        with self.assertRaises(RecordError):
            parse_qrels(b"1 0 111 0\n1 0 222 9\n", source="q")

    def test_empty_file_raises(self):
        with self.assertRaises(RecordError):
            parse_qrels(b"\n\n", source="q")


class TestParsePubmed(unittest.TestCase):
    def setUp(self):
        self.docs = {d.pmid: d for d in parse_pubmed(PUBMED, source="p")}

    def test_both_records_are_returned(self):
        self.assertEqual(sorted(self.docs), ["12345678", "87654321"])

    def test_nested_markup_in_a_title_is_kept_as_text(self):
        self.assertEqual(self.docs["12345678"].title, "EGFR D770N in lung cancer")

    def test_labelled_abstract_sections_are_joined_with_their_labels(self):
        abstract = self.docs["12345678"].abstract
        self.assertIn("BACKGROUND: First part.", abstract)
        self.assertIn("RESULTS: Second part.", abstract)

    def test_a_record_with_no_abstract_is_returned_not_skipped(self):
        """Decision D7: dropping it would shrink every recall denominator."""
        doc = self.docs["87654321"]
        self.assertTrue(doc.empty_abstract)
        self.assertEqual(doc.title, "A record with no abstract at all")

    def test_year_from_a_plain_year_element(self):
        self.assertEqual(self.docs["12345678"].year, 2014)

    def test_year_recovered_from_a_medline_date_string(self):
        self.assertEqual(self.docs["87654321"].year, 1998)

    def test_retraction_is_carried_through_to_the_record(self):
        self.assertTrue(self.docs["87654321"].is_non_evidence)

    # -- must fail ---------------------------------------------------------

    def test_malformed_xml_raises_rather_than_returning_nothing(self):
        with self.assertRaises(RecordError) as cm:
            parse_pubmed(b"<PubmedArticleSet><PubmedArticle>", source="batch-7.xml.gz")
        self.assertIn("batch-7", str(cm.exception))

    def test_an_article_with_no_pmid_raises(self):
        broken = PUBMED.replace(b'<PMID Version="1">12345678</PMID>', b"")
        with self.assertRaises(RecordError) as cm:
            parse_pubmed(broken, source="p")
        self.assertIn("PMID", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
