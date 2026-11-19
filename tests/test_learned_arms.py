"""Fusion, embedding cache, dense ranking and reranking — all offline.

The encoder and the pairwise scorer are injected, so every piece of logic here
is tested against a deterministic fake with no model, no torch and no network.
When decision D29's install is run, the only new code in the path is a thin
adapter that calls someone else's library.

That is the point of the design: the bugs live in caching, invalidation,
ordering and the rerank invariant, and all of those are exercised here.
"""

import json
import math
import tempfile
import unittest
from pathlib import Path

from folio import dense, embed, fuse, rerank
from folio.dense import DenseError
from folio.embed import EmbeddingError, Store
from folio.fuse import FusionError
from folio.rerank import RerankError


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


class FakeEncoder:
    """Deterministic, dimension-3, and sensitive to the text it is given."""

    name = "fake/encoder"
    revision = "0123456789abcdef"
    dimension = 3

    def __init__(self, asymmetric: bool = False):
        self.asymmetric = asymmetric
        self.calls: list[tuple[int, str]] = []

    def document_payload(self, title, abstract):
        return f"{title}\n{abstract}".strip()

    def encode(self, texts, kind):
        self.calls.append((len(texts), kind))
        out = []
        for text in texts:
            h = [0.0, 0.0, 0.0]
            for i, ch in enumerate(text):
                h[i % 3] += (ord(ch) % 17) + 1
            if self.asymmetric and kind == embed.QUERY:
                h = [h[2], h[0], h[1]]
            out.append(h)
        return out


class FakeScorer:
    """Scores a pair by how many query words appear in the document."""

    name = "fake/cross-encoder"
    revision = "fedcba9876543210"

    def score(self, pairs):
        out = []
        for query, document in pairs:
            words = set(query.lower().split())
            out.append(float(sum(1 for w in document.lower().split() if w in words)))
        return out


# ---------------------------------------------------------------------------
# Fusion
# ---------------------------------------------------------------------------


class TestReciprocalRankFusion(unittest.TestCase):
    def test_fusing_a_ranking_with_itself_returns_that_ranking(self):
        ranking = ["10", "20", "30"]
        fused = fuse.reciprocal_rank_fusion([ranking, ranking])
        self.assertEqual([d for d, _ in fused], ranking)

    def test_a_document_ranked_well_by_both_beats_one_ranked_well_by_one(self):
        a = ["10", "20", "30"]
        b = ["20", "10", "40"]
        fused = dict(fuse.reciprocal_rank_fusion([a, b]))
        # 10 is 1st and 2nd; 20 is 2nd and 1st — equal. 30 and 40 appear once.
        self.assertAlmostEqual(fused["10"], fused["20"])
        self.assertGreater(fused["10"], fused["30"])

    def test_a_missing_document_is_not_penalised_only_unrewarded(self):
        """RRF adds nothing for an absent document rather than subtracting."""
        a = ["10", "20"]
        b = ["20"]
        fused = dict(fuse.reciprocal_rank_fusion([a, b]))
        self.assertAlmostEqual(fused["10"], 1 / (fuse.K + 1))

    def test_the_constant_is_the_standard_untuned_one(self):
        self.assertEqual(fuse.K, 60)

    def test_being_first_and_third_beats_being_second_twice(self):
        """RRF is convex, which is not obvious and is worth pinning down.

        1/61 + 1/63 = 0.0322665 against 2/62 = 0.0322581. Because 1/x curves,
        a document one system loves and another dislikes outranks one both
        systems find merely adequate. A fusion that behaved otherwise would
        be averaging ranks, not fusing them.
        """
        fused = fuse.reciprocal_rank_fusion([["30", "20", "10"], ["10", "20", "30"]])
        self.assertEqual([d for d, _ in fused], ["10", "30", "20"])

    def test_ties_break_by_document_id_so_fusion_is_reproducible(self):
        """10 and 30 are exactly symmetric above, so only the id separates them."""
        fused = fuse.reciprocal_rank_fusion([["30", "20", "10"], ["10", "20", "30"]])
        self.assertAlmostEqual(dict(fused)["10"], dict(fused)["30"], places=12)
        self.assertEqual(fused[0][0], "10")

    def test_the_limit_is_respected(self):
        fused = fuse.reciprocal_rank_fusion([[str(i) for i in range(50)]], limit=5)
        self.assertEqual(len(fused), 5)

    # -- must fail ---------------------------------------------------------

    def test_a_ranking_with_a_repeated_document_raises(self):
        with self.assertRaises(FusionError) as cm:
            fuse.reciprocal_rank_fusion([["10", "10"]])
        self.assertIn("more than once", str(cm.exception))

    def test_fusing_fewer_than_two_runs_raises(self):
        with self.assertRaises(FusionError):
            fuse.fuse_runs({"only": {1: ["10"]}})

    def test_runs_covering_different_topics_raise(self):
        with self.assertRaises(FusionError) as cm:
            fuse.fuse_runs({"a": {1: ["10"], 2: ["20"]}, "b": {1: ["10"]}})
        self.assertIn("different topics", str(cm.exception))

    def test_k_below_one_raises(self):
        with self.assertRaises(FusionError):
            fuse.reciprocal_rank_fusion([["10"]], k=0)


