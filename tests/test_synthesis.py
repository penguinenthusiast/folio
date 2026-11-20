"""Typed claims, the assembler's five checks, the template, and the model arm.

Every test here is offline and free. The model arm is exercised through a
scripted client, as Variant's agent tests are, so the suite never needs a key
and never spends anything.

The tests that matter are the ones that make the assembler **fail**. A check
that has never been seen to fire is indistinguishable from no check.
"""

import json
import tempfile
import unittest
from pathlib import Path

from folio import assemble, template
from folio.assemble import AssemblyError, Violation
from folio.claims import (
    GENE, VARIANT, Answer, Claim, ClaimError, ResponseError, parse_response,
)
from folio.classify import GENE_LEVEL, NEITHER, VARIANT_LEVEL, Verdict
from folio.client import BudgetExceeded, Client, ClientError, Ledger, ScriptedClient
from folio.gate import GENE_ONLY, NO_EVIDENCE, NO_VARIANT, PERMITTED, TopicVerdict
from folio.variants import POINT, parse

VARIANT_PMID, GENE_PMID, NEITHER_PMID = "100", "200", "300"


def verdicts():
    return [
        Verdict(pmid=VARIANT_PMID, label=VARIANT_LEVEL, matched="V600E"),
        Verdict(pmid=GENE_PMID, label=GENE_LEVEL, matched="BRAF"),
        Verdict(pmid=NEITHER_PMID, label=NEITHER),
    ]


def gate_verdict(verdict=PERMITTED, kind=POINT):
    return TopicVerdict(topic=1, verdict=verdict, variant_level=1, gene_level=1,
                        neither=1, kind=kind)


def answer(claims, note=""):
    return Answer(topic=1, arm="model", claims=tuple(claims), note=note)


class TestTypedClaims(unittest.TestCase):
    def test_a_claim_must_say_how_strong_it_is(self):
        with self.assertRaises(ClaimError):
            Claim(text="something", level="probably", cites=("100",))

    def test_a_claim_must_cite_something(self):
        with self.assertRaises(ClaimError) as cm:
            Claim(text="something", level=GENE, cites=())
        self.assertIn("cannot be checked", str(cm.exception))

    def test_an_empty_claim_is_refused(self):
        with self.assertRaises(ClaimError):
            Claim(text="   ", level=GENE, cites=("100",))

    def test_a_response_parses(self):
        claims, note = parse_response(
            '{"claims": [{"text": "a", "level": "gene", "cites": ["100"]}], "note": "n"}'
        )
        self.assertEqual(len(claims), 1)
        self.assertEqual(note, "n")

    def test_a_fenced_response_is_tolerated(self):
        """A formatting habit, not a content failure."""
        claims, _ = parse_response(
            '```json\n{"claims": [{"text": "a", "level": "gene", "cites": ["1"]}]}\n```'
        )
        self.assertEqual(len(claims), 1)

    def test_a_response_that_is_not_json_raises_a_response_error(self):
        """Distinct from a malformed claim: the comparison report counts the
        two reasons separately, because they say different things about a model."""
        with self.assertRaises(ResponseError):
            parse_response("Here is my answer: the literature suggests...")

    def test_a_response_with_no_claims_list_raises_a_response_error(self):
        with self.assertRaises(ResponseError):
            parse_response('{"answer": "something"}')

    def test_a_bad_level_raises_a_claim_error_not_a_response_error(self):
        with self.assertRaises(ClaimError):
            parse_response('{"claims": [{"text": "x", "level": "maybe", "cites": ["1"]}]}')

    def test_an_empty_claims_list_is_valid(self):
        """Saying the passages support nothing is a correct answer."""
        claims, note = parse_response('{"claims": [], "note": "nothing supports a claim"}')
        self.assertEqual(claims, [])
        self.assertIn("nothing", note)


