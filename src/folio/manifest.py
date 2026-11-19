"""Checksums for the frozen snapshot.

A changed byte upstream stops the audit instead of quietly changing a result.

Raw PubMed responses are stored gzipped, because the uncompressed set is about
195 MB. The manifest records the sha-256 of the **uncompressed** payload, so the
fingerprint describes what NCBI actually sent, not how we chose to store it.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

MANIFEST_NAME = "manifest.json"


class ManifestError(RuntimeError):
    pass


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def read_payload(path: Path) -> bytes:
    """Return a file's logical content, transparently un-gzipping ``.gz``."""
    if path.suffix == ".gz":
        with gzip.open(path, "rb") as fh:
            return fh.read()
    return path.read_bytes()


def sha256_file(path: Path) -> str:
    return sha256_bytes(read_payload(path))


@dataclass
class Manifest:
    """What was fetched, from where, when, and what it hashed to."""

    snapshot: str
    retrieved: str
    sources: dict
    counts: dict
    files: dict
    notes: list

    def write(self, root: Path) -> Path:
        path = root / MANIFEST_NAME
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "snapshot": self.snapshot,
                    "retrieved": self.retrieved,
                    "sources": self.sources,
                    "counts": self.counts,
                    "notes": self.notes,
                    "files": dict(sorted(self.files.items())),
                },
                indent=2,
                sort_keys=False,
            )
            + "\n",
            encoding="utf-8",
        )
        return path

    @staticmethod
    def load(root: Path) -> "Manifest":
        path = root / MANIFEST_NAME
        if not path.exists():
            raise ManifestError(
                f"no manifest at {path} — run `folio snapshot` before `folio verify`"
            )
        d = json.loads(path.read_text(encoding="utf-8"))
        return Manifest(
            snapshot=d["snapshot"],
            retrieved=d["retrieved"],
            sources=d.get("sources", {}),
            counts=d.get("counts", {}),
            files=d.get("files", {}),
            notes=d.get("notes", []),
        )


def build_files_index(root: Path, paths: list[Path]) -> dict:
    index = {}
    for p in sorted(paths):
        rel = p.relative_to(root).as_posix()
        payload = read_payload(p)
        index[rel] = {
            "sha256": sha256_bytes(payload),
            "bytes": len(payload),
            "stored": "gzip" if p.suffix == ".gz" else "plain",
        }
    return index


def verify(root: Path) -> tuple[int, list[str]]:
    """Recompute every checksum. Returns (checked, problems)."""
    manifest = Manifest.load(root)
    problems: list[str] = []
    checked = 0
    for rel, entry in sorted(manifest.files.items()):
        path = root / rel
        if not path.exists():
            problems.append(f"missing: {rel}")
            continue
        actual = sha256_file(path)
        checked += 1
        if actual != entry["sha256"]:
            problems.append(
                f"changed: {rel}\n"
                f"    manifest sha256 {entry['sha256']}\n"
                f"    on disk  sha256 {actual}"
            )
    listed = set(manifest.files)
    on_disk = {
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and p.name != MANIFEST_NAME
    }
    for extra in sorted(on_disk - listed):
        problems.append(f"not in the manifest: {extra}")
    return checked, problems
