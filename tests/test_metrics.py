"""The metrics, checked three ways.

1. Against identities that must hold (ideal ranking scores 1, nothing
   relevant scores 0, recall is monotone in k).
2. Against a worked example computed by hand.
3. **Against an independent implementation** — ``ir-measures``, written by
   people who never heard of this project — on randomly generated inputs.

The third is the one that matters. Writing your own nDCG is fifteen lines, and
fifteen lines is plenty of room for a wrong denominator or an off-by-one in the
rank discount: a bug that produces plausible numbers rather than a crash.
Cohort Atlas had to make the same move, validating its own survival metrics
against lifelines.
"""

import math
import random
import unittest

from folio import metrics
from folio.metrics import MetricError

try:  # decision D15: development-only, and the project never imports it
    import ir_measures
    from ir_measures import P, R, nDCG

    HAVE_IR_MEASURES = True
except ImportError:  # pragma: no cover - depends on the developer's env
    HAVE_IR_MEASURES = False


class TestIdentities(unittest.TestCase):
    def test_the_ideal_ranking_scores_one(self):
        rel = {"a": 2, "b": 1, "c": 2}
        ranking = ["a", "c", "b"]
        self.assertAlmostEqual(metrics.ndcg_at_k(ranking, rel, 10), 1.0, places=12)

    def test_a_ranking_with_nothing_relevant_scores_zero(self):
        rel = {"a": 2, "b": 1}
        self.assertEqual(metrics.ndcg_at_k(["x", "y", "z"], rel, 10), 0.0)

    def test_a_topic_with_no_relevant_document_scores_zero_not_nan(self):
        """Topics 5 and 6 on the binarised secondary. Must not divide by zero."""
        self.assertEqual(metrics.ndcg_at_k(["a", "b"], {"a": 0, "b": 0}, 10), 0.0)

    def test_reversing_a_ranking_cannot_improve_it(self):
        rel = {"a": 2, "b": 1, "c": 0, "d": 2}
        good = metrics.ndcg_at_k(["a", "d", "b", "c"], rel, 10)
        bad = metrics.ndcg_at_k(["c", "b", "d", "a"], rel, 10)
        self.assertGreater(good, bad)

    def test_recall_is_monotone_in_k(self):
        rel = {str(i): (1 if i % 3 == 0 else 0) for i in range(60)}
        ranking = [str(i) for i in range(60)]
        values = [metrics.recall_at_k(ranking, rel, k) for k in (1, 5, 10, 25, 50, 60)]
        self.assertEqual(values, sorted(values))

    def test_recall_never_exceeds_its_ceiling(self):
        rel = {str(i): 1 for i in range(400)}
        ranking = [str(i) for i in range(100)]
        self.assertLessEqual(
            metrics.recall_at_k(ranking, rel, 100),
            metrics.recall_ceiling(rel, 100) + 1e-12,
        )

    def test_the_ceiling_is_below_one_when_relevant_exceeds_k(self):
        rel = {str(i): 1 for i in range(422)}
        self.assertAlmostEqual(metrics.recall_ceiling(rel, 10), 10 / 422)

    def test_judged_at_k_counts_only_graded_documents(self):
        rel = {"a": 0, "b": 2}
        self.assertAlmostEqual(metrics.judged_at_k(["a", "b", "x", "y"], rel, 4), 0.5)

    def test_binarised_keeps_only_definitely_relevant(self):
        self.assertEqual(metrics.binarised({"a": 2, "b": 1, "c": 0}), {"a": 1})

    # -- must fail ---------------------------------------------------------

    def test_k_below_one_raises(self):
        for fn in (metrics.ndcg_at_k, metrics.precision_at_k, metrics.recall_at_k):
            with self.assertRaises(MetricError):
                fn(["a"], {"a": 1}, 0)

    def test_comparing_runs_over_different_topics_raises(self):
        with self.assertRaises(MetricError) as cm:
            metrics.bootstrap_difference({1: 0.5, 2: 0.4}, {1: 0.3, 3: 0.2})
        self.assertIn("different topics", str(cm.exception))

    def test_comparing_runs_with_no_shared_topic_raises(self):
        with self.assertRaises(MetricError):
            metrics.bootstrap_difference({1: 0.5}, {2: 0.3})


