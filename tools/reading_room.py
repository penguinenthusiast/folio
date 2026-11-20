"""Build the reading room's data file from committed artefacts, or refuse.

Decision D73: this lives in ``tools/`` and not in ``src/folio/``, because
``freeze.py`` hashes ``src/folio/*.py`` and the held-out number is published
under freeze ``5bd1b588bbf09f9c``. A generator placed inside the package would
invalidate the certificate on a measurement that can never be taken again.
``tools/`` was never inside the freeze — ``tools/svgcheck.py`` has always lived
here — so this is not a boundary moved after the fact to be convenient.

What it does is a join with a conscience. It reads the run files, the answers,
the corpus and the committed figures, assembles forty cases, and **writes
nothing at all** if any of four checks fail. A half-written data file that
still renders is worse than no file, because the page would look finished.

It computes no score, produces no ranking and reaches no verdict. Every number
it emits is copied from a committed report, and one of the four checks exists
to enforce exactly that.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: The arm the freeze names. Both splits were produced by it.
RUN = "hybrid-bio"

#: The depth the gate reads and nDCG@10 scores. Not a display choice.
DEPTH = 10

OUT_DIR = ROOT / "docs" / "reading-room"
DATA_FILE = "room-data.js"
PAGE_FILE = "index.html"


class RoomError(RuntimeError):
    """A refusal. The generator writes nothing when it raises."""


# ---------------------------------------------------------------------------
# Reading the committed artefacts
# ---------------------------------------------------------------------------


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        raise RoomError(f"missing input: {path.relative_to(ROOT)}")
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise RoomError(f"{path.name} line {n} is not JSON: {exc}") from exc
    return out


def _json(path: Path) -> dict:
    if not path.exists():
        raise RoomError(f"missing input: {path.relative_to(ROOT)}")
    return json.loads(path.read_text(encoding="utf-8"))


def read_run(path: Path) -> dict[int, list[str]]:
    if not path.exists():
        raise RoomError(f"missing run file: {path.relative_to(ROOT)}")
    out: dict[int, list[str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        topic, _q, pmid, rank, _score, _tag = line.split()
        if int(rank) <= DEPTH:
            out.setdefault(int(topic), []).append(pmid)
    return out


def earlier_digest(text: str) -> str:
    marker = "Frozen system `"
    if marker not in text:
        return ""
    return text.split(marker, 1)[1].split("`", 1)[0]


# ---------------------------------------------------------------------------
# The four refusals
# ---------------------------------------------------------------------------


def check_digest(root: Path) -> str:
    """1 — the report and the freeze must name the same system.

    A page built from a report and a freeze that disagree is a page nobody can
    trace back to a run, which defeats the point of having stamped it.
    """
    report = root / "reports" / "heldout.md"
    freeze = root / "data" / "freeze.json"
    if not report.exists():
        raise RoomError("reports/heldout.md does not exist; the held-out set has "
                        "not been spent, so there is nothing to show")
    stamped = earlier_digest(report.read_text(encoding="utf-8"))
    frozen = _json(freeze).get("digest", "")
    if not stamped:
        raise RoomError("reports/heldout.md carries no freeze digest")
    if stamped != frozen:
        raise RoomError(
            f"reports/heldout.md was produced under freeze {stamped} but "
            f"data/freeze.json holds {frozen}. Building a page from the two "
            "would publish numbers nobody can trace to a run."
        )
    return stamped


def check_splits(cases: list["Case"], split: dict) -> None:
    """2 — every case must say which side it is on.

    An unlabelled case is one a reader will assume is held-out, which is the
    flattering assumption and therefore the one not to leave to chance.
    """
    known = set(split.get("dev", [])) | set(split.get("heldout", []))
    unlabelled = sorted(c.topic for c in cases if c.split not in ("dev", "heldout"))
    if unlabelled:
        raise RoomError(f"topics with no split label: {unlabelled}")
    missing = sorted(known - {c.topic for c in cases})
    if missing:
        raise RoomError(f"the split names topics the page would not show: {missing}")


def check_citations(cases: list["Case"]) -> None:
    """3 — every citation must resolve to a document the page ships.

    The check most likely to fire. In milestone 3 the model arm produced 13
    citations the assembler rejected and every one was a formatting slip — the
    identifier was retrieved and written as ``PMID 26578706``. Nothing was
    fabricated, and the check still caught all 13.
    """
    bad: list[str] = []
    for case in cases:
        shown = {p["pmid"] for p in case.passages}
        for claim in case.claims:
            for pmid in claim.get("cites", ()):
                if pmid not in shown:
                    bad.append(f"topic {case.topic} cites {pmid!r}, which is not "
                               "among the passages the page shows")
    if bad:
        raise RoomError("citations that resolve to nothing:\n  " + "\n  ".join(bad))


def check_figures(cases: list["Case"], figures: dict) -> None:
    """4 — no number may appear on the page that is not in a committed report.

    This is the project's whole discipline at its last step. A reading room
    that computes its own figures is a second measurement wearing a
    presentation's clothes.
    """
    per_topic = figures.get("per_topic", {})
    bad: list[str] = []
    for case in cases:
        if case.split != "heldout":
            continue
        recorded = per_topic.get(str(case.topic))
        if recorded is None:
            bad.append(f"topic {case.topic} has no entry in heldout-figures.json")
            continue
        for key in ("ndcg@10", "judged@10"):
            if abs(float(recorded[key]) - float(case.scores[key])) > 1e-9:
                bad.append(f"topic {case.topic} {key}: page would show "
                           f"{case.scores[key]}, the report holds {recorded[key]}")
    if bad:
        raise RoomError("figures that disagree with the report:\n  " + "\n  ".join(bad))


# ---------------------------------------------------------------------------
# The join
# ---------------------------------------------------------------------------


@dataclass
class Case:
    topic: int
    split: str
    disease: str
    gene: str
    demographic: str
    variant: dict
    verdict: dict
    passages: list[dict] = field(default_factory=list)
    claims: list[dict] = field(default_factory=list)
    note: str = ""
    scores: dict = field(default_factory=dict)

    def to_json(self) -> dict:
        return {
            "topic": self.topic, "split": self.split, "disease": self.disease,
            "gene": self.gene, "demographic": self.demographic,
            "variant": self.variant, "verdict": self.verdict,
            "passages": self.passages, "claims": self.claims,
            "note": self.note, "scores": self.scores,
        }


def build(root: Path = ROOT) -> dict:
    sys.path.insert(0, str(root / "src"))
    from folio import classify, gate, records, variants  # noqa: E402

    digest = check_digest(root)
    data = root / "data" / "trec-pm-2019"
    split = _json(root / "data" / "splits.json")
    figures = _json(root / "reports" / "heldout-figures.json")
    learned = _json(root / "reports" / "learned-figures.json")
    threshold = gate.read_thresholds(root / "data" / gate.THRESHOLDS_FILE)

    documents = records.load_documents(data / "abstracts.jsonl")
    topics = {t.number: t for t in records.load_topics(data / "topics.jsonl")}
    relevance: dict[int, dict[str, int]] = {}
    for row in _jsonl(data / "judgments.jsonl"):
        relevance.setdefault(row["topic"], {})[row["pmid"]] = row["relevance"]

    side_of = {}
    for name in ("dev", "heldout"):
        for n in split.get(name, []):
            side_of[n] = name

    cases: list[Case] = []
    for side in ("heldout", "dev"):
        run = read_run(root / "runs" / f"{RUN}.{side}.run")
        answers = {a["topic"]: a for a in
                   _jsonl(root / "runs" / "answers" / f"template.{side}.jsonl")}
        for topic in sorted(run):
            t = topics[topic]
            variant = variants.parse(t.gene)
            ranked = run[topic][:DEPTH]
            verdicts = classify.classify_ranking(
                ranked, {p: d.text for p, d in documents.items()}, variant, depth=DEPTH)
            gv = gate.decide(topic, variant, verdicts, threshold=threshold)
            answer = answers.get(topic, {})

            passages = []
            for rank, (pmid, v) in enumerate(zip(ranked, verdicts), 1):
                doc = documents[pmid]
                passages.append({
                    "pmid": pmid, "rank": rank,
                    "title": doc.title,
                    # D65: full, never clipped. A reader must be able to search
                    # the text for the variant the gate says is absent.
                    "abstract": doc.abstract,
                    "title_only": not doc.abstract.strip(),
                    "label": v.label,
                    "matched": list(v.matched),
                    "judged": relevance.get(topic, {}).get(pmid),
                })

            if side == "heldout":
                scored = figures["per_topic"][str(topic)]
            else:
                scored = learned["runs"][RUN]["per_topic"][str(topic)]
            cases.append(Case(
                topic=topic, split=side_of.get(topic, ""),
                disease=t.disease, gene=t.gene, demographic=t.demographic,
                variant={"kind": variant.kind, "display": variant.display,
                         "names_a_variant": variant.names_a_variant,
                         "remainder": variant.remainder},
                verdict={"verdict": gv.verdict, "declined": gv.declined,
                         "variant_level": gv.variant_level,
                         "gene_level": gv.gene_level, "neither": gv.neither,
                         "threshold": threshold},
                passages=passages,
                claims=[c for c in answer.get("claims", [])],
                note=answer.get("note", ""),
                scores={"ndcg@10": scored["ndcg@10"], "judged@10": scored["judged@10"],
                        "p@10": scored["p@10"], "recall@100": scored["recall@100"]},
            ))

    check_splits(cases, split)
    check_citations(cases)
    check_figures(cases, figures)

    cases.sort(key=lambda c: c.topic)
    return {
        "freeze": digest,
        "generated_from": "committed artefacts only; no score computed here",
        "run": RUN,
        "depth": DEPTH,
        "gate_threshold": threshold,
        "lead": [6, 25],
        "headline": {
            "heldout_ndcg": figures["retrieval"]["ndcg@10"],
            "dev_ndcg": figures["dev_retrieval"]["ndcg@10"],
            "difference": figures["difference"],
            "gates": figures["gates"],
            "dev_gates": figures["dev_gates"],
            "strata": figures["strata"],
            "classes": figures["classes"],
            "answers": figures["answers"],
        },
        "cases": [c.to_json() for c in cases],
    }


def slim(payload: dict) -> dict:
    """The data file without the abstracts.

    Plan 07 assumed this file would carry the passages and the page would
    render from it. Decision D69 then required the content to be in the markup
    so the page works with JavaScript disabled — at which point shipping the
    abstracts here as well would duplicate 600 KB for nothing. So the file
    keeps what a reader or a script needs to *check* the page against the
    reports — every figure, verdict and citation — and the abstracts live in
    the HTML, once. Recorded in Plan 07's revision card rather than quietly
    changed.
    """
    out = {k: v for k, v in payload.items() if k != "cases"}
    out["note"] = ("abstracts are not duplicated here; they ship in index.html, "
                   "which is the page's only source of passage text")
    out["cases"] = [
        {
            **{k: v for k, v in case.items() if k != "passages"},
            "passages": [
                {k: v for k, v in p.items() if k != "abstract"}
                for p in case["passages"]
            ],
        }
        for case in payload["cases"]
    ]
    return out


def _dump(payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True, ensure_ascii=False, indent=1)
    # U+2029 reads as a line break to str.splitlines and to some parsers; it bit
    # this project once already, in milestone 1's corpus. Escape it here too.
    return body.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def write(payload: dict, out_dir: Path = OUT_DIR) -> Path:
    """Deterministic: re-running over unchanged inputs produces no diff."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / DATA_FILE
    path.write_text(
        "/* Generated by tools/reading_room.py from committed artefacts.\n"
        "   Do not edit by hand: run the generator.\n"
        "   Passage text is not here; it is in index.html, once. */\n"
        f"window.FOLIO = {_dump(slim(payload))};\n",
        encoding="utf-8",
    )
    return path


def write_page(payload: dict, out_dir: Path = OUT_DIR) -> Path:
    """The page itself, content and all. D69: complete without JavaScript."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import room_page

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / PAGE_FILE
    path.write_text(room_page.render(payload), encoding="utf-8")
    return path


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = build(ROOT)
    except RoomError as exc:
        print(f"refusing to write the data file:\n  {exc}", file=sys.stderr)
        print("\n  Nothing was written. The existing file, if any, is untouched.",
              file=sys.stderr)
        return 1
    data = write(payload)
    page = write_page(payload)
    cases = payload["cases"]
    shown = {p["pmid"] for c in cases for p in c["passages"]}
    declined = [c["topic"] for c in cases if c["verdict"]["declined"]]
    for path in (page, data):
        print(f"wrote {path.relative_to(ROOT)}  ({path.stat().st_size / 1024:.0f} KB)")
    print(f"  freeze {payload['freeze']} · {len(cases)} cases · "
          f"{sum(len(c['passages']) for c in cases)} passage slots · "
          f"{len(shown)} unique documents")
    print(f"  declined {len(declined)} of 40: {declined}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