# ---------------------------------------------------------------------------
# Embedding cache
# ---------------------------------------------------------------------------


class TestEmbeddingStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "bio"
        self.pmids = ["100", "200", "300"]
        self.texts = ["EGFR in lung cancer", "BRAF melanoma", "unrelated cardiology"]
        self.encoder = FakeEncoder()
        self.store = embed.encode_corpus(self.pmids, self.texts, self.encoder)
        self.fingerprint = embed.corpus_fingerprint(self.pmids, self.texts)
        embed.write_store(self.dir, self.store, self.fingerprint)

    def tearDown(self):
        self.tmp.cleanup()

    def test_vectors_are_normalised_on_the_way_in(self):
        for vector in self.store.vectors:
            self.assertAlmostEqual(math.sqrt(sum(x * x for x in vector)), 1.0, places=6)

    def test_a_round_trip_preserves_the_vectors(self):
        back = embed.read_store(
            self.dir, expect_fingerprint=self.fingerprint, expect_revision=self.encoder.revision
        )
        self.assertEqual(back.pmids, self.store.pmids)
        for a, b in zip(back.vectors, self.store.vectors):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y, places=6)

    def test_encoding_twice_gives_identical_vectors(self):
        again = embed.encode_corpus(self.pmids, self.texts, FakeEncoder())
        self.assertEqual(again.vectors, self.store.vectors)

    def test_the_manifest_records_the_revision_and_the_fingerprint(self):
        manifest = json.loads((self.dir / embed.MANIFEST).read_text(encoding="utf-8"))
        self.assertEqual(manifest["revision"], self.encoder.revision)
        self.assertEqual(manifest["corpus_fingerprint"], self.fingerprint)
        self.assertEqual(manifest["count"], 3)
        self.assertTrue(manifest["normalised"])

    def test_the_fingerprint_depends_on_order(self):
        """Encoding the same documents in another order is a different cache."""
        other = embed.corpus_fingerprint(self.pmids[::-1], self.texts[::-1])
        self.assertNotEqual(other, self.fingerprint)

    # -- must fail ---------------------------------------------------------

    def test_a_changed_model_revision_refuses_the_cache(self):
        with self.assertRaises(EmbeddingError) as cm:
            embed.read_store(
                self.dir, expect_fingerprint=self.fingerprint, expect_revision="deadbeefcafe"
            )
        self.assertIn("revision", str(cm.exception))

    def test_a_changed_corpus_refuses_the_cache(self):
        changed = embed.corpus_fingerprint(self.pmids, ["different", "texts", "entirely"])
        with self.assertRaises(EmbeddingError) as cm:
            embed.read_store(
                self.dir, expect_fingerprint=changed, expect_revision=self.encoder.revision
            )
        self.assertIn("corpus has changed", str(cm.exception))

    def test_a_truncated_vector_file_raises(self):
        path = self.dir / embed.VECTORS
        path.write_bytes(path.read_bytes()[:-8])
        with self.assertRaises(EmbeddingError) as cm:
            embed.read_store(
                self.dir, expect_fingerprint=self.fingerprint, expect_revision=self.encoder.revision
            )
        self.assertIn("bytes", str(cm.exception))

    def test_a_missing_cache_raises(self):
        with self.assertRaises(EmbeddingError):
            embed.read_store(
                self.dir.parent / "absent", expect_fingerprint="x", expect_revision="y"
            )

    def test_an_encoder_returning_the_wrong_dimension_raises(self):
        class Wrong(FakeEncoder):
            dimension = 99

        with self.assertRaises(EmbeddingError) as cm:
            embed.encode_corpus(self.pmids, self.texts, Wrong())
        self.assertIn("dimension", str(cm.exception))

    def test_a_zero_vector_raises_rather_than_dividing_by_zero(self):
        with self.assertRaises(EmbeddingError):
            embed.normalise([0.0, 0.0, 0.0])

    def test_a_model_without_a_pinned_revision_is_refused(self):
        """Decision D25, enforced before anything is downloaded."""
        with self.assertRaises(EmbeddingError) as cm:
            embed.SentenceTransformerEncoder("some/model", revision="")
        self.assertIn("pinned revision", str(cm.exception))

    def test_medcpt_also_refuses_an_unpinned_revision(self):
        with self.assertRaises(EmbeddingError):
            embed.MedCPTEncoder("a/q", "", "a/doc", "")

    def test_every_model_is_pinned_to_a_full_revision_sha(self):
        """Decision D25. Resolved and committed when D29's install was run."""
        for key, spec in embed.MODELS.items():
            self.assertRegex(spec["revision"], r"^[0-9a-f]{40}$", f"{key} is not pinned")
            if spec.get("article_repo"):
                self.assertRegex(
                    spec["article_revision"], r"^[0-9a-f]{40}$",
                    f"{key}'s article encoder is not pinned",
                )

    def test_medcpt_is_not_loaded_through_the_sentence_transformers_adapter(self):
        """It ships no pooling config, so that adapter would silently attach
        mean pooling where the model card specifies [CLS]."""
        self.assertEqual(embed.MODELS["bio"]["loader"], "medcpt")
        self.assertEqual(embed.MODELS["general"]["loader"], "sentence-transformers")

    def test_medcpt_declares_the_max_lengths_from_its_model_card(self):
        self.assertEqual(embed.MedCPTEncoder.QUERY_MAX_TOKENS, 64)
        self.assertEqual(embed.MedCPTEncoder.ARTICLE_MAX_TOKENS, 512)

    def test_a_title_abstract_pair_hashes_differently_from_its_concatenation(self):
        """MedCPT is trained on the pair, so the cache must tell them apart."""
        pair = embed.corpus_fingerprint(["1"], [["a title", "an abstract"]])
        joined = embed.corpus_fingerprint(["1"], ["a title\nan abstract"])
        self.assertNotEqual(pair, joined)


