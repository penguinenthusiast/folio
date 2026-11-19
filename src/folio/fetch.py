"""Fetch the benchmark once and freeze it.

Two sources, both public, neither needing an account or a key:

* NIST, for the 40 topics and the 18,316 relevance judgments.
* NCBI E-utilities, for the 14,103 judged PubMed records, 200 per request.

Decision D6, settled as recommended on 18 November 2026: requests identify
themselves with a generic tool name and **no email address**. NCBI invites a
contact address; it is not required at this volume (about 71 requests, once),
and the project owner's address is not sent to an outside service without
them asking for it.
"""

from __future__ import annotations

import gzip
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

TOPICS_URL = "https://trec.nist.gov/data/precmed/topics2019.xml"
QRELS_URL = "https://trec.nist.gov/data/precmed/qrels-treceval-abstracts.2019.txt"
EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

#: Decision D6 — a tool name, and deliberately no `email` parameter.
TOOL_NAME = "folio-corpus-audit"

#: NCBI asks for no more than 3 requests a second without an API key.
MIN_INTERVAL_S = 0.4

BATCH_SIZE = 200


class FetchError(RuntimeError):
    pass


@dataclass
class Fetched:
    url: str
    payload: bytes
    retrieved: str


def _open(request: urllib.request.Request, *, timeout: int, attempts: int = 4) -> bytes:
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if response.status != 200:
                    raise FetchError(f"{request.full_url}: HTTP {response.status}")
                return response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            if attempt == attempts:
                break
            time.sleep(min(2**attempt, 8))
    raise FetchError(f"{request.full_url}: giving up after {attempts} attempts: {last}")


def get(url: str, *, timeout: int = 60) -> Fetched:
    request = urllib.request.Request(url, headers={"User-Agent": TOOL_NAME})
    payload = _open(request, timeout=timeout)
    return Fetched(url=url, payload=payload, retrieved=date.today().isoformat())


def efetch_pubmed(pmids: list[str], *, timeout: int = 120) -> Fetched:
    """One efetch batch. POSTed, because a few hundred ids overflow a URL."""
    query = urllib.parse.urlencode(
        {
            "db": "pubmed",
            "id": ",".join(pmids),
            "rettype": "abstract",
            "retmode": "xml",
            "tool": TOOL_NAME,
            # No `email` parameter. Decision D6.
        }
    ).encode()
    request = urllib.request.Request(
        EFETCH_URL, data=query, headers={"User-Agent": TOOL_NAME}
    )
    payload = _open(request, timeout=timeout)
    return Fetched(url=EFETCH_URL, payload=payload, retrieved=date.today().isoformat())


def batches(pmids: list[str], size: int = BATCH_SIZE):
    for i in range(0, len(pmids), size):
        yield i // size + 1, pmids[i : i + size]


def write_gz(path: Path, payload: bytes) -> Path:
    """Store a raw response gzipped; the manifest hashes what is inside."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wb", compresslevel=9) as fh:
        fh.write(payload)
    return path


def polite_sleep(last_call: float) -> float:
    elapsed = time.monotonic() - last_call
    if elapsed < MIN_INTERVAL_S:
        time.sleep(MIN_INTERVAL_S - elapsed)
    return time.monotonic()