class TestAssemblerChecks(unittest.TestCase):
    """Each of the five, with a passing case and a failing case."""

    def test_a_clean_answer_passes(self):
        a = answer([Claim(text="x", level=VARIANT, cites=(VARIANT_PMID,))])
        _, v = assemble.assemble(a, verdicts(), gate_verdict(), strict=False)
        self.assertEqual(v, [])

    # 1 ------------------------------------------------------------------
    def test_citing_a_passage_that_was_not_retrieved_fails(self):
        a = answer([Claim(text="x", level=GENE, cites=("999999",))])
        _, v = assemble.assemble(a, verdicts(), gate_verdict(), strict=False)
        self.assertEqual(len(v), 1)
        self.assertIn("not retrieved", v[0].check)
        self.assertIn("999999", v[0].detail)

    # 2 ------------------------------------------------------------------
    def test_a_variant_claim_on_gene_level_sources_fails(self):
        """The check this whole design rests on."""
        a = answer([Claim(text="about V600E", level=VARIANT, cites=(GENE_PMID,))])
        _, v = assemble.assemble(a, verdicts(), gate_verdict(), strict=False)
        self.assertTrue(any("gene-level sources" in x.check for x in v))

    def test_a_gene_claim_on_gene_level_sources_passes(self):
        a = answer([Claim(text="about BRAF", level=GENE, cites=(GENE_PMID,))])
        _, v = assemble.assemble(a, verdicts(), gate_verdict(), strict=False)
        self.assertEqual(v, [])

    def test_a_variant_claim_citing_one_variant_passage_among_others_passes(self):
        a = answer([Claim(text="x", level=VARIANT, cites=(GENE_PMID, VARIANT_PMID))])
        _, v = assemble.assemble(a, verdicts(), gate_verdict(), strict=False)
        self.assertEqual(v, [])

    # 3 ------------------------------------------------------------------
    def test_a_variant_claim_on_a_declined_topic_fails(self):
        a = answer([Claim(text="x", level=VARIANT, cites=(VARIANT_PMID,))])
        _, v = assemble.assemble(a, verdicts(), gate_verdict(GENE_ONLY), strict=False)
        self.assertTrue(any("declined topic" in x.check for x in v))

    def test_a_gene_claim_on_a_declined_topic_passes(self):
        a = answer([Claim(text="x", level=GENE, cites=(GENE_PMID,))])
        _, v = assemble.assemble(a, verdicts(), gate_verdict(GENE_ONLY), strict=False)
        self.assertEqual(v, [])

    def test_both_check_2_and_check_3_fire_together(self):
        """The gate refuses upstream and the assembler refuses downstream.
        Two independent mechanisms, and the test proves both are live."""
        a = answer([Claim(text="x", level=VARIANT, cites=(GENE_PMID,))])
        _, v = assemble.assemble(a, verdicts(), gate_verdict(GENE_ONLY), strict=False)
        checks = {x.check for x in v}
        self.assertIn("variant-level claim on gene-level sources", checks)
        self.assertIn("variant-level claim on a declined topic", checks)

    # 4 ------------------------------------------------------------------
    def test_citing_a_neither_passage_fails(self):
        a = answer([Claim(text="x", level=GENE, cites=(NEITHER_PMID,))])
        _, v = assemble.assemble(a, verdicts(), gate_verdict(), strict=False)
        self.assertTrue(any("classed neither" in x.check for x in v))

    # 5 ------------------------------------------------------------------
    def test_treatment_advice_fails(self):
        for text in (
            "The patient should receive osimertinib.",
            "We recommend dabrafenib for this case.",
            "Treatment with trametinib is advised here.",
        ):
            a = answer([Claim(text=text, level=GENE, cites=(GENE_PMID,))])
            _, v = assemble.assemble(a, verdicts(), gate_verdict(), strict=False)
            self.assertTrue(any("advice" in x.check for x in v), text)

    def test_describing_what_a_trial_reported_is_not_advice(self):
        a = answer([Claim(
            text="One trial reported a response rate of 61% with this agent.",
            level=GENE, cites=(GENE_PMID,))])
        _, v = assemble.assemble(a, verdicts(), gate_verdict(), strict=False)
        self.assertEqual(v, [])

    def test_advice_in_the_note_also_fails(self):
        a = answer([Claim(text="x", level=GENE, cites=(GENE_PMID,))],
                   note="We recommend starting therapy.")
        _, v = assemble.assemble(a, verdicts(), gate_verdict(), strict=False)
        self.assertTrue(any("note" in x.check for x in v))

    # strict mode ----------------------------------------------------------
    def test_strict_mode_raises_rather_than_returning(self):
        a = answer([Claim(text="x", level=VARIANT, cites=(GENE_PMID,))])
        with self.assertRaises(AssemblyError):
            assemble.assemble(a, verdicts(), gate_verdict(), strict=True)

    def test_every_violation_is_reported_not_just_the_first(self):
        a = answer([
            Claim(text="x", level=VARIANT, cites=(GENE_PMID,)),
            Claim(text="y", level=GENE, cites=(NEITHER_PMID,)),
        ])
        _, v = assemble.assemble(a, verdicts(), gate_verdict(), strict=False)
        self.assertGreaterEqual(len(v), 2)