# ---------------------------------------------------------------------------
# Dense ranking
# ---------------------------------------------------------------------------


class TestDenseRanking(unittest.TestCase):
    def setUp(self):
        self.store = Store(
            pmids=("100", "200", "300"),
            vectors=(
                tuple(embed.normalise([1.0, 0.0, 0.0])),
                tuple(embed.normalise([0.0, 1.0, 0.0])),
                tuple(embed.normalise([1.0, 1.0, 0.0])),
            ),
            model="fake",
            revision="0123456789abcdef",
            dimension=3,
        )

    def test_the_nearest_vector_ranks_first(self):
        ranked = dense.rank(self.store, [1.0, 0.0, 0.0])
        self.assertEqual(ranked[0][0], "100")
        self.assertAlmostEqual(ranked[0][1], 1.0, places=6)

    def test_a_vector_between_two_ranks_them_equally(self):
        ranked = dict(dense.rank(self.store, [1.0, 1.0, 0.0]))
        self.assertAlmostEqual(ranked["100"], ranked["200"], places=6)
        self.assertGreater(ranked["300"], ranked["100"])

    def test_cosine_matches_a_hand_computation(self):
        self.assertAlmostEqual(dense.cosine([1, 0], [1, 1]), 1 / math.sqrt(2), places=12)

    def test_cosine_of_a_vector_with_itself_is_one(self):
        self.assertAlmostEqual(dense.cosine([3, 4, 5], [3, 4, 5]), 1.0, places=12)

    def test_ties_break_by_pmid_like_the_keyword_retriever(self):
        store = Store(
            pmids=("300", "100", "200"),
            vectors=tuple(tuple(embed.normalise([1.0, 0.0, 0.0])) for _ in range(3)),
            model="fake", revision="0123456789abcdef", dimension=3,
        )
        self.assertEqual([p for p, _ in dense.rank(store, [1.0, 0.0, 0.0])],
                         ["100", "200", "300"])

    def test_queries_are_encoded_as_queries_not_documents(self):
        """Asymmetric models use a different encoder for each; the distinction
        has to reach the model rather than being flattened here."""
        encoder = FakeEncoder(asymmetric=True)
        dense.rank_queries(self.store, {1: "lung cancer"}, encoder)
        self.assertEqual(encoder.calls[-1][1], embed.QUERY)

    def test_the_limit_is_respected(self):
        self.assertEqual(len(dense.rank(self.store, [1.0, 0.0, 0.0], limit=2)), 2)

    # -- must fail ---------------------------------------------------------

    def test_a_query_of_the_wrong_dimension_raises(self):
        with self.assertRaises(DenseError) as cm:
            dense.rank(self.store, [1.0, 0.0])
        self.assertIn("dimension", str(cm.exception).lower())

    def test_cosine_of_a_zero_vector_raises(self):
        with self.assertRaises(DenseError):
            dense.cosine([0, 0], [1, 1])


