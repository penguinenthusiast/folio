"""Checksums, and the split guard written before there is a retriever to guard."""

import gzip
import json
import tempfile
import unittest
from pathlib import Path

from folio import manifest as manifest_mod
from folio import splits
from folio.records import Topic
from folio.splits import SplitError


def _topics(n=40):
    """Forty topics, four of them lung, like the real benchmark."""
    out = []
    for i in range(1, n + 1):
        disease = "non-small cell lung cancer" if i % 10 == 0 else f"disease {i}"
        out.append(
            Topic.from_fields(i, disease, f"GENE{i} (V{i}X)", "60-year-old female",
                              source="t")
        )
    return out


class TestManifest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "raw").mkdir()
        (self.root / "plain.txt").write_bytes(b"hello")
        with gzip.open(self.root / "raw" / "big.xml.gz", "wb") as fh:
            fh.write(b"<x>payload</x>")
        files = [p for p in self.root.rglob("*") if p.is_file()]
        self.m = manifest_mod.Manifest(
            snapshot="test", retrieved="2026-11-18", sources={}, counts={},
            files=manifest_mod.build_files_index(self.root, files), notes=[],
        )
        self.m.write(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_fresh_snapshot_verifies(self):
        checked, problems = manifest_mod.verify(self.root)
        self.assertEqual(problems, [])
        self.assertEqual(checked, 2)

    def test_a_gzipped_file_is_hashed_by_its_uncompressed_payload(self):
        entry = self.m.files["raw/big.xml.gz"]
        self.assertEqual(entry["stored"], "gzip")
        self.assertEqual(entry["sha256"], manifest_mod.sha256_bytes(b"<x>payload</x>"))
        self.assertEqual(entry["bytes"], len(b"<x>payload</x>"))

    # -- must fail ---------------------------------------------------------

    def test_a_single_changed_byte_fails_verification(self):
        (self.root / "plain.txt").write_bytes(b"hellp")
        checked, problems = manifest_mod.verify(self.root)
        self.assertTrue(any("changed: plain.txt" in p for p in problems))

    def test_changing_a_byte_inside_a_gzip_fails_verification(self):
        with gzip.open(self.root / "raw" / "big.xml.gz", "wb") as fh:
            fh.write(b"<x>payloaD</x>")
        _, problems = manifest_mod.verify(self.root)
        self.assertTrue(any("raw/big.xml.gz" in p for p in problems))

    def test_a_deleted_file_fails_verification(self):
        (self.root / "plain.txt").unlink()
        _, problems = manifest_mod.verify(self.root)
        self.assertTrue(any("missing: plain.txt" in p for p in problems))

    def test_an_unlisted_extra_file_fails_verification(self):
        (self.root / "snuck-in.txt").write_bytes(b"x")
        _, problems = manifest_mod.verify(self.root)
        self.assertTrue(any("not in the manifest" in p for p in problems))

    def test_verify_without_a_manifest_raises(self):
        (self.root / manifest_mod.MANIFEST_NAME).unlink()
        with self.assertRaises(manifest_mod.ManifestError):
            manifest_mod.verify(self.root)


class TestSplits(unittest.TestCase):
    def setUp(self):
        self.topics = _topics()
        self.split = splits.build(self.topics)

    def test_the_split_is_even_and_covers_every_topic(self):
        self.assertEqual(len(self.split["dev"]), 20)
        self.assertEqual(len(self.split["heldout"]), 20)
        self.assertEqual(
            sorted(self.split["dev"] + self.split["heldout"]),
            [t.number for t in self.topics],
        )

    def test_the_two_sides_do_not_overlap(self):
        self.assertEqual(set(self.split["dev"]) & set(self.split["heldout"]), set())

    def test_lung_topics_appear_on_both_sides(self):
        lung = {t.number for t in self.topics if "lung" in t.disease}
        self.assertTrue(lung & set(self.split["dev"]))
        self.assertTrue(lung & set(self.split["heldout"]))

    def test_the_split_is_reproducible_from_the_seed(self):
        self.assertEqual(splits.build(_topics()), self.split)

    def test_the_seed_is_recorded(self):
        self.assertEqual(self.split["seed"], splits.SEED)

    # -- must fail ---------------------------------------------------------

    def test_a_heldout_topic_in_a_dev_request_raises(self):
        intruder = self.split["heldout"][0]
        with self.assertRaises(SplitError) as cm:
            splits.guard(self.split, "dev", self.split["dev"][:3] + [intruder])
        self.assertIn(str(intruder), str(cm.exception))

    def test_a_dev_topic_in_a_heldout_request_raises(self):
        intruder = self.split["dev"][0]
        with self.assertRaises(SplitError):
            splits.guard(self.split, "heldout", [intruder])

    def test_a_topic_in_no_split_raises(self):
        with self.assertRaises(SplitError) as cm:
            splits.guard(self.split, "dev", [999])
        self.assertIn("999", str(cm.exception))

    def test_an_unknown_split_name_raises(self):
        with self.assertRaises(SplitError):
            splits.guard(self.split, "test", [1])

    def test_a_clean_dev_request_passes(self):
        splits.guard(self.split, "dev", self.split["dev"])


if __name__ == "__main__":
    unittest.main()
