"""The eight audit questions, on a small fixture built inside the test."""

import unittest

from folio.audit import Audit, AuditError
from folio.records import Document, Judgment, Topic


def _topic(n, disease, gene):
    return Topic.from_fields(n, disease, gene, "60-year-old female", source="t")


def _doc(pmid, title="", abstract="", types=()):
    return Document(pmid=pmid, title=title, abstract=abstract, journal="J",
                    year=2015, publication_types=tuple(types))


class TestAudit(unittest.TestCase):
    def setUp(self):
        self.topics = [
            _topic(1, "melanoma", "BRAF (V600E)"),
            _topic(2, "lung cancer", "EGFR (D770N)"),
        ]
        self.documents = {
            "100": _doc("100", "BRAF V600E in melanoma", "A study of V600E."),
            "200": _doc("200", "BRAF in melanoma", "No specific change named."),
            "300": _doc("300", "A record with no abstract"),
            "400": _doc("400", "Retraction notice", "Retracted.",
                        types=("Retracted Publication",)),
        }
        self.judgments = [
            # topic 1 has a definitely-relevant document
            Judgment(1, "100", 2),
            Judgment(1, "200", 1),
            Judgment(1, "400", 1),
            Judgment(1, "300", 0),
            # topic 2 has none at all — the unanswerable case
            Judgment(2, "200", 1),
            Judgment(2, "300", 1),
            Judgment(2, "100", 0),
        ]
        self.audit = Audit(self.topics, self.judgments, self.documents, "2026-11-18")
        self.results = self.audit.run(missing={})

    # -- question 1 --------------------------------------------------------

    def test_label_spread_counts_every_judgment(self):
        ls = self.results["label_spread"]
        self.assertEqual(ls["judgments"], 7)
        self.assertEqual(ls["topics"], 2)
        self.assertEqual(ls["labels"], {0: 2, 1: 4, 2: 1})

    # -- question 2 --------------------------------------------------------

    def test_a_topic_with_no_definitely_relevant_document_is_found(self):
        un = self.results["unanswerable"]
        self.assertEqual(un["count"], 1)
        row = un["topics"][0]
        self.assertEqual(row["topic"], 2)
        self.assertEqual(row["definitely"], 0)
        self.assertEqual(row["partially"], 2)
        self.assertEqual(row["judged"], 3)

    # -- question 3 --------------------------------------------------------

    def test_empty_abstracts_are_counted_and_their_relevance_reported(self):
        ea = self.results["empty_abstracts"]
        self.assertEqual(ea["empty"], 1)
        # PMID 300 is judged partially relevant under topic 2
        self.assertEqual(ea["empty_and_relevant"], 1)
        self.assertEqual(ea["empty_and_definitely_relevant"], 0)

    # -- question 4 --------------------------------------------------------

    def test_a_retraction_judged_relevant_is_reported(self):
        ne = self.results["non_evidence"]
        self.assertEqual(ne["flagged"], 1)
        self.assertEqual(ne["flagged_and_relevant"], 1)
        self.assertIn("Retracted Publication", ne["kinds"])

    # -- question 5 --------------------------------------------------------

    def test_variant_literacy_separates_variant_from_gene(self):
        rows = {r["topic"]: r for r in self.results["variant_literacy"]["rows"]}
        t1 = rows[1]
        self.assertEqual(t1["relevant"], 3)
        self.assertEqual(t1["variant_present"], 1)   # only PMID 100 names V600E
        self.assertEqual(t1["gene_present"], 2)      # 100 and 200 name BRAF

    def test_a_topic_whose_named_variant_never_appears_is_counted(self):
        vl = self.results["variant_literacy"]
        # topic 2 names D770N, which appears in none of its relevant documents
        self.assertEqual(vl["topics_where_a_named_variant_never_appears"], 1)

    def test_a_gene_only_topic_is_not_counted_as_a_missing_variant(self):
        """`TP53` names no variant, so "the variant never appears" is not a
        fact about it. Conflating the two would be a true number answering a
        question nobody asked, and it would misdirect the M3 gate design."""
        topics = self.topics + [_topic(3, "any cancer", "TP53")]
        judgments = self.judgments + [Judgment(3, "100", 2)]
        results = Audit(topics, judgments, self.documents, "2026-11-18").run(missing={})
        vl = results["variant_literacy"]
        self.assertEqual(vl["topics_naming_no_variant"], 1)
        self.assertEqual(vl["topics_naming_a_variant"], 2)
        # still only topic 2 — TP53 must not be swept in
        self.assertEqual(vl["topics_where_a_named_variant_never_appears"], 1)
        row = next(r for r in vl["rows"] if r["topic"] == 3)
        self.assertFalse(row["names_a_variant"])

    def test_the_median_variant_share_ignores_gene_only_topics(self):
        topics = self.topics + [_topic(3, "any cancer", "TP53")]
        judgments = self.judgments + [Judgment(3, "100", 2)]
        results = Audit(topics, judgments, self.documents, "2026-11-18").run(missing={})
        # topic 1 is 1/3, topic 2 is 0/2 -> median of {0.333, 0.0} = 0.167
        self.assertAlmostEqual(
            results["variant_literacy"]["median_variant_share_where_named"],
            (1 / 3 + 0.0) / 2,
            places=6,
        )

    # -- question 6 --------------------------------------------------------

    def test_ceilings_report_the_real_minimum(self):
        ce = self.results["ceilings"]
        self.assertEqual(ce["relevant_min"], 2)   # topic 2 has 2 relevant
        self.assertEqual(ce["relevant_max"], 3)   # topic 1 has 3
        self.assertEqual(ce["definitely_min"], 0)
        self.assertEqual(ce["topics_under_10_definitely"], 2)

    # -- question 7 --------------------------------------------------------

    def test_documents_judged_under_several_topics_are_found(self):
        sd = self.results["shared_documents"]
        self.assertEqual(sd["documents"], 4)
        # 100, 200 and 300 each appear under both topics
        self.assertEqual(sd["judged_under_more_than_one_topic"], 3)
        self.assertEqual(sd["max_topics_for_one_document"], 2)

    def test_relevance_differing_between_topics_is_counted(self):
        """Relevance belongs to the pair, not the paper."""
        sd = self.results["shared_documents"]
        # 100 is 2 then 0; 300 is 0 then 1; 200 is 1 then 1
        self.assertEqual(sd["multi_topic_with_differing_labels"], 2)

    # -- question 8 --------------------------------------------------------

    def test_a_balanced_corpus_passes_integrity(self):
        it = self.results["integrity"]
        self.assertTrue(it["balances"])
        self.assertEqual(it["unaccounted"], 0)

    def test_a_silent_gap_fails_the_audit(self):
        """A judged document that is neither fetched nor explained stops the run."""
        documents = dict(self.documents)
        del documents["400"]
        audit = Audit(self.topics, self.judgments, documents, "2026-11-18")
        with self.assertRaises(AuditError) as cm:
            audit.run(missing={})          # no reason recorded for 400
        self.assertIn("neither in the snapshot nor listed as missing", str(cm.exception))

    def test_a_gap_with_a_recorded_reason_passes(self):
        documents = dict(self.documents)
        del documents["400"]
        audit = Audit(self.topics, self.judgments, documents, "2026-11-18")
        results = audit.run(missing={"400": "not returned by efetch"})
        self.assertTrue(results["integrity"]["balances"])
        self.assertEqual(results["integrity"]["missing"], 1)


if __name__ == "__main__":
    unittest.main()
