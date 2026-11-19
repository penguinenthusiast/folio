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


_INSTALL_HINT = (
    "torch and sentence-transformers are not installed:\n\n"
    "    uv add torch sentence-transformers\n"
)


def _require_revision(repo: str, revision: str) -> None:
    """Decision D25. A hub tag can be moved by its author; a SHA cannot."""
    if not revision or len(revision) < 7:
        raise EmbeddingError(
            f"refusing to load {repo!r} without a pinned revision SHA (decision "
            "D25). A corpus frozen against a floating model is not frozen."
        )


@runtime_checkable
class Encoder(Protocol):
    """What this project needs from an embedding model.

    Deliberately small: a name, a pinned revision, a dimension, and a way to
    turn texts into vectors. Anything satisfying this can be tested against.
    """

    name: str
    revision: str
    dimension: int

    def encode(self, payloads: list, kind: str) -> list[list[float]]: ...

    def document_payload(self, title: str, abstract: str): ...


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


def corpus_fingerprint(pmids: list[str], payloads: list) -> str:
    """A hash over exactly what was encoded, in the order it was encoded.

    Not the snapshot manifest's hash: this covers what the encoder actually
    saw, so a change in field selection invalidates the cache too. A payload
    may be a string or a [title, abstract] pair, and the two hash differently
    even when they carry the same words — which is correct, because MedCPT is
    trained on the pair and treats it differently from the concatenation.
    """
    digest = hashlib.sha256()
    for pmid, payload in zip(pmids, payloads):
        digest.update(pmid.encode())
        digest.update(b"\0")
        parts = payload if isinstance(payload, (list, tuple)) else [payload]
        for part in parts:
            digest.update(str(part).encode())
            digest.update(b"\x1f")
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
    pmids: list[str], payloads: list, encoder: Encoder, *, batch: int = 64
) -> Store:
    """Encode every document once, normalised, in the given order.

    A payload is whatever that encoder's ``document_payload`` produced — a
    string for a sentence-transformers model, a ``[title, abstract]`` pair for
    MedCPT, which was trained on the pair.
    """
    if len(pmids) != len(payloads):
        raise EmbeddingError(f"{len(pmids)} pmids against {len(payloads)} payloads")
    vectors: list[tuple[float, ...]] = []
    for start in range(0, len(payloads), batch):
        chunk = payloads[start : start + batch]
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
#: Revisions resolved and pinned on 18 November 2026 (decision D25). The
#: general model was last republished on 2026-06-01, which is precisely why a
#: tag is not good enough.
MODELS = {
    "bio": {
        "repo": "ncbi/MedCPT-Query-Encoder",
        "revision": "d83a36cc6b8e3a5c5e9d9d6ba156808c1643dcbc",
        "article_repo": "ncbi/MedCPT-Article-Encoder",
        "article_revision": "d05a736da4bb84ee4057b7f7999485be6ed85465",
        "asymmetric": True,
        "loader": "medcpt",
    },
    "general": {
        "repo": "sentence-transformers/all-MiniLM-L6-v2",
        "revision": "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
        "asymmetric": False,
        "loader": "sentence-transformers",
    },
}


class SentenceTransformerEncoder:
    """Adapter for models published in sentence-transformers format.

    Works only when the repository ships `modules.json` and a pooling config,
    because that is what tells the library how to turn token vectors into one
    sentence vector. **MedCPT does not ship those**, which is why it has its
    own adapter below rather than going through this one.
    """

    def __init__(self, repo: str, revision: str):
        _require_revision(repo, revision)
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - depends on D29
            raise EmbeddingError(_INSTALL_HINT) from exc
        self.name = repo
        self.revision = revision
        self._model = SentenceTransformer(repo, revision=revision)
        self.dimension = int(self._model.get_sentence_embedding_dimension())

    def document_payload(self, title: str, abstract: str) -> str:
        return f"{title}\n{abstract}".strip()

    def encode(self, payloads: list, kind: str) -> list[list[float]]:
        if kind not in KINDS:
            raise EmbeddingError(f"unknown kind {kind!r}; expected one of {KINDS}")
        return [
            list(map(float, v))
            for v in self._model.encode(list(payloads), show_progress_bar=False)
        ]