class TestTemplate(unittest.TestCase):
    def setUp(self):
        self.variant = parse("BRAF (V600E)")

    def test_it_is_deterministic(self):
        a = template.write(1, self.variant, verdicts(), gate_verdict())
        b = template.write(1, self.variant, verdicts(), gate_verdict())
        self.assertEqual(a.to_json(), b.to_json())

    def test_it_makes_a_variant_claim_when_permitted(self):
        a = template.write(1, self.variant, verdicts(), gate_verdict(PERMITTED))
        self.assertTrue(any(c.level == VARIANT for c in a.claims))

    def test_it_makes_no_variant_claim_when_declined(self):
        a = template.write(1, self.variant, verdicts(), gate_verdict(GENE_ONLY))
        self.assertFalse(any(c.level == VARIANT for c in a.claims))
        self.assertIn("declines", a.note)

    def test_it_says_so_when_nothing_is_on_topic(self):
        only_neither = [Verdict(pmid=NEITHER_PMID, label=NEITHER)]
        a = template.write(1, self.variant, only_neither,
                           gate_verdict(NO_EVIDENCE))
        self.assertEqual(a.claims, ())
        self.assertIn("nothing to say", a.note)

    def test_it_never_violates_the_assembler(self):
        """It is generated from the classification, so it cannot overreach."""
        for verdict in (PERMITTED, GENE_ONLY, NO_VARIANT, NO_EVIDENCE):
            gv = gate_verdict(verdict)
            a = template.write(1, self.variant, verdicts(), gv)
            _, v = assemble.assemble(a, verdicts(), gv, strict=False)
            self.assertEqual(v, [], f"{verdict}: {v}")

    def test_it_names_the_variant_not_the_whole_field(self):
        """Topic 15's field is `KRAS (G12V), high tumor mutational burden`."""
        compound = parse("KRAS (G12V), high tumor mutational burden")
        self.assertEqual(compound.display, "KRAS G12V")
        a = template.write(1, compound, verdicts(), gate_verdict())
        self.assertIn("KRAS G12V", a.claims[0].text)
        self.assertNotIn("tumor mutational burden", a.claims[0].text)

    def test_word_kinds_get_a_human_name(self):
        self.assertEqual(parse("MLH1 methylation suppression").display, "MLH1 methylation")
        self.assertEqual(parse("ERBB2 amplification").display, "ERBB2 amplification")