# ---------------------------------------------------------------------------
# Reranking — including the invariant prediction 3 rests on
# ---------------------------------------------------------------------------


class TestRerank(unittest.TestCase):
    def setUp(self):
        self.documents = {
            "100": "lung cancer egfr study",
            "200": "melanoma braf study",
            "300": "egfr lung cancer egfr trial outcomes",
            "400": "cardiology unrelated",
        }
        self.run = {1: [("200", 9.0), ("400", 8.0), ("300", 7.0), ("100", 6.0)]}
        self.queries = {1: "egfr lung cancer"}
        self.scorer = FakeScorer()

    def test_the_best_matching_document_moves_to_the_top(self):
        """300 matches four query words to 100's three, so it must overtake it
        despite starting third in the input ranking."""
        out = rerank.rerank_run(self.run, self.queries, self.documents, self.scorer)
        self.assertEqual([p for p, _ in out[1]][:2], ["300", "100"])

    def test_reranking_preserves_the_document_set_exactly(self):
        """Prediction 3. It reorders and nothing else."""
        out = rerank.rerank_run(self.run, self.queries, self.documents, self.scorer)
        self.assertTrue(rerank.preserves_documents(self.run, out))
        self.assertEqual({p for p, _ in out[1]}, {p for p, _ in self.run[1]})

    def test_recall_at_the_rerank_depth_cannot_change(self):
        """The same assertion stated the way the report will state it."""
        relevant = {"300", "100"}
        before = sum(1 for p, _ in self.run[1] if p in relevant)
        out = rerank.rerank_run(self.run, self.queries, self.documents, self.scorer)
        after = sum(1 for p, _ in out[1] if p in relevant)
        self.assertEqual(before, after)

    def test_documents_below_the_depth_keep_their_order_after_the_head(self):
        run = {1: [(str(i), float(10 - i)) for i in range(1, 6)]}
        docs = {str(i): f"doc {i}" for i in range(1, 6)}
        out = rerank.rerank_run(run, {1: "doc"}, docs, self.scorer, depth=2)
        self.assertEqual([p for p, _ in out[1]][2:], ["3", "4", "5"])
        self.assertTrue(rerank.preserves_documents(run, out))

    def test_scores_descend_across_the_head_and_tail_boundary(self):
        run = {1: [(str(i), float(10 - i)) for i in range(1, 6)]}
        docs = {str(i): f"doc {i}" for i in range(1, 6)}
        out = rerank.rerank_run(run, {1: "doc"}, docs, self.scorer, depth=2)
        scores = [s for _, s in out[1]]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_an_empty_ranking_is_returned_untouched(self):
        self.assertEqual(rerank.rerank_topic("q", [], self.documents, self.scorer), [])

    # -- must fail ---------------------------------------------------------

    def test_a_document_outside_the_corpus_raises(self):
        run = {1: [("999", 1.0)]}
        with self.assertRaises(RerankError) as cm:
            rerank.rerank_run(run, self.queries, self.documents, self.scorer)
        self.assertIn("999", str(cm.exception))

    def test_a_topic_with_no_query_text_raises(self):
        with self.assertRaises(RerankError) as cm:
            rerank.rerank_run(self.run, {}, self.documents, self.scorer)
        self.assertIn("no query text", str(cm.exception))

    def test_a_scorer_returning_too_few_scores_raises(self):
        class Short(FakeScorer):
            def score(self, pairs):
                return [1.0]

        with self.assertRaises(RerankError) as cm:
            rerank.rerank_run(self.run, self.queries, self.documents, Short())
        self.assertIn("scores for", str(cm.exception))

    def test_preserves_documents_notices_a_dropped_document(self):
        before = {1: [("100", 1.0), ("200", 0.5)]}
        after = {1: [("100", 1.0)]}
        self.assertFalse(rerank.preserves_documents(before, after))

    def test_a_cross_encoder_without_a_pinned_revision_is_refused(self):
        with self.assertRaises(EmbeddingError):
            rerank.CrossEncoderScorer("some/model", revision="")


if __name__ == "__main__":
    unittest.main()
