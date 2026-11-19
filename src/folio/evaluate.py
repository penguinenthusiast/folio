"""The evaluator — the only module in milestone 2 allowed to open the judgments.

Everything that produces a ranking (``query``, ``index``, ``retrieve``) is
barred from this file's job, and the scorer itself (``metrics``) receives
relevance as an argument. Pre-registration section 8, enforced by
``tests/test_leakage_guard.py``.

It also holds the pre-registered refusals: the split guard, and the degeneracy
guard that declines to award credit to a trivially uniform run.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from . import metrics, splits
from .query import CONTROL, FLOOR, STRATEGIES
from .records import load_judgments
from .retrieve import read_run

#: Cut-offs the pre-registration fixed (section 2).
PRIMARY_K = 10
RECALL_K = 100


class EvaluationError(RuntimeError):
    pass


# ---------------------------------------------------------------------------


def relevance_by_topic(judgments_path: Path) -> dict[int, dict[str, int]]:
    """Load the answer key. The only place in M2 that does."""
    out: dict[int, dict[str, int]] = defaultdict(dict)
    for j in load_judgments(judgments_path):
        out[j.topic][j.pmid] = j.relevance
    return dict(out)


# ---------------------------------------------------------------------------
# Pre-registered refusals
# ---------------------------------------------------------------------------


def check_split(run: dict[int, list], split: dict, name: str) -> None:
    """Pre-registration section 1. Held-out topics may not be scored here."""
    splits.guard(split, name, run.keys())
    expected = set(splits.topics_in(split, name))
    missing = sorted(expected - set(run))
    if missing:
        raise EvaluationError(
            f"the run is missing {len(missing)} topic(s) from the '{name}' split: "
            f"{missing}. A mean over a subset is not the same measurement."
        )


def check_degeneracy(run: dict[int, list], corpus: set[str], label: str) -> None:
    """Ligand's precedent: a system whose output is trivially uniform earns
    no credit. This is a pre-registered refusal, not a crash."""
    problems: list[str] = []

    rankings = {topic: tuple(p for p, _ in rows) for topic, rows in run.items()}
    if len(rankings) > 1 and len(set(rankings.values())) == 1:
        problems.append(
            "every topic returned an identical ranking, so the run cannot be "
            "distinguishing between cases at all"
        )

    shallow = [t for t, rows in run.items() if len(rows) < PRIMARY_K]
    if len(shallow) > len(run) / 2:
        problems.append(
            f"{len(shallow)} of {len(run)} topics returned fewer than {PRIMARY_K} "
            "documents, so the primary metric rests on padding"
        )

    unknown: Counter = Counter()
    for topic, rows in run.items():
        for pmid, _ in rows:
            if pmid not in corpus:
                unknown[pmid] += 1
    if unknown:
        sample = ", ".join(sorted(unknown)[:5])
        problems.append(
            f"{len(unknown)} PMID(s) are not in the frozen corpus (e.g. {sample}). "
            "A ranking may only cite documents the snapshot holds."
        )

    if problems:
        raise EvaluationError(
            f"degeneracy guard refused the run '{label}':\n  - " + "\n  - ".join(problems)
        )


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


@dataclass
class Scored:
    label: str
    per_topic: dict[int, dict[str, float]]
    aggregate: dict[str, float]


def score_run(
    run: dict[int, list],
    relevance: dict[int, dict[str, int]],
    *,
    label: str,
    title_only: frozenset[str],
) -> Scored:
    per_topic: dict[int, dict[str, float]] = {}
    for topic, rows in sorted(run.items()):
        ranking = [pmid for pmid, _ in rows]
        rel = relevance.get(topic, {})
        per_topic[topic] = {
            "ndcg@10": metrics.ndcg_at_k(ranking, rel, PRIMARY_K),
            "ndcg@10_binarised": metrics.ndcg_at_k(
                ranking, metrics.binarised(rel), PRIMARY_K
            ),
            "p@10": metrics.precision_at_k(ranking, rel, PRIMARY_K),
            "recall@100": metrics.recall_at_k(ranking, rel, RECALL_K),
            "recall@100_ceiling": metrics.recall_ceiling(rel, RECALL_K),
            "judged@10": metrics.judged_at_k(ranking, rel, PRIMARY_K),
            "title_only_in_top10": sum(
                1 for pmid in ranking[:PRIMARY_K] if pmid in title_only
            ),
            "title_only_relevant_in_top10": sum(
                1
                for pmid in ranking[:PRIMARY_K]
                if pmid in title_only and rel.get(pmid, 0) > 0
            ),
            "retrieved": len(ranking),
        }
    keys = [
        "ndcg@10",
        "ndcg@10_binarised",
        "p@10",
        "recall@100",
        "recall@100_ceiling",
        "judged@10",
    ]
    aggregate = {k: metrics.mean([v[k] for v in per_topic.values()]) for k in keys}
    aggregate["title_only_in_top10"] = sum(
        v["title_only_in_top10"] for v in per_topic.values()
    )
    aggregate["title_only_relevant_in_top10"] = sum(
        v["title_only_relevant_in_top10"] for v in per_topic.values()
    )
    return Scored(label=label, per_topic=per_topic, aggregate=aggregate)


def difference(a: Scored, b: Scored, metric: str) -> dict:
    return metrics.bootstrap_difference(
        {t: v[metric] for t, v in a.per_topic.items()},
        {t: v[metric] for t, v in b.per_topic.items()},
    )


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def choose_reference(scored: dict[str, Scored]) -> tuple[str, str | None]:
    """The best strategy — unless its lead is inside the noise.

    Cohort Atlas's milestone 2 found no single stronger clinical baseline and
    refused to crown one, because naming a winner whose margin straddles zero
    is a presentational choice dressed as a result. The same rule applies
    here: when the top two cannot be told apart, the **simpler** strategy is
    the reference, and the report says so.
    """
    ordered = sorted(STRATEGIES, key=lambda s: -scored[s].aggregate["ndcg@10"])
    top, second = ordered[0], ordered[1]
    d = difference(scored[top], scored[second], "ndcg@10")
    if d["excludes_zero"]:
        return top, None
    simpler = min((top, second), key=lambda s: list(STRATEGIES).index(s))
    return simpler, (
        f"`{top}` scores higher than `{simpler}` by "
        f"{metrics.format_difference(d)} on nDCG@10, an interval containing zero. "
        f"The two cannot be told apart on these topics, so the **simpler** of them, "
        f"`{simpler}`, is used as the reference and no winner is declared."
    )


def write_report(
    path: Path,
    scored: dict[str, Scored],
    diffs: dict[str, dict],
    split: dict,
    index_shape: dict,
    unanswerable: list[int],
    reference: str,
    tie_note: str | None,
    all_unanswerable: list[int],
) -> Path:
    L: list[str] = []
    w = L.append
    best = reference

    w("# Folio — the keyword bar")
    w("")
    w(f"Milestone 2, part one. **Development topics only** — {len(split['dev'])} of 40.")
    w("No held-out topic is scored, inspected or read here.")
    w("")
    w("Nothing in this report is trained. BM25 has no parameters fitted to this")
    w("corpus, which is the point of using it as the bar.")
    w("")

    w("## The index")
    w("")
    w("| | |")
    w("| --- | ---: |")
    w(f"| Documents | {index_shape['documents']:,} |")
    w(f"| Distinct terms | {index_shape['distinct_terms']:,} |")
    w(f"| Postings | {index_shape['postings']:,} |")
    w(f"| Mean document length | {index_shape['mean_document_length']} tokens |")
    w("")

    w("## The four query strategies")
    w("")
    w("| Run | Query fields | nDCG@10 | P@10 | Recall@100 | ceiling | judged@10 |")
    w("| --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for name, description in STRATEGIES.items():
        a = scored[name].aggregate
        star = " *(reference)*" if name == best else ""
        w(
            f"| `{name}`{star} | {description} | {a['ndcg@10']:.4f} | {a['p@10']:.4f} | "
            f"{a['recall@100']:.4f} | {a['recall@100_ceiling']:.4f} | {_pct(a['judged@10'])} |"
        )
    for name, description in ((CONTROL, "scrambled gene · control"), (FLOOR, "shuffled ranking · floor")):
        a = scored[name].aggregate
        w(
            f"| `{name}` | {description} | {a['ndcg@10']:.4f} | {a['p@10']:.4f} | "
            f"{a['recall@100']:.4f} | {a['recall@100_ceiling']:.4f} | {_pct(a['judged@10'])} |"
        )
    w("")
    w("Recall@100 is printed beside the ceiling the judgments allow at that cut-off.")
    w("A topic with 422 relevant documents cannot exceed 100/422, so the two columns")
    w("have to be read together.")
    w("")
    if tie_note:
        w("**No winner is declared among the query strategies.** " + tie_note)
        w("")
    w("**What the floor is, and is not.** The shuffled run takes `s2`'s own retrieved")
    w("hundred and puts it in a random order, so it measures *ordering* and nothing")
    w("else. It is not a random baseline over the corpus — that would score near zero.")
    w("Its recall@100 is identical to `s2`'s by construction, which is the tell: the")
    w("same documents are present, only arranged by chance. Read it as \"what does")
    w("BM25's ranking add once the candidates are already found\", not as \"what does")
    w("chance give\".")
    w("")

    w("## Differences, not pairs")
    w("")
    w("Pre-registration section 5: every comparison is a difference with a percentile")
    w(f"bootstrap interval over topics ({metrics.RESAMPLES:,} resamples, seed `{metrics.SEED}`).")
    w("")
    w("| Comparison | What it asks | nDCG@10 difference |")
    w("| --- | --- | --- |")
    for key, (question, d) in diffs.items():
        w(f"| {key} | {question} | {metrics.format_difference(d)} |")
    w("")

    control_ndcg = scored[CONTROL].aggregate["ndcg@10"]
    s1_ndcg = scored["s1"].aggregate["ndcg@10"]
    w("**What the control actually says.** Scrambling the gene brings the score to")
    w(f"{control_ndcg:.4f}, against {s1_ndcg:.4f} for asking about the disease alone —")
    w("a gap of %.4f." % abs(control_ndcg - s1_ndcg))
    w("Giving the system the *wrong* gene is worth almost exactly as much as giving it")
    w("no gene at all, which is what a working control should show: the gene term is")
    w("carrying real signal rather than decorating a disease match.")
    w("")

    w("## The two topics with no definitely-relevant document")
    w("")
    w("Pre-registration section 4 keeps them in and reports them separately. On the")
    w("binarised secondary they score **exactly 0 whatever any system does**, because")
    w("there is nothing for them to find — a fact about the benchmark, not about a")
    w("retriever.")
    w("")
    if all_unanswerable:
        w(f"| Topic | nDCG@10 (`{best}`) | binarised | P@10 | judged@10 |")
        w("| ---: | ---: | ---: | ---: | ---: |")
        for topic in all_unanswerable:
            v = scored[best].per_topic.get(topic)
            if v is None:
                w(f"| {topic} | *held out — deliberately not scored* | — | — | — |")
                continue
            w(
                f"| {topic} | {v['ndcg@10']:.4f} | {v['ndcg@10_binarised']:.4f} | "
                f"{v['p@10']:.4f} | {_pct(v['judged@10'])} |"
            )
        w("")
        if len(all_unanswerable) > len(unanswerable):
            w("Topic 6 — the NSCLC / EGFR D770N case this project was scoped around — fell")
            w("on the held-out side of the committed split, so it cannot be looked at here.")
            w("That is the split doing its job: the most interesting topic is exactly the")
            w("one it would be most tempting to tune against.")
            w("")

    w("## What the title-only documents did")
    w("")
    w("Decision D22. 476 documents in the corpus are a title and nothing else, a median")
    w("of 9 words against 234 for a full record. BM25 divides by document length, so a")
    w("short document matching one query term can rank far above its evidence.")
    w("")
    w("| Run | In the top 10, across all topics | Of those, relevant |")
    w("| --- | ---: | ---: |")
    for name in list(STRATEGIES) + [CONTROL]:
        a = scored[name].aggregate
        w(
            f"| `{name}` | {a['title_only_in_top10']} | "
            f"{a['title_only_relevant_in_top10']} |"
        )
    w("")

    w("## Per-topic, for the best strategy")
    w("")
    w(f"The mean hides the shape. These are all {len(split['dev'])} development topics")
    w(f"under `{best}`, worst first.")
    w("")
    w("| Topic | nDCG@10 | P@10 | Recall@100 | ceiling | judged@10 |")
    w("| ---: | ---: | ---: | ---: | ---: | ---: |")
    rows = sorted(scored[best].per_topic.items(), key=lambda kv: kv[1]["ndcg@10"])
    for topic, v in rows:
        w(
            f"| {topic} | {v['ndcg@10']:.4f} | {v['p@10']:.4f} | {v['recall@100']:.4f} | "
            f"{v['recall@100_ceiling']:.4f} | {_pct(v['judged@10'])} |"
        )
    w("")

    w("## What this does not show")
    w("")
    w("- **Development topics only.** Nothing here is evidence of generalisation; the")
    w("  held-out twenty are untouched and are spent once, on a frozen system.")
    w("- **Unjudged documents count as not relevant**, the TREC convention. `judged@10`")
    w("  is printed beside every score so that assumption is visible rather than silent.")
    w("- **The corpus is the judged pool**, not all of PubMed. Ranking 14,097")
    w("  pre-filtered documents is an easier problem than open search.")
    w("- **No learned retrieval has been run.** Whether embeddings beat this bar is")
    w("  Plan 03's question, and this report makes no claim about it.")
    w("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L).rstrip() + "\n", encoding="utf-8")
    return path


def write_figures(path: Path, scored: dict[str, Scored], diffs: dict[str, dict]) -> Path:
    payload = {
        "runs": {
            name: {
                "aggregate": s.aggregate,
                "per_topic": {str(t): v for t, v in s.per_topic.items()},
            }
            for name, s in scored.items()
        },
        "differences": {k: v[1] for k, v in diffs.items()},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Milestone 2 part two: the learned arms, against the bar
# ---------------------------------------------------------------------------

BAR = "bm25-s2"


def write_learned_report(
    path: Path,
    scored: dict[str, Scored],
    diffs: dict[str, tuple[str, dict]],
    split: dict,
    *,
    bar: str = BAR,
    notes: list[str],
) -> Path:
    L: list[str] = []
    w = L.append
    bar_agg = scored[bar].aggregate

    w("# Folio — the learned arms")
    w("")
    w(f"Milestone 2, part two. **Development topics only** — {len(split['dev'])} of 40.")
    w("No held-out topic is scored, inspected or read here.")
    w("")
    w("Every model is pretrained and used as published. Nothing is fine-tuned on this")
    w("corpus, so there is no training set and no fitted model file. Each model is")
    w("pinned by revision SHA (decision D25).")
    w("")
    w(f"The bar is `{bar}` at nDCG@10 **{bar_agg['ndcg@10']:.4f}**.")
    w("")

    w("## Every arm, and its control")
    w("")
    w("| Arm | nDCG@10 | P@10 | Recall@100 | judged@10 | its control |")
    w("| --- | ---: | ---: | ---: | ---: | ---: |")
    for name, s in scored.items():
        if name.endswith("-control"):
            continue
        a = s.aggregate
        control = scored.get(f"{name}-control")
        ctl = f"{control.aggregate['ndcg@10']:.4f}" if control else "—"
        marker = " *(the bar)*" if name == bar else ""
        w(
            f"| `{name}`{marker} | {a['ndcg@10']:.4f} | {a['p@10']:.4f} | "
            f"{a['recall@100']:.4f} | {_pct(a['judged@10'])} | {ctl} |"
        )
    w("")
    w("A control is the same arm asked about the right disease with **another topic's")
    w("gene** (pre-registration section 6). Milestone 2 part one measured what a")
    w("collapsed control looks like: BM25's fell to 0.1076 against 0.1122 for the")
    w("disease alone. **An arm whose control does not fall toward that level is")
    w("scoring on the disease and ignoring the gene**, whatever its headline says.")
    w("")

    w("## Differences from the bar")
    w("")
    w("Pre-registration section 5: a difference with a percentile bootstrap interval")
    w(f"over topics ({metrics.RESAMPLES:,} resamples, seed `{metrics.SEED}`), never two")
    w("scores side by side.")
    w("")
    w("| Comparison | What it asks | nDCG@10 difference |")
    w("| --- | --- | --- |")
    for key, (question, d) in diffs.items():
        w(f"| {key} | {question} | {metrics.format_difference(d)} |")
    w("")

    if notes:
        w("## What the predictions said, and what happened")
        w("")
        for note in notes:
            w(f"- {note}")
        w("")

    w("## What this does not show")
    w("")
    w("- **Development topics only.** Four arms were tried here; trying several and")
    w("  keeping the best is how a result gets invented by luck. The held-out twenty")
    w("  are unread and are spent once, in milestone 4, on a frozen system.")
    w("- **No fine-tuning**, so none of these numbers reflects adaptation to this")
    w("  corpus — but the *choice* among four arms was made on these topics, and that")
    w("  choice is itself a form of fitting.")
    w("- **The corpus is the judged pool**, not all of PubMed.")
    w("- **Unjudged documents count as not relevant.** `judged@10` is printed beside")
    w("  every score so that assumption stays visible.")
    w("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L).rstrip() + "\n", encoding="utf-8")
    return path