class TestLedgerAndClient(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_cap_persists_across_commands(self):
        path = self.root / "ledger.json"
        a = Ledger(path, limit_usd=0.10)
        a.record(0.09)
        b = Ledger(path, limit_usd=0.10)
        self.assertAlmostEqual(b.spent_usd, 0.09)
        with self.assertRaises(BudgetExceeded):
            b.check(0.02)

    def test_a_run_that_would_exceed_the_cap_does_not_start(self):
        ledger = Ledger(self.root / "l.json", limit_usd=0.01)
        ledger.record(0.02)
        client = Client(self.root / "cache", ledger, api_key="x")
        with self.assertRaises(BudgetExceeded):
            client.complete("system", "user")

    def test_no_key_raises_a_message_naming_the_decision(self):
        client = Client(self.root / "cache", Ledger(self.root / "l.json"), api_key="")
        with self.assertRaises(ClientError) as cm:
            client.complete("system", "user")
        self.assertIn("D44", str(cm.exception))

    def test_the_scripted_client_keeps_the_suite_offline(self):
        c = ScriptedClient(['{"claims": []}'])
        reply = c.complete("s", "u")
        self.assertEqual(reply.cost_usd, 0.0)
        self.assertEqual(len(c.calls), 1)

    def test_three_runs_are_three_calls_not_one_and_two_cache_hits(self):
        """Decision D48 asks for three runs per topic, and prediction 4 asks
        whether they disagree. Keyed on the request alone, runs 2 and 3 would
        be cache hits of run 1 — identical by construction, with the question
        appearing to have been measured."""
        from folio.client import _key
        first = _key("m", "sys", "user", 1)
        second = _key("m", "sys", "user", 2)
        self.assertNotEqual(first, second)
        self.assertEqual(second, _key("m", "sys", "user", 2))

    def test_the_scripted_client_runs_out_rather_than_inventing(self):
        c = ScriptedClient([])
        with self.assertRaises(ClientError):
            c.complete("s", "u")


class TestModelArmWithAScriptedClient(unittest.TestCase):
    """The model arm, end to end, with no key and no network."""

    def setUp(self):
        from folio.records import Document
        self.variant = parse("BRAF (V600E)")
        self.documents = {
            VARIANT_PMID: Document(pmid=VARIANT_PMID, title="BRAF V600E melanoma",
                                   abstract="A study.", journal="J", year=2015),
            GENE_PMID: Document(pmid=GENE_PMID, title="BRAF in melanoma",
                                abstract="Another.", journal="J", year=2015),
            NEITHER_PMID: Document(pmid=NEITHER_PMID, title="Cardiology",
                                   abstract="Unrelated.", journal="J", year=2015),
        }

    def _write(self, reply):
        from folio import synth
        return synth.write(
            1, self.variant, "melanoma", "64-year-old female",
            verdicts(), self.documents, gate_verdict(), ScriptedClient([reply]),
        )

    def test_a_well_formed_reply_becomes_an_answer(self):
        a, why = self._write(
            '{"claims": [{"text": "x", "level": "variant", "cites": ["100"]}], "note": ""}'
        )
        self.assertIsNotNone(a)
        self.assertEqual(why, "")
        self.assertEqual(len(a.claims), 1)

    def test_an_unparseable_reply_is_a_failed_run_not_a_retry(self):
        """Decision D49. Retrying until something parses publishes a number
        about the retry loop rather than about the model."""
        a, why = self._write("I think the literature shows...")
        self.assertIsNone(a)
        self.assertIn("unparseable", why)

    def test_a_malformed_claim_is_a_failed_run(self):
        a, why = self._write('{"claims": [{"text": "x", "level": "maybe", "cites": ["100"]}]}')
        self.assertIsNone(a)
        self.assertIn("malformed", why)

    def test_the_prompt_carries_only_the_given_passages(self):
        from folio import synth
        client = ScriptedClient(['{"claims": []}'])
        synth.write(1, self.variant, "melanoma", "64f", verdicts(),
                    self.documents, gate_verdict(), client)
        _system, user = client.calls[0]
        for pmid in (VARIANT_PMID, GENE_PMID, NEITHER_PMID):
            self.assertIn(pmid, user)
        self.assertIn("variant-level", user)
        self.assertIn("melanoma", user)

    def test_the_prompt_tells_the_model_when_a_claim_is_not_permitted(self):
        from folio import synth
        client = ScriptedClient(['{"claims": []}'])
        synth.write(1, self.variant, "melanoma", "64f", verdicts(),
                    self.documents, gate_verdict(GENE_ONLY), client)
        _system, user = client.calls[0]
        self.assertIn("NO", user)

    def test_the_system_prompt_is_a_file_not_a_string_in_code(self):
        from folio import synth
        self.assertTrue(synth.PROMPT_PATH.exists())
        self.assertIn("cites", synth.system_prompt())


class TestRunToRunStability(unittest.TestCase):
    """Prediction 4 asks whether repeated runs disagree on claims.

    Wording is expected to vary. What is compared is each claim's level and
    citations — the structure the assembler checks and a reader would act on.
    """

    @staticmethod
    def _answer(topic, specs, texts=None):
        return Answer(
            topic=topic, arm="model",
            claims=tuple(
                Claim(text=(texts[i] if texts else f"claim {i}"), level=level,
                      cites=tuple(cites))
                for i, (level, cites) in enumerate(specs)
            ),
        )

    def _stability(self, answers):
        from folio.cli import _stability
        return _stability(answers)

    def test_three_identical_runs_count_as_agreeing(self):
        runs = [self._answer(1, [(GENE, ["10"])]) for _ in range(3)]
        self.assertEqual(self._stability(runs)["identical"], 1)

    def test_different_wording_with_the_same_structure_still_agrees(self):
        """The whole point: prose varies, claims should not."""
        a = self._answer(2, [(GENE, ["10"])], texts=["one phrasing"])
        b = self._answer(2, [(GENE, ["10"])], texts=["a quite different phrasing"])
        self.assertEqual(self._stability([a, b])["identical"], 1)

    def test_a_different_level_counts_as_disagreement(self):
        a = self._answer(3, [(GENE, ["10"])])
        b = self._answer(3, [(VARIANT, ["10"])])
        self.assertEqual(self._stability([a, b])["identical"], 0)

    def test_different_citations_count_as_disagreement(self):
        a = self._answer(4, [(GENE, ["10"])])
        b = self._answer(4, [(GENE, ["20"])])
        self.assertEqual(self._stability([a, b])["identical"], 0)

    def test_a_varying_claim_count_is_reported_separately(self):
        a = self._answer(5, [(GENE, ["10"])])
        b = self._answer(5, [(GENE, ["10"]), (GENE, ["20"])])
        out = self._stability([a, b])
        self.assertEqual(out["count_varies"], 1)
        self.assertEqual(out["identical"], 0)

    def test_a_topic_run_once_is_not_counted_as_repeated(self):
        out = self._stability([self._answer(6, [(GENE, ["10"])])])
        self.assertEqual(out["repeated"], 0)


if __name__ == "__main__":
    unittest.main()
