"""The variant parser, the evidence classifier and the coverage gate.

The tests that matter most here are the ones pinning down what must **not**
match. `G12C` inside `G12CfsTer5` is a different mutation, and `codeleted` is
not `deleted`; either, matched loosely, would manufacture variant-level
evidence out of a coincidence of characters and let Folio make a claim its
sources never supported.
"""

import json
import tempfile
import unittest
from pathlib import Path

from folio import classify, gate, variants
from folio.classify import GENE_LEVEL, NEITHER, VARIANT_LEVEL, ClassifyError
from folio.gate import GateError
from folio.variants import (
    AMPLIFICATION, BARE_GENE, DELETION, DUPLICATION, EPIGENETIC, FUSION,
    POINT, POINT_NO_REF, UNPARSED, VariantError,
)

ROOT = Path(__file__).resolve().parents[1]
TOPICS = ROOT / "data" / "trec-pm-2019" / "topics.jsonl"
FIGURES = ROOT / "reports" / "gate-figures.json"


class TestVariantParser(unittest.TestCase):
    def test_the_eight_shapes(self):
        cases = {
            "BRAF (V600E)": POINT,
            "TP53": BARE_GENE,
            "ERBB2 amplification": AMPLIFICATION,
            "RANBP2-ALK fusion": FUSION,
            "ATM deletion": DELETION,
            "KIT (exon 9 502_503 duplication)": DUPLICATION,
            "MLH1 methylation suppression (microsatellite instability)": EPIGENETIC,
            "PIK3CA (1047H)": POINT_NO_REF,
        }
        for field, kind in cases.items():
            self.assertEqual(variants.parse(field).kind, kind, field)

    def test_the_malformed_shape_is_not_mistaken_for_a_bare_gene(self):
        """`PIK3CA (1047H)` omits the reference residue. The obvious pattern
        classes it as a bare gene with no variant — which is what happened in
        milestone 3's own first measurement, silently."""
        v = variants.parse("PIK3CA (1047H)")
        self.assertEqual(v.kind, POINT_NO_REF)
        self.assertTrue(v.names_a_variant)
        self.assertEqual(v.position, "1047")
        self.assertEqual(v.substitution, "H")
        self.assertEqual(v.reference, "", "there is no reference residue to claim")

    def test_a_bare_gene_names_no_variant_and_that_is_a_kind_not_a_failure(self):
        v = variants.parse("TP53")
        self.assertFalse(v.names_a_variant)
        self.assertFalse(v.is_unparsed)

    def test_compound_topics_keep_what_is_left(self):
        a = variants.parse("KIT (L576P), KIT amplification")
        self.assertEqual(a.kind, POINT)
        self.assertIn("amplification", a.remainder)
        b = variants.parse("KRAS (G12V), high tumor mutational burden")
        self.assertEqual(b.kind, POINT)
        self.assertIn("tumor mutational burden", b.remainder)

    def test_a_fusion_keeps_both_partners(self):
        v = variants.parse("RANBP2-ALK fusion")
        self.assertEqual(v.partners, ("RANBP2", "ALK"))

    def test_surface_forms_cover_the_three_letter_spelling(self):
        forms = variants.parse("EGFR (D770N)").surface_forms()
        self.assertIn("D770N", forms)
        self.assertIn("Asp770Asn", forms)
        self.assertIn("p.D770N", forms)

    def test_the_malformed_shape_gets_weaker_forms_and_says_so(self):
        forms = variants.parse("PIK3CA (1047H)").surface_forms()
        self.assertIn("1047H", forms)
        self.assertNotIn("", forms)

    # -- must fail ---------------------------------------------------------

    def test_an_empty_field_raises(self):
        with self.assertRaises(VariantError):
            variants.parse("")

    def test_every_real_topic_parses_or_is_reported(self):
        """Never silently neither. An unparsed shape must be listed."""
        if not TOPICS.exists():
            self.skipTest("snapshot not built")
        fields = {
            json.loads(l)["number"]: json.loads(l)["gene"]
            for l in TOPICS.read_text(encoding="utf-8").split("\n") if l.strip()
        }
        parsed, unparsed = variants.parse_all(fields)
        self.assertEqual(len(parsed), 40)
        self.assertEqual(unparsed, [], "a topic shape the parser cannot type")
        self.assertEqual(sum(1 for v in parsed.values() if v.kind == UNPARSED), 0)

    def test_the_real_shape_distribution_is_what_plan_04_states(self):
        if not TOPICS.exists():
            self.skipTest("snapshot not built")
        fields = {
            json.loads(l)["number"]: json.loads(l)["gene"]
            for l in TOPICS.read_text(encoding="utf-8").split("\n") if l.strip()
        }
        parsed, _ = variants.parse_all(fields)
        counts: dict[str, int] = {}
        for v in parsed.values():
            counts[v.kind] = counts.get(v.kind, 0) + 1
        self.assertEqual(counts[POINT], 15)
        self.assertEqual(counts[BARE_GENE], 14)
        self.assertEqual(counts[AMPLIFICATION], 4)
        self.assertEqual(counts[FUSION], 3)
        self.assertEqual(counts[POINT_NO_REF], 1)


