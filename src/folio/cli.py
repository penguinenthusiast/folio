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
import time
from datetime import date
from pathlib import Path

from . import SNAPSHOT, embed as embed_mod, evaluate as evaluate_mod, fetch, fuse as fuse_mod
from . import manifest as manifest_mod
from . import metrics, parse, query as query_mod, records, retrieve, splits
from .audit import Audit, write_report
from .index import Index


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
# Milestone 2, part one: the keyword bar
# ---------------------------------------------------------------------------


def _load_corpus(args):
    """Verify the snapshot, then load it. Never a result on shifted data."""
    data = _data(args)
    checked, problems = manifest_mod.verify(data)
    if problems:
        print("the snapshot does not match its manifest:", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        raise SystemExit(1)
    documents = records.load_documents(data / "abstracts.jsonl")
    topics = records.load_topics(data / "topics.jsonl")
    return data, documents, topics


def cmd_index(args) -> int:
    _, documents, _ = _load_corpus(args)
    t0 = time.monotonic()
    index = Index.build(documents)
    elapsed = time.monotonic() - t0
    shape = index.shape()
    print(f"built in {elapsed:.1f}s")
    for key, value in shape.items():
        print(f"  {key.replace('_', ' '):24s} {value:,}" if isinstance(value, int)
              else f"  {key.replace('_', ' '):24s} {value}")
    return 0


def cmd_search(args) -> int:
    root = _root(args)
    _, documents, topics = _load_corpus(args)
    split = splits.load(root / "data" / "splits.json")
    wanted = set(splits.topics_in(split, args.split))
    chosen = [t for t in topics if t.number in wanted]
    if len(chosen) != len(wanted):
        print(f"split '{args.split}' names topics the snapshot lacks", file=sys.stderr)
        return 1

    index = Index.build(documents)
    runs_dir = root / "runs"
    written = []

    strategies = list(query_mod.STRATEGIES) if args.strategy == "all" else [args.strategy]
    reference = None
    for name in strategies:
        ranked = retrieve.run_strategy(index, chosen, name)
        if name == "s2":
            reference = ranked
        path = runs_dir / f"bm25-{name}.{args.split}.run"
        n = retrieve.write_run(path, ranked, f"bm25-{name}")
        written.append((path.name, n))

    if args.strategy == "all":
        control = retrieve.run_control(index, chosen)
        path = runs_dir / f"{query_mod.CONTROL}.{args.split}.run"
        written.append((path.name, retrieve.write_run(path, control, query_mod.CONTROL)))

        floor = retrieve.run_floor(reference)
        path = runs_dir / f"{query_mod.FLOOR}.{args.split}.run"
        written.append((path.name, retrieve.write_run(path, floor, query_mod.FLOOR)))

    for name, n in written:
        print(f"  {name:36s} {n:,} rows")
    return 0


def cmd_evaluate(args) -> int:
    root = _root(args)
    data, documents, topics = _load_corpus(args)
    split = splits.load(root / "data" / "splits.json")
    relevance = evaluate_mod.relevance_by_topic(data / "judgments.jsonl")
    index = Index.build(documents)
    corpus = set(documents)

    names = list(query_mod.STRATEGIES) + [query_mod.CONTROL, query_mod.FLOOR]
    scored = {}
    for name in names:
        filename = f"bm25-{name}.{args.split}.run" if name in query_mod.STRATEGIES \
            else f"{name}.{args.split}.run"
        path = root / "runs" / filename
        if not path.exists():
            print(f"missing run file {path} — run `folio search` first", file=sys.stderr)
            return 1
        run = retrieve.read_run(path)
        evaluate_mod.check_split(run, split, args.split)
        evaluate_mod.check_degeneracy(run, corpus, name)
        scored[name] = evaluate_mod.score_run(
            run, relevance, label=name, title_only=index.title_only
        )

    best, tie_note = evaluate_mod.choose_reference(scored)
    diffs = {
        "`s2` − `s1`": ("does naming the gene help?",
                        evaluate_mod.difference(scored["s2"], scored["s1"], "ndcg@10")),
        "`s3` − `s2`": ("does adding the variant help or hurt?",
                        evaluate_mod.difference(scored["s3"], scored["s2"], "ndcg@10")),
        "`s4` − `s3`": ("does the demographic add anything?",
                        evaluate_mod.difference(scored["s4"], scored["s3"], "ndcg@10")),
        f"`{best}` − control": ("how much of the score is the gene, not the disease?",
                                evaluate_mod.difference(scored[best], scored[query_mod.CONTROL], "ndcg@10")),
        f"`{best}` − floor": ("does BM25's ordering beat shuffling its own results?",
                              evaluate_mod.difference(scored[best], scored[query_mod.FLOOR], "ndcg@10")),
    }

    all_unanswerable = sorted(
        t for t, rel in relevance.items() if not any(g == 2 for g in rel.values())
    )
    in_split = set(splits.topics_in(split, args.split))
    unanswerable = [t for t in all_unanswerable if t in in_split]
    out = evaluate_mod.write_report(
        root / "reports" / "retrieval-baseline.md",
        scored, diffs, split, index.shape(), unanswerable,
        reference=best, tie_note=tie_note, all_unanswerable=all_unanswerable,
    )
    evaluate_mod.write_figures(root / "reports" / "baseline-figures.json", scored, diffs)
    print(f"wrote {out}")
    label = "reference strategy" if tie_note else "best strategy"
    print(f"  {label}: {best} at nDCG@10 {scored[best].aggregate['ndcg@10']:.4f}")
    if tie_note:
        print("  no winner declared — the top two are not distinguishable")
    for key, (_q, d) in diffs.items():
        print(f"  {key:22s} {metrics.format_difference(d)}")
    return 0


# ---------------------------------------------------------------------------
# Milestone 2, part two: the learned arms
# ---------------------------------------------------------------------------


def _require_install(what: str) -> None:
    print(
        f"{what} needs the models from decision D29, which is yours to run:\n"
        "\n    uv add torch sentence-transformers\n\n"
        "Then this command resolves each model's revision SHA, pins it, and "
        "records it in the embedding manifest.",
        file=sys.stderr,
    )


def cmd_encode(args) -> int:
    root = _root(args)
    _, documents, _ = _load_corpus(args)
    spec = embed_mod.MODELS.get(args.model)
    if spec is None:
        print(f"unknown model {args.model!r}; expected one of "
              f"{sorted(embed_mod.MODELS)}", file=sys.stderr)
        return 1
    if spec["revision"] is None:
        _require_install(f"Encoding with the {args.model!r} model")
        return 1

    pmids = sorted(documents, key=int)
    texts = [documents[p].text for p in pmids]
    fingerprint = embed_mod.corpus_fingerprint(pmids, texts)
    out = root / "data" / "embeddings" / args.model

    try:
        embed_mod.read_store(out, expect_fingerprint=fingerprint,
                             expect_revision=spec["revision"])
        print(f"cache at {out} is current; nothing to do")
        return 0
    except embed_mod.EmbeddingError as exc:
        print(f"re-encoding: {exc}")

    encoder = embed_mod.SentenceTransformerEncoder(
        spec["repo"], spec["revision"], article_repo=spec.get("article_repo")
    )
    t0 = time.monotonic()
    store = embed_mod.encode_corpus(pmids, texts, encoder)
    elapsed = time.monotonic() - t0
    path = embed_mod.write_store(out, store, fingerprint)
    print(f"encoded {len(pmids):,} documents in {elapsed:.0f}s -> {path}")
    return 0


def cmd_dense(args) -> int:
    spec = embed_mod.MODELS.get(args.model)
    if spec is None or spec["revision"] is None:
        _require_install(f"Dense retrieval with the {args.model!r} model")
        return 1
    print("not reachable until D29's install is run", file=sys.stderr)
    return 1


def cmd_rerank(args) -> int:
    _require_install("Reranking")
    return 1


def cmd_fuse(args) -> int:
    """Reciprocal rank fusion of two or more committed run files.

    This is the one learned-arm command that needs no model at all.
    """
    root = _root(args)
    names = [n.strip() for n in args.runs.split(",") if n.strip()]
    if len(names) < 2:
        print("fusion needs at least two runs, comma separated", file=sys.stderr)
        return 1

    runs = {}
    for name in names:
        path = root / "runs" / f"{name}.{args.split}.run"
        if not path.exists():
            print(f"missing run file {path}", file=sys.stderr)
            return 1
        runs[name] = {t: [p for p, _ in rows] for t, rows in retrieve.read_run(path).items()}

    fused = fuse_mod.fuse_runs(runs, limit=retrieve.DEPTH)
    ranked = [
        retrieve.Ranked(topic=t, pmids=tuple(p for p, _ in rows),
                        scores=tuple(s for _, s in rows))
        for t, rows in sorted(fused.items())
    ]
    tag = args.out or ("hybrid-" + "-".join(names))
    path = root / "runs" / f"{tag}.{args.split}.run"
    n = retrieve.write_run(path, ranked, tag)
    print(f"  {path.name:40s} {n:,} rows  (RRF k={fuse_mod.K}, {len(names)} runs)")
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

    p = sub.add_parser("index", help="build the inverted index and report its shape")
    p.set_defaults(func=cmd_index)

    p = sub.add_parser("search", help="write run files for one or all query strategies")
    p.add_argument("--strategy", default="all",
                   choices=["all", *query_mod.STRATEGIES],
                   help="which query strategy to run (default: all, plus control and floor)")
    p.add_argument("--split", default="dev", choices=list(splits.SPLIT_NAMES),
                   help="which side of the committed split (default: dev)")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("evaluate", help="score the committed run files and write the report")
    p.add_argument("--split", default="dev", choices=list(splits.SPLIT_NAMES),
                   help="which side of the committed split (default: dev)")
    p.set_defaults(func=cmd_evaluate)

    p = sub.add_parser("encode", help="encode the corpus with a pinned model (needs D29)")
    p.add_argument("--model", default="bio", choices=sorted(embed_mod.MODELS))
    p.set_defaults(func=cmd_encode)

    p = sub.add_parser("dense", help="dense retrieval run (needs D29)")
    p.add_argument("--model", default="bio", choices=sorted(embed_mod.MODELS))
    p.add_argument("--split", default="dev", choices=list(splits.SPLIT_NAMES))
    p.set_defaults(func=cmd_dense)

    p = sub.add_parser("fuse", help="reciprocal rank fusion of committed runs (no model needed)")
    p.add_argument("--runs", required=True,
                   help="comma-separated run names, e.g. bm25-s2,dense-bio")
    p.add_argument("--out", default=None, help="output run name")
    p.add_argument("--split", default="dev", choices=list(splits.SPLIT_NAMES))
    p.set_defaults(func=cmd_fuse)

    p = sub.add_parser("rerank", help="cross-encoder rerank of a run (needs D29)")
    p.add_argument("--run", default="bm25-s2")
    p.add_argument("--depth", type=int, default=100)
    p.add_argument("--split", default="dev", choices=list(splits.SPLIT_NAMES))
    p.set_defaults(func=cmd_rerank)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