class MedCPTEncoder:
    """Adapter for NCBI's MedCPT, following its model card exactly.

    **This class exists because the obvious call would have been silently
    wrong.** MedCPT publishes no sentence-transformers configuration, so
    ``SentenceTransformer("ncbi/MedCPT-Query-Encoder")`` loads it anyway and
    attaches *mean* pooling by default. MedCPT's card specifies the **[CLS]**
    last hidden state. Mean pooling over a model trained for CLS produces
    plausible vectors, a plausible score, and a quietly wrong answer — which
    is the exact failure mode this project keeps finding.

    Three details come from the card and none of them are guesses:

    * queries and articles use **different checkpoints** with different
      revisions (it is asymmetric);
    * an article is a ``[title, abstract]`` **pair**, not a concatenation;
    * ``max_length`` is **64** for a query and **512** for an article.
    """

    QUERY_MAX_TOKENS = 64
    ARTICLE_MAX_TOKENS = 512

    def __init__(self, repo: str, revision: str, article_repo: str, article_revision: str):
        _require_revision(repo, revision)
        _require_revision(article_repo, article_revision)
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
        except ImportError as exc:  # pragma: no cover - depends on D29
            raise EmbeddingError(_INSTALL_HINT) from exc

        self._torch = torch
        self.name = f"{repo}+{article_repo}"
        self.revision = f"{revision}+{article_revision}"
        self._device = (
            "mps" if torch.backends.mps.is_available()
            else "cuda" if torch.cuda.is_available()
            else "cpu"
        )
        self._q_tok = AutoTokenizer.from_pretrained(repo, revision=revision)
        self._q_model = AutoModel.from_pretrained(repo, revision=revision).to(self._device).eval()
        self._a_tok = AutoTokenizer.from_pretrained(article_repo, revision=article_revision)
        self._a_model = (
            AutoModel.from_pretrained(article_repo, revision=article_revision)
            .to(self._device).eval()
        )
        self.dimension = int(self._q_model.config.hidden_size)

    def document_payload(self, title: str, abstract: str) -> list[str]:
        """A [title, abstract] pair, as the card specifies."""
        return [title or "", abstract or ""]

    def encode(self, payloads: list, kind: str) -> list[list[float]]:
        if kind not in KINDS:
            raise EmbeddingError(f"unknown kind {kind!r}; expected one of {KINDS}")
        if kind == DOCUMENT:
            tok, model, max_len = self._a_tok, self._a_model, self.ARTICLE_MAX_TOKENS
            batch = [list(p) for p in payloads]
        else:
            tok, model, max_len = self._q_tok, self._q_model, self.QUERY_MAX_TOKENS
            batch = [str(p) for p in payloads]

        with self._torch.no_grad():
            encoded = tok(
                batch, truncation=True, padding=True, return_tensors="pt", max_length=max_len
            ).to(self._device)
            # [CLS] last hidden state — the card's representation, not mean pooling.
            out = model(**encoded).last_hidden_state[:, 0, :]
        return [[float(x) for x in row] for row in out.cpu()]


def build_encoder(key: str) -> Encoder:
    """Construct the encoder for a model key, with its pinned revisions."""
    spec = MODELS.get(key)
    if spec is None:
        raise EmbeddingError(f"unknown model {key!r}; expected one of {sorted(MODELS)}")
    if spec["loader"] == "medcpt":
        return MedCPTEncoder(
            spec["repo"], spec["revision"], spec["article_repo"], spec["article_revision"]
        )
    return SentenceTransformerEncoder(spec["repo"], spec["revision"])