class TestClassifier(unittest.TestCase):
    def setUp(self):
        self.braf = variants.parse("BRAF (V600E)")
        self.atm = variants.parse("ATM deletion")

    def test_the_variant_named_plainly_is_variant_level(self):
        self.assertEqual(
            classify.classify_passage("BRAF V600E melanoma", self.braf).label,
            VARIANT_LEVEL,
        )

    def test_the_gene_run_together_with_the_code_still_counts(self):
        """`BRAFV600E` is how the literature often writes it — 173 matches
        across the corpus that a strict boundary rule would have thrown away."""
        for text in ("BRAFV600E melanoma", "V600EBRAF cells"):
            self.assertEqual(
                classify.classify_passage(text, self.braf).label, VARIANT_LEVEL, text
            )

    def test_the_gene_alone_is_gene_level(self):
        self.assertEqual(
            classify.classify_passage("BRAF mutations in melanoma", self.braf).label,
            GENE_LEVEL,
        )

    def test_neither_is_neither(self):
        self.assertEqual(
            classify.classify_passage("unrelated cardiology", self.braf).label, NEITHER
        )

    def test_a_three_letter_spelling_is_found(self):
        self.assertEqual(
            classify.classify_passage("the Val600Glu substitution", self.braf).label,
            VARIANT_LEVEL,
        )

    # -- must fail: the matches that would manufacture evidence -------------

    def test_a_longer_mutation_containing_the_code_is_not_variant_level(self):
        """`G12CfsTer5` is a frameshift, not `G12C`."""
        kras = variants.parse("KRAS (G12C)")
        v = classify.classify_passage("KRAS G12CfsTer5 frameshift", kras)
        self.assertEqual(v.label, GENE_LEVEL)
        self.assertTrue(v.near_miss, "the residue should be counted, not hidden")

    def test_a_different_substitution_at_the_same_position_does_not_match(self):
        kras = variants.parse("KRAS (G12C)")
        self.assertEqual(
            classify.classify_passage("KRAS G12D tumours", kras).label, GENE_LEVEL
        )

    def test_a_word_variant_keeps_the_strict_rule(self):
        """`codeleted` must not match `deleted`, or the relaxation that fixed
        BRAFV600E would quietly break word-based kinds."""
        v = classify.classify_passage("1p19q codeleted tumors in ATM", self.atm)
        self.assertEqual(v.label, GENE_LEVEL)

    def test_a_document_outside_the_corpus_raises(self):
        with self.assertRaises(ClassifyError):
            classify.classify_ranking(["999"], {"1": "text"}, self.braf, depth=1)

    def test_depth_below_one_raises(self):
        with self.assertRaises(ClassifyError):
            classify.classify_ranking(["1"], {"1": "t"}, self.braf, depth=0)


