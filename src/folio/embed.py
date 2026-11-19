"""Encoding the corpus once, and proving the cache is still current.

**The encoder is injected.** Everything here — caching, manifest checking,
invalidation, normalisation — is tested against a deterministic fake, offline,
with no model and no network. The real adapter at the bottom is a thin wrapper
that imports ``sentence_transformers`` lazily, so this module imports cleanly on
a machine where decision D29's install has not been run.

Decision D25: models are pinned by **revision SHA**, never by name or tag. A hub
tag can be repointed by its author, and a corpus frozen against a floating model
is not frozen. The revision is recorded in the manifest beside the corpus hash,
and a change in either forces a re-encode rather than reusing stale vectors.

Decision D30: vectors are **cached, not committed**. Unlike the corpus — which
came from a service that can change underneath us — they are fully reproducible
from inputs that *are* committed. The manifest is committed so a stale cache is
detectable.

This module must never read the relevance judgments.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

#: What a text is being encoded *as*. Asymmetric models such as MedCPT use a
#: different encoder for a short clinical query than for a 234-word abstract,
#: so the distinction has to reach the model rather than being flattened here.
DOCUMENT = "document"
QUERY = "query"
KINDS = (DOCUMENT, QUERY)

MANIFEST = "manifest.json"
VECTORS = "vectors.f32"
ORDER = "pmids.txt"


class EmbeddingError(RuntimeError):
    pass


@runtime_checkable
class Encoder(Protocol):
    """What this project needs from an embedding model.

    Deliberately small: a name, a pinned revision, a dimension, and a way to
    turn texts into vectors. Anything satisfying this can be tested against.
    """

    name: str
    revision: str
    dimension: int

    def encode(self, texts: list[str], kind: str) -> list[list[float]]: ...


# ---------------------------------------------------------------------------
# Normalisation — so ranking is a dot product rather than a division per pair
# ---------------------------------------------------------------------------


def normalise(vector: list[float]) -> list[float]:
    length = math.sqrt(math.fsum(x * x for x in vector))
    if length == 0.0:
        raise EmbeddingError(
            "a zero-length vector cannot be normalised; the encoder returned "
            "nothing usable for some text"
        )
    return [x / length for x in vector]


# ---------------------------------------------------------------------------
# The cache
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Store:
    """Normalised document vectors in a fixed PMID order."""

    pmids: tuple[str, ...]
    vectors: tuple[tuple[float, ...], ...]
    model: str
    revision: str
    dimension: int

    def __post_init__(self):
        if len(self.pmids) != len(self.vectors):
            raise EmbeddingError(
                f"{len(self.pmids)} pmids against {len(self.vectors)} vectors"
            )

    def index_of(self) -> dict[str, int]:
        return {p: i for i, p in enumerate(self.pmids)}


def corpus_fingerprint(pmids: list[str], texts: list[str]) -> str:
    """A hash over exactly what was encoded, in the order it was encoded.

    Not the snapshot manifest's hash: this covers the text the encoder saw,
    so a change in tokenisation or field selection invalidates the cache too.
    """
    digest = hashlib.sha256()
    for pmid, text in zip(pmids, texts):
        digest.update(pmid.encode())
        digest.update(b"\0")
        digest.update(text.encode())
        digest.update(b"\0")
    return digest.hexdigest()


def write_store(directory: Path, store: Store, fingerprint: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / VECTORS).open("wb") as fh:
        for vector in store.vectors:
            fh.write(struct.pack(f"<{len(vector)}f", *vector))
    (directory / ORDER).write_text("\n".join(store.pmids) + "\n", encoding="utf-8")
    manifest = {
        "model": store.model,
        "revision": store.revision,
        "dimension": store.dimension,
        "count": len(store.pmids),
        "corpus_fingerprint": fingerprint,
        "normalised": True,
    }
    path = directory / MANIFEST
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def read_store(directory: Path, *, expect_fingerprint: str, expect_revision: str) -> Store:
    """Load a cached store, refusing anything that no longer matches its inputs."""
    path = directory / MANIFEST
    if not path.exists():
        raise EmbeddingError(f"no cached embeddings at {directory}")
    manifest = json.loads(path.read_text(encoding="utf-8"))

    if manifest["revision"] != expect_revision:
        raise EmbeddingError(
            f"cached vectors were made with model revision {manifest['revision']}, "
            f"not {expect_revision}. A hub tag can move; this cache will not be "
            "reused across revisions. Re-encode."
        )
    if manifest["corpus_fingerprint"] != expect_fingerprint:
        raise EmbeddingError(
            "the corpus has changed since these vectors were made "
            f"({manifest['corpus_fingerprint'][:12]}… on disk against "
            f"{expect_fingerprint[:12]}… now). Re-encode."
        )

    pmids = tuple(
        line for line in (directory / ORDER).read_text(encoding="utf-8").splitlines() if line
    )
    dim = manifest["dimension"]
    raw = (directory / VECTORS).read_bytes()
    expected_bytes = len(pmids) * dim * 4
    if len(raw) != expected_bytes:
        raise EmbeddingError(
            f"{VECTORS} holds {len(raw)} bytes, expected {expected_bytes} for "
            f"{len(pmids)} vectors of {dim} floats"
        )
    vectors = tuple(
        tuple(struct.unpack_from(f"<{dim}f", raw, i * dim * 4)) for i in range(len(pmids))
    )
    return Store(
        pmids=pmids,
        vectors=vectors,
        model=manifest["model"],
        revision=manifest["revision"],
        dimension=dim,
    )


def encode_corpus(
    pmids: list[str], texts: list[str], encoder: Encoder, *, batch: int = 64
) -> Store:
    """Encode every document once, normalised, in the given order."""
    if len(pmids) != len(texts):
        raise EmbeddingError(f"{len(pmids)} pmids against {len(texts)} texts")
    vectors: list[tuple[float, ...]] = []
    for start in range(0, len(texts), batch):
        chunk = texts[start : start + batch]
        encoded = encoder.encode(chunk, DOCUMENT)
        if len(encoded) != len(chunk):
            raise EmbeddingError(
                f"the encoder returned {len(encoded)} vectors for {len(chunk)} texts"
            )
        for vector in encoded:
            if len(vector) != encoder.dimension:
                raise EmbeddingError(
                    f"the encoder returned a vector of {len(vector)} floats, but "
                    f"declares dimension {encoder.dimension}"
                )
            vectors.append(tuple(normalise(list(vector))))
    return Store(
        pmids=tuple(pmids),
        vectors=tuple(vectors),
        model=encoder.name,
        revision=encoder.revision,
        dimension=encoder.dimension,
    )


# ---------------------------------------------------------------------------
# The real adapter. Imports torch only when actually constructed.
# ---------------------------------------------------------------------------

#: Decision D23/D24/D27. Pinned by revision when the install is run — the
#: placeholder below is replaced with the resolved SHA and committed, so the
#: project records exactly which weights produced its numbers.
MODELS = {
    "bio": {
        "repo": "ncbi/MedCPT-Query-Encoder",
        "article_repo": "ncbi/MedCPT-Article-Encoder",
        "revision": None,
        "asymmetric": True,
    },
    "general": {
        "repo": "sentence-transformers/all-MiniLM-L6-v2",
        "revision": None,
        "asymmetric": False,
    },
}


class SentenceTransformerEncoder:
    """Thin adapter over sentence-transformers. Construction requires D29's install.

    Everything this project does with an encoder is tested against a fake; this
    class exists only to supply real vectors, so it is deliberately almost
    logic-free.
    """

    def __init__(self, repo: str, revision: str, *, article_repo: str | None = None):
        if not revision or len(revision) < 7:
            raise EmbeddingError(
                f"refusing to load {repo!r} without a pinned revision SHA "
                "(decision D25). A hub tag can be moved by its author, and a "
                "corpus frozen against a floating model is not frozen."
            )
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - depends on D29
            raise EmbeddingError(
                "sentence-transformers is not installed. Decision D29 leaves that "
                "to the project owner:\n\n    uv add torch sentence-transformers\n"
            ) from exc
        self.name = repo
        self.revision = revision
        self._query = SentenceTransformer(repo, revision=revision)
        self._document = (
            SentenceTransformer(article_repo, revision=revision)
            if article_repo
            else self._query
        )
        self.dimension = int(self._query.get_sentence_embedding_dimension())

    def encode(self, texts: list[str], kind: str) -> list[list[float]]:
        if kind not in KINDS:
            raise EmbeddingError(f"unknown kind {kind!r}; expected one of {KINDS}")
        model = self._document if kind == DOCUMENT else self._query
        return [list(map(float, v)) for v in model.encode(texts, show_progress_bar=False)]