class TestWorkedExample(unittest.TestCase):
    """Computed by hand, and the same number ir-measures returned when this
    plan was written."""

    def setUp(self):
        self.rel = {"d1": 2, "d2": 1, "d3": 0, "d4": 2}
        self.ranking = ["d1", "d3", "d2"]

    def test_ndcg_matches_the_hand_computation(self):
        dcg = 2 / math.log2(2) + 0 / math.log2(3) + 1 / math.log2(4)
        idcg = 2 / math.log2(2) + 2 / math.log2(3) + 1 / math.log2(4)
        self.assertAlmostEqual(
            metrics.ndcg_at_k(self.ranking, self.rel, 10), dcg / idcg, places=12
        )

    def test_ndcg_matches_the_literal_recorded_in_plan_02(self):
        self.assertAlmostEqual(
            metrics.ndcg_at_k(self.ranking, self.rel, 10), 0.664565, places=6
        )


@unittest.skipUnless(
    HAVE_IR_MEASURES,
    "ir-measures is not installed — decision D15 leaves that install to the "
    "project owner: `uv add --dev ir-measures`",
)
class TestAgreesWithIndependentImplementation(unittest.TestCase):
    """Random inputs, two implementations, no shared code."""

    def _random_case(self, rng):
        docs = [f"d{i}" for i in range(rng.randint(5, 60))]
        rel = {d: rng.choice([0, 0, 1, 2]) for d in docs}
        retrieved = rng.sample(docs, k=rng.randint(1, len(docs)))
        extra = [f"x{i}" for i in range(rng.randint(0, 10))]  # unjudged
        ranking = retrieved + extra
        rng.shuffle(ranking)
        return rel, ranking

    def test_ndcg_precision_and_recall_agree_over_many_random_cases(self):
        rng = random.Random(20191118)
        for trial in range(200):
            rel, ranking = self._random_case(rng)
            qrels = {"1": {d: g for d, g in rel.items()}}
            run = {"1": {d: float(len(ranking) - i) for i, d in enumerate(ranking)}}
            theirs = ir_measures.calc_aggregate([nDCG @ 10, P @ 10, R @ 100], qrels, run)

            with self.subTest(trial=trial, metric="nDCG@10"):
                self.assertAlmostEqual(
                    metrics.ndcg_at_k(ranking, rel, 10), theirs[nDCG @ 10], places=9
                )
            with self.subTest(trial=trial, metric="P@10"):
                self.assertAlmostEqual(
                    metrics.precision_at_k(ranking, rel, 10), theirs[P @ 10], places=9
                )
            with self.subTest(trial=trial, metric="R@100"):
                self.assertAlmostEqual(
                    metrics.recall_at_k(ranking, rel, 100), theirs[R @ 100], places=9
                )


class TestBootstrap(unittest.TestCase):
    def setUp(self):
        self.a = {i: 0.5 + i * 0.01 for i in range(20)}
        self.b = {i: 0.4 + i * 0.01 for i in range(20)}

    def test_the_interval_contains_the_point_estimate(self):
        d = metrics.bootstrap_difference(self.a, self.b)
        self.assertLessEqual(d["low"], d["difference"])
        self.assertLessEqual(d["difference"], d["high"])

    def test_the_point_estimate_is_the_mean_difference(self):
        d = metrics.bootstrap_difference(self.a, self.b)
        self.assertAlmostEqual(d["difference"], 0.1, places=9)

    def test_it_is_reproducible_from_the_seed(self):
        first = metrics.bootstrap_difference(self.a, self.b)
        second = metrics.bootstrap_difference(self.a, self.b)
        self.assertEqual(first, second)

    def test_a_constant_difference_excludes_zero(self):
        d = metrics.bootstrap_difference(self.a, self.b)
        self.assertTrue(d["excludes_zero"])

    def test_an_identical_pair_does_not_exclude_zero(self):
        d = metrics.bootstrap_difference(self.a, dict(self.a))
        self.assertEqual(d["difference"], 0.0)
        self.assertFalse(d["excludes_zero"])

    def test_formatting_shows_a_sign_and_an_interval(self):
        text = metrics.format_difference(metrics.bootstrap_difference(self.a, self.b))
        self.assertTrue(text.startswith("+"))
        self.assertIn("95% CI", text)


if __name__ == "__main__":
    unittest.main()
