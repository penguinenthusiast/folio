"""Turn the raw NIST and PubMed responses into typed records.

Nothing here reaches the network. It reads the bytes stored under ``raw/`` so
that the snapshot can always be rebuilt from what was actually received.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from .records import Document, Judgment, RecordError, Topic

TOPIC_RE = re.compile(r"<topic\s+number=\"(\d+)\"\s*>(.*?)</topic>", re.S | re.I)


def parse_topics(payload: bytes, *, source: str) -> list[Topic]:
    """Parse the TREC topics file.

    It is a fragment with several roots, so it is read with a regex rather than
    an XML parser that would demand a single document element.
    """
    text = payload.decode("utf-8", errors="replace")
    topics: list[Topic] = []
    for number, body in TOPIC_RE.findall(text):

        def one(tag: str) -> str | None:
            m = re.search(rf"<{tag}>(.*?)</{tag}>", body, re.S | re.I)
            return m.group(1).strip() if m else None

        disease, gene, demographic = one("disease"), one("gene"), one("demographic")
        for name, value in (
            ("disease", disease),
            ("gene", gene),
            ("demographic", demographic),
        ):
            if value is None:
                raise RecordError(
                    f"{source}: topic {number}: <{name}> is missing — "
                    "a topic may not default to an empty field"
                )
        topics.append(
            Topic.from_fields(number, disease, gene, demographic, source=source)
        )
    if not topics:
        raise RecordError(f"{source}: no <topic> elements found")
    return sorted(topics, key=lambda t: t.number)


def parse_qrels(payload: bytes, *, source: str) -> list[Judgment]:
    text = payload.decode("utf-8", errors="replace")
    out: list[Judgment] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        out.append(Judgment.from_qrel_line(line, source=source, lineno=lineno))
    if not out:
        raise RecordError(f"{source}: no judgments found")
    return out


def _text_of(node) -> str:
    """All text inside an element, including nested markup such as <i>."""
    return "".join(node.itertext()).strip()


def _abstract_of(article) -> str:
    parts = []
    for node in article.iter("AbstractText"):
        label = node.attrib.get("Label")
        body = _text_of(node)
        if not body:
            continue
        parts.append(f"{label}: {body}" if label else body)
    return "\n".join(parts).strip()


def _year_of(article) -> int | None:
    for path in ("PubDate/Year", "PubDate/MedlineDate"):
        node = article.find(f".//JournalIssue/{path}")
        if node is not None and node.text:
            m = re.search(r"(1[89]\d{2}|20\d{2})", node.text)
            if m:
                return int(m.group(1))
    node = article.find(".//PubMedPubDate[@PubStatus='pubmed']/Year")
    if node is not None and node.text and node.text.isdigit():
        return int(node.text)
    return None


def parse_pubmed(payload: bytes, *, source: str) -> list[Document]:
    """Parse one efetch batch into documents.

    A record with no abstract is returned with an empty one and flagged later;
    it is never skipped (decision D7, pre-registration section 9).
    """
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise RecordError(f"{source}: not well-formed XML: {exc}") from exc

    documents: list[Document] = []
    for article in list(root.iter("PubmedArticle")) + list(root.iter("PubmedBookArticle")):
        pmid_node = article.find(".//PMID")
        if pmid_node is None or not (pmid_node.text or "").strip().isdigit():
            raise RecordError(f"{source}: an article record carries no usable <PMID>")
        pmid = pmid_node.text.strip()

        title_node = article.find(".//ArticleTitle")
        if title_node is None:
            title_node = article.find(".//BookTitle")
        title = _text_of(title_node) if title_node is not None else ""

        journal_node = article.find(".//Journal/Title")
        journal = _text_of(journal_node) if journal_node is not None else ""

        pub_types = tuple(
            sorted({_text_of(n) for n in article.iter("PublicationType") if _text_of(n)})
        )

        documents.append(
            Document(
                pmid=pmid,
                title=title,
                abstract=_abstract_of(article),
                journal=journal,
                year=_year_of(article),
                publication_types=pub_types,
            )
        )
    return documents
