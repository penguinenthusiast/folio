"""The pre-registered refusals: the split guard and the degeneracy guard.

These are the tests that must **fail** on input the project is supposed to
reject. A guard that never fires is indistinguishable from no guard.
"""

import unittest

from folio import evaluate as ev
from folio import splits
from folio.evaluate import EvaluationError
from folio.records import Topic


def _split():
    topics = [
        Topic.from_fields(i, "lung cancer" if i % 10 == 0 else f"disease {i}",
                          f"GENE{i}", "60-year-old female", source="t")
        for i in range(1, 21)
    ]
    return splits.build(topics)


def _run(topics, depth=10, pmids=None):
    return {
        t: [(pmids[i] if pmids else f"{t}{i:03d}", float(depth - i)) for i in range(depth)]
        for t in topics
    }


class TestSplitGuard(unittest.TestCase):
    def setUp(self):
        self.split = _split()

    def test_a_clean_development_run_passes(self):
        run = _run(self.split["dev"])
        ev.check_split(run, self.split, "dev")

    def test_a_heldout_topic_in_a_development_run_raises(self):
        run = _run(self.split["dev"] + [self.split["heldout"][0]])
        with self.assertRaises(splits.SplitError) as cm:
            ev.check_split(run, self.split, "dev")
        self.assertIn(str(self.split["heldout"][0]), str(cm.exception))

    def test_a_run_missing_topics_from_its_split_raises(self):
        run = _run(self.split["dev"][:-3])
        with self.assertRaises(EvaluationError) as cm:
            ev.check_split(run, self.split, "dev")
        self.assertIn("missing", str(cm.exception))


class TestDegeneracyGuard(unittest.TestCase):
    def setUp(self):
        self.topics = list(range(1, 11))
        self.corpus = {f"{t}{i:03d}" for t in self.topics for i in range(10)}

    def test_an_ordinary_run_passes(self):
        ev.check_degeneracy(_run(self.topics), self.corpus, "ok")

    def test_one_ranking_shared_by_every_topic_is_refused(self):
        shared = [f"1{i:03d}" for i in range(10)]
        run = {t: [(p, float(10 - i)) for i, p in enumerate(shared)] for t in self.topics}
        with self.assertRaises(EvaluationError) as cm:
            ev.check_degeneracy(run, self.corpus, "degenerate")
        self.assertIn("identical ranking", str(cm.exception))

    def test_mostly_shallow_rankings_are_refused(self):
        run = {t: [(f"{t}{i:03d}", 1.0) for i in range(3)] for t in self.topics}
        with self.assertRaises(EvaluationError) as cm:
            ev.check_degeneracy(run, self.corpus, "shallow")
        self.assertIn("fewer than", str(cm.exception))

    def test_a_pmid_outside_the_corpus_is_refused(self):
        run = _run(self.topics)
        run[1] = run[1][:-1] + [("9999999", 0.1)]
        with self.assertRaises(EvaluationError) as cm:
            ev.check_degeneracy(run, self.corpus, "ghost")
        self.assertIn("not in the frozen corpus", str(cm.exception))
        self.assertIn("9999999", str(cm.exception))

    def test_the_message_names_every_problem_not_just_the_first(self):
        shared = [f"1{i:03d}" for i in range(3)]
        run = {t: [(p, 1.0) for p in shared] for t in self.topics}
        with self.assertRaises(EvaluationError) as cm:
            ev.check_degeneracy(run, self.corpus, "both")
        message = str(cm.exception)
        self.assertIn("identical ranking", message)
        self.assertIn("fewer than", message)


class TestReferenceChoice(unittest.TestCase):
    """Cohort Atlas refused to crown a baseline whose margin straddled zero."""

    def _scored(self, values):
        return {
            name: ev.Scored(
                label=name,
                per_topic={t: {"ndcg@10": v} for t, v in enumerate(series)},
                aggregate={"ndcg@10": sum(series) / len(series)},
            )
            for name, series in values.items()
        }

    def test_a_clear_winner_is_named(self):
        scored = self._scored({
            "s1": [0.10] * 20,
            "s2": [0.50] * 20,
            "s3": [0.11] * 20,
            "s4": [0.09] * 20,
        })
        reference, note = ev.choose_reference(scored)
        self.assertEqual(reference, "s2")
        self.assertIsNone(note)

    def test_a_margin_straddling_zero_names_no_winner(self):
        rng = [0.40 + (i % 5) * 0.02 for i in range(20)]
        nudged = [v + (0.01 if i % 2 else -0.01) for i, v in enumerate(rng)]
        scored = self._scored({
            "s1": [0.10] * 20, "s2": rng, "s3": nudged, "s4": [0.09] * 20,
        })
        reference, note = ev.choose_reference(scored)
        self.assertIsNotNone(note)
        self.assertIn("no winner is declared", note.lower())

    def test_the_simpler_strategy_wins_a_tie(self):
        rng = [0.40 + (i % 5) * 0.02 for i in range(20)]
        nudged = [v + (0.01 if i % 2 else -0.01) for i, v in enumerate(rng)]
        scored = self._scored({
            "s1": [0.10] * 20, "s2": rng, "s3": nudged, "s4": [0.09] * 20,
        })
        reference, _ = ev.choose_reference(scored)
        self.assertEqual(reference, "s2", "a tie must fall to the simpler strategy")


if __name__ == "__main__":
    unittest.main()
