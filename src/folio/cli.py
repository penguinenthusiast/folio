"""Three commands: snapshot, verify, audit.

    folio snapshot   fetch everything once and write the manifest
    folio verify     recompute every checksum
    folio audit      answer the eight questions, write reports/corpus-audit.md
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

from . import SNAPSHOT, fetch, manifest as manifest_mod, parse, records, splits
from .audit import Audit, write_report


def _root(args) -> Path:
    return Path(args.project).resolve()


def _data(args) -> Path:
    return _root(args) / "data" / SNAPSHOT


# ---------------------------------------------------------------------------


def cmd_snapshot(args) -> int:
    data = _data(args)
    raw = data / "raw"
    if (
        data.exists()
        and (data / manifest_mod.MANIFEST_NAME).exists()
        and not args.force
        and not args.from_raw
    ):
        print(
            f"a snapshot already exists at {data}\n"
            "refusing to overwrite it — a result that changes because the data was "
            "refetched is not a result. Pass --force only if you mean it.",
            file=sys.stderr,
        )
        return 1

    raw.mkdir(parents=True, exist_ok=True)
    (raw / "pubmed").mkdir(parents=True, exist_ok=True)
    notes: list[str] = []

    if args.from_raw:
        # The raw copy is never edited, so the snapshot can always be rebuilt
        # from it. This path makes good on that promise without the network.
        existing = manifest_mod.Manifest.load(data)
        retrieved = existing.retrieved
        print(f"rebuilding from raw/ — no network. Retrieved {retrieved}.")
        topics_payload = (raw / "topics2019.xml").read_bytes()
        qrels_payload = (raw / "qrels-abstracts.2019.txt").read_bytes()
    else:
        retrieved = date.today().isoformat()
        print("fetching the topics and the judgments from NIST ...")
        topics_payload = fetch.get(fetch.TOPICS_URL).payload
        qrels_payload = fetch.get(fetch.QRELS_URL).payload
        (raw / "topics2019.xml").write_bytes(topics_payload)
        (raw / "qrels-abstracts.2019.txt").write_bytes(qrels_payload)

    topics = parse.parse_topics(topics_payload, source="raw/topics2019.xml")
    judgments = parse.parse_qrels(
        qrels_payload, source="raw/qrels-abstracts.2019.txt"
    )
    pmids = sorted({j.pmid for j in judgments}, key=int)
    print(
        f"  {len(topics)} topics, {len(judgments):,} judgments, "
        f"{len(pmids):,} unique judged PMIDs"
    )

    documents: dict[str, records.Document] = {}
    total_batches = -(-len(pmids) // fetch.BATCH_SIZE)

    if args.from_raw:
        stored = sorted((raw / "pubmed").glob("efetch-*.xml.gz"))
        print(f"reparsing {len(stored)} stored PubMed batches ...")
        for n, path in enumerate(stored, 1):
            payload = manifest_mod.read_payload(path)
            for doc in parse.parse_pubmed(payload, source=f"raw/pubmed/{path.name}"):
                documents[doc.pmid] = doc
            if n % 20 == 0 or n == len(stored):
                print(f"  batch {n}/{len(stored)} — {len(documents):,} records so far")
    else:
        print(
            f"fetching {len(pmids):,} PubMed records, {fetch.BATCH_SIZE} per request "
            f"(about {total_batches} requests) ..."
        )
        last = 0.0
        for n, chunk in fetch.batches(pmids):
            last = fetch.polite_sleep(last)
            got = fetch.efetch_pubmed(chunk)
            fetch.write_gz(raw / "pubmed" / f"efetch-{n:04d}.xml.gz", got.payload)
            for doc in parse.parse_pubmed(
                got.payload, source=f"raw/pubmed/efetch-{n:04d}.xml.gz"
            ):
                documents[doc.pmid] = doc
            if n % 10 == 0 or n == total_batches:
                print(f"  batch {n}/{total_batches} — {len(documents):,} records so far")

    # Judged PMIDs that PubMed did not return, each with a reason, so that
    # audit question 8 can balance.
    missing = {p: "not returned by efetch" for p in pmids if p not in documents}
    if missing:
        print(f"  {len(missing):,} judged PMIDs were not returned; recorded with a reason")
        notes.append(
            f"{len(missing)} judged PMIDs were not returned by efetch on {retrieved} "
            "and are listed in missing.json with a reason. They are counted against "
            "every recall ceiling rather than quietly dropped."
        )
    (data / "missing.json").write_text(
        json.dumps(missing, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    print("writing the snapshot ...")
    records.write_jsonl(data / "topics.jsonl", (t.to_json() for t in topics))
    records.write_jsonl(
        data / "judgments.jsonl",
        (j.to_json() for j in sorted(judgments, key=lambda j: (j.topic, int(j.pmid)))),
    )
    records.write_jsonl(
        data / "abstracts.jsonl",
        (documents[p].to_json() for p in sorted(documents, key=int)),
    )

    split = splits.build(topics)
    splits.write(_root(args) / "data" / "splits.json", split)

    notes.append(
        "Raw PubMed responses are stored gzipped; the manifest records the sha-256 of "
        "the uncompressed payload, so the fingerprint describes what NCBI sent rather "
        "than how it is stored."
    )
    notes.append(
        "Requests identified themselves with the tool name "
        f"'{fetch.TOOL_NAME}' and no email address (decision D6)."
    )
    notes.append(
        "Abstract text was fetched on "
        f"{retrieved}; the judgments were made in 2019. A record's text can have "
        "been edited in between."
    )
    separators = sum(
        1
        for d in documents.values()
        if any(ch in d.text for ch in records.LINE_BREAKING)
    )
    if separators:
        notes.append(
            f"{separators} documents contain a Unicode line-breaking separator "
            "(U+2028, U+2029 or U+0085) in their title or abstract. JSON does not "
            "escape these, but Python's str.splitlines() treats them as line "
            "breaks, so left raw they turn one record into two for any reader "
            "that splits on lines. They are escaped on the way out and decode "
            "back to the original character."
        )

    files = [p for p in data.rglob("*") if p.is_file() and p.name != manifest_mod.MANIFEST_NAME]
    m = manifest_mod.Manifest(
        snapshot=SNAPSHOT,
        retrieved=retrieved,
        sources={
            "topics": fetch.TOPICS_URL,
            "judgments": fetch.QRELS_URL,
            "documents": fetch.EFETCH_URL,
            "efetch_batch_size": fetch.BATCH_SIZE,
            "tool": fetch.TOOL_NAME,
            "email_sent": False,
        },
        counts={
            "topics": len(topics),
            "judgments": len(judgments),
            "judged_pmids": len(pmids),
            "documents": len(documents),
            "missing": len(missing),
        },
        files=manifest_mod.build_files_index(data, files),
        notes=notes,
    )
    path = m.write(data)
    print(f"wrote {path}")
    print(
        f"  {len(topics)} topics · {len(judgments):,} judgments · "
        f"{len(documents):,} documents · {len(missing):,} missing"
    )
    return 0


def cmd_verify(args) -> int:
    data = _data(args)
    checked, problems = manifest_mod.verify(data)
    if problems:
        print(f"{len(problems)} problem(s) in {data}:", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    print(f"verified {checked} files against the manifest — every checksum matches")
    return 0


def cmd_audit(args) -> int:
    data = _data(args)
    root = _root(args)

    checked, problems = manifest_mod.verify(data)
    if problems:
        print(
            "the snapshot does not match its manifest; the audit will not run on data "
            "that changed underneath it:",
            file=sys.stderr,
        )
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1

    topics = records.load_topics(data / "topics.jsonl")
    judgments = records.load_judgments(data / "judgments.jsonl")
    documents = records.load_documents(data / "abstracts.jsonl")
    missing = json.loads((data / "missing.json").read_text(encoding="utf-8"))
    m = manifest_mod.Manifest.load(data)
    split = splits.load(root / "data" / "splits.json")

    audit = Audit(
        topics=topics, judgments=judgments, documents=documents, retrieved=m.retrieved
    )
    audit.run(missing)

    out = write_report(root / "reports" / "corpus-audit.md", audit, split, m.notes)
    (root / "reports" / "audit-figures.json").write_text(
        json.dumps(audit.results, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {out}")
    ls = audit.results["label_spread"]
    un = audit.results["unanswerable"]
    print(
        f"  {ls['judgments']:,} judgments · {ls['topics']} topics · "
        f"{un['count']} with no definitely-relevant document"
    )
    return 0


# ---------------------------------------------------------------------------


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="folio", description="Freeze and audit the Folio benchmark corpus."
    )
    parser.add_argument(
        "--project",
        default=str(Path(__file__).resolve().parents[2]),
        help="project root (default: the folio checkout)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("snapshot", help="fetch everything once and write the manifest")
    p.add_argument("--force", action="store_true", help="overwrite an existing snapshot")
    p.add_argument(
        "--from-raw",
        action="store_true",
        help="rebuild the derived files from the stored raw responses, with no network",
    )
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("verify", help="recompute every checksum")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("audit", help="answer the eight questions and write the report")
    p.set_defaults(func=cmd_audit)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