class TestGate(unittest.TestCase):
    def _verdicts(self, n_variant, n_gene, n_neither=0):
        out = [classify.Verdict(pmid=str(i), label=VARIANT_LEVEL) for i in range(n_variant)]
        out += [classify.Verdict(pmid=f"g{i}", label=GENE_LEVEL) for i in range(n_gene)]
        out += [classify.Verdict(pmid=f"n{i}", label=NEITHER) for i in range(n_neither)]
        return out

    def test_one_variant_level_passage_permits_a_claim(self):
        v = gate.decide(1, variants.parse("BRAF (V600E)"), self._verdicts(1, 9),
                        threshold=1)
        self.assertEqual(v.verdict, gate.PERMITTED)
        self.assertFalse(v.declined)

    def test_no_variant_level_passage_declines_but_returns_gene_evidence(self):
        v = gate.decide(1, variants.parse("BRAF (V600E)"), self._verdicts(0, 10),
                        threshold=1)
        self.assertEqual(v.verdict, gate.GENE_ONLY)
        self.assertTrue(v.declined)
        self.assertEqual(v.gene_level, 10, "the evidence is returned, not withheld")

    def test_a_bare_gene_is_not_a_decline(self):
        """The case names no variant, so no variant-specific claim was ever
        available. Counting that as a refusal would be nonsense."""
        v = gate.decide(1, variants.parse("TP53"), self._verdicts(0, 10), threshold=1)
        self.assertEqual(v.verdict, gate.NO_VARIANT)
        self.assertFalse(v.declined)

    def test_nothing_on_topic_is_no_usable_evidence(self):
        v = gate.decide(1, variants.parse("BRAF (V600E)"), self._verdicts(0, 0, 10),
                        threshold=1)
        self.assertEqual(v.verdict, gate.NO_EVIDENCE)

    # -- the degeneracy guard ---------------------------------------------

    def test_a_gate_that_permits_everything_is_refused(self):
        vs = [gate.decide(i, variants.parse("BRAF (V600E)"), self._verdicts(3, 7),
                          threshold=1) for i in range(5)]
        with self.assertRaises(GateError) as cm:
            gate.check_degeneracy(vs)
        self.assertIn("never declines", str(cm.exception))

    def test_a_gate_that_declines_everything_is_refused(self):
        vs = [gate.decide(i, variants.parse("BRAF (V600E)"), self._verdicts(0, 10),
                          threshold=1) for i in range(5)]
        with self.assertRaises(GateError) as cm:
            gate.check_degeneracy(vs)
        self.assertIn("never speaks", str(cm.exception))

    def test_a_mixed_gate_passes(self):
        vs = [gate.decide(0, variants.parse("BRAF (V600E)"), self._verdicts(3, 7), threshold=1),
              gate.decide(1, variants.parse("KRAS (G12C)"), self._verdicts(0, 10), threshold=1)]
        gate.check_degeneracy(vs)

    def test_a_split_with_no_variant_naming_topic_is_refused(self):
        vs = [gate.decide(i, variants.parse("TP53"), self._verdicts(0, 10), threshold=1)
              for i in range(3)]
        with self.assertRaises(GateError):
            gate.check_degeneracy(vs)

    # -- frozen thresholds -------------------------------------------------

    def test_thresholds_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gate-thresholds.yaml"
            gate.write_thresholds(path, 2, calibrated_on="dev", note="n")
            self.assertEqual(gate.read_thresholds(path), 2)

    def test_a_missing_thresholds_file_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(GateError):
                gate.read_thresholds(Path(tmp) / "absent.yaml")


@unittest.skipUnless(FIGURES.exists(), "gate not run; see `folio gate`")
class TestGateOnRealData(unittest.TestCase):
    """The verdicts on the committed hybrid run, in both directions."""

    @classmethod
    def setUpClass(cls):
        cls.fig = json.loads(FIGURES.read_text(encoding="utf-8"))

    def test_it_declines_exactly_the_topics_it_should(self):
        declined = sorted(
            int(t) for t, v in self.fig["verdicts"].items() if v["declined"]
        )
        self.assertEqual(declined, [1, 5, 8, 21, 24, 27])

    def test_topic_24_is_gated_at_all(self):
        """The malformed shape. If the parser regresses it becomes a bare gene
        and quietly stops being gated."""
        self.assertEqual(self.fig["verdicts"]["24"]["kind"], POINT_NO_REF)

    def test_topic_21_is_declined_despite_abundant_evidence(self):
        """121 definitely-relevant documents, and the gate still declines a
        variant-specific claim — correctly, because they are about KIT, not
        about V654A. The old pre-registered gate would have refused outright."""
        self.assertTrue(self.fig["verdicts"]["21"]["declined"])
        self.assertGreater(self.fig["scored"]["21"]["definitely"], 100)

    def test_the_gate_both_permits_and_declines(self):
        verdicts = {v["verdict"] for v in self.fig["verdicts"].values()}
        self.assertIn(gate.PERMITTED, verdicts)
        self.assertIn(gate.GENE_ONLY, verdicts)

    def test_most_retrieved_evidence_is_gene_level(self):
        by = self.fig["summary"]["by_class"]
        self.assertGreater(by[GENE_LEVEL], by[VARIANT_LEVEL])

    def test_no_topic_was_left_unparsed(self):
        self.assertEqual(self.fig["unparsed"], [])


if __name__ == "__main__":
    unittest.main()
