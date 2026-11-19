"""The eight audit questions from Plan 01.

Counting things carefully before building on them. Each question has an answer
and a consequence if the answer comes back badly; the report states both.

Nothing here fits or retrieves anything.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .records import RELEVANCE, Document, Judgment, Topic


class AuditError(RuntimeError):
    pass


def _median(values) -> float:
    values = list(values)
    return statistics.median(values) if values else 0.0


def _fmt(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".") if x % 1 else f"{int(x)}"


# ---------------------------------------------------------------------------


@dataclass
class Audit:
    topics: list
    judgments: list
    documents: dict
    retrieved: str
    results: dict = field(default_factory=dict)

    # -- question 1 --------------------------------------------------------

    def label_spread(self) -> dict:
        labels = Counter(j.relevance for j in self.judgments)
        per_topic = Counter(j.topic for j in self.judgments)
        return {
            "judgments": len(self.judgments),
            "topics": len({j.topic for j in self.judgments}),
            "labels": {r: labels.get(r, 0) for r in sorted(RELEVANCE)},
            "per_topic_median": _median(per_topic.values()),
            "per_topic_min": min(per_topic.values()),
            "per_topic_max": max(per_topic.values()),
        }

    # -- question 2 --------------------------------------------------------

    def unanswerable_topics(self) -> dict:
        by_topic = defaultdict(Counter)
        for j in self.judgments:
            by_topic[j.topic][j.relevance] += 1
        titles = {t.number: t for t in self.topics}
        rows = []
        for number in sorted(by_topic):
            counts = by_topic[number]
            if counts[2] == 0:
                t = titles.get(number)
                rows.append(
                    {
                        "topic": number,
                        "disease": t.disease if t else "?",
                        "gene": t.gene if t else "?",
                        "judged": sum(counts.values()),
                        "definitely": counts[2],
                        "partially": counts[1],
                        "not_relevant": counts[0],
                    }
                )
        return {"count": len(rows), "topics": rows}

    # -- question 3 --------------------------------------------------------

    def empty_abstracts(self) -> dict:
        empty = {p for p, d in self.documents.items() if d.empty_abstract}
        relevant_pmids = {j.pmid for j in self.judgments if j.is_relevant}
        definitely = {j.pmid for j in self.judgments if j.relevance == 2}
        return {
            "documents": len(self.documents),
            "empty": len(empty),
            "share": len(empty) / len(self.documents) if self.documents else 0.0,
            "empty_and_relevant": len(empty & relevant_pmids),
            "empty_and_definitely_relevant": len(empty & definitely),
        }

    # -- question 4 --------------------------------------------------------

    def non_evidence(self) -> dict:
        flagged = {p: d for p, d in self.documents.items() if d.is_non_evidence}
        kinds = Counter()
        for d in flagged.values():
            for t in d.non_evidence_types:
                kinds[t] += 1
        relevant = {j.pmid for j in self.judgments if j.is_relevant}
        return {
            "flagged": len(flagged),
            "kinds": dict(kinds.most_common()),
            "flagged_and_relevant": len(set(flagged) & relevant),
        }

    # -- question 5 --------------------------------------------------------

    def variant_literacy(self) -> dict:
        """Does the topic's variant string ever appear in its relevant documents?

        This decides whether the M3 coverage gate can be built on a literal
        match, or must normalise the way Variant's normalizer does.
        """
        by_topic = defaultdict(list)
        for j in self.judgments:
            if j.is_relevant:
                by_topic[j.topic].append(j.pmid)

        rows = []
        for t in self.topics:
            pmids = by_topic.get(t.number, [])
            tokens = [tok for tok in t.variant_tokens if tok]
            symbol = t.gene_symbol
            variant_hits = gene_hits = neither = 0
            for pmid in pmids:
                doc = self.documents.get(pmid)
                if doc is None:
                    continue
                text = doc.text.lower()
                has_variant = any(
                    re.search(rf"\b{re.escape(tok.lower())}\b", text) for tok in tokens
                ) if tokens else False
                has_gene = bool(
                    symbol and re.search(rf"\b{re.escape(symbol.lower())}\b", text)
                )
                if has_variant:
                    variant_hits += 1
                if has_gene:
                    gene_hits += 1
                if not has_variant and not has_gene:
                    neither += 1
            rows.append(
                {
                    "topic": t.number,
                    "gene": t.gene,
                    "names_a_variant": bool(tokens),
                    "variant_tokens": list(tokens),
                    "relevant": len(pmids),
                    "variant_present": variant_hits,
                    "gene_present": gene_hits,
                    "neither": neither,
                }
            )

        with_relevant = [r for r in rows if r["relevant"]]
        # A topic such as `TP53` or `BRCA1` names no variant at all. Counting it
        # as "the variant never appears" would conflate two different facts and
        # send the M3 gate design the wrong way, so the two are kept apart.
        named = [r for r in with_relevant if r["names_a_variant"]]
        gene_only = [r for r in with_relevant if not r["names_a_variant"]]
        shares = [r["variant_present"] / r["relevant"] for r in named]
        gene_shares = [r["gene_present"] / r["relevant"] for r in with_relevant]
        return {
            "rows": rows,
            "topics_naming_a_variant": len(named),
            "topics_naming_no_variant": len(gene_only),
            "topics_where_a_named_variant_never_appears": sum(
                1 for r in named if r["variant_present"] == 0
            ),
            "median_variant_share_where_named": _median(shares),
            "median_gene_share": _median(gene_shares),
        }

    # -- question 6 --------------------------------------------------------

    def ceilings(self) -> dict:
        by_topic = defaultdict(Counter)
        for j in self.judgments:
            by_topic[j.topic][j.relevance] += 1
        relevant = [by_topic[n][1] + by_topic[n][2] for n in by_topic]
        definitely = [by_topic[n][2] for n in by_topic]
        rows = [
            {
                "topic": n,
                "relevant": by_topic[n][1] + by_topic[n][2],
                "definitely": by_topic[n][2],
                "recall_at_10_ceiling": min(10, by_topic[n][1] + by_topic[n][2])
                / (by_topic[n][1] + by_topic[n][2])
                if (by_topic[n][1] + by_topic[n][2])
                else 0.0,
            }
            for n in sorted(by_topic)
        ]
        return {
            "relevant_min": min(relevant),
            "relevant_median": _median(relevant),
            "relevant_max": max(relevant),
            "definitely_min": min(definitely),
            "definitely_median": _median(definitely),
            "definitely_max": max(definitely),
            "topics_under_10_definitely": sum(1 for x in definitely if x < 10),
            "topics_under_10_relevant": sum(1 for x in relevant if x < 10),
            "rows": rows,
        }

    # -- question 7 --------------------------------------------------------

    def shared_documents(self) -> dict:
        per_doc = Counter(j.pmid for j in self.judgments)
        multi = {p: c for p, c in per_doc.items() if c > 1}
        labels_per_doc = defaultdict(set)
        for j in self.judgments:
            labels_per_doc[j.pmid].add(j.relevance)
        differing = sum(1 for p in multi if len(labels_per_doc[p]) > 1)
        most = per_doc.most_common(1)[0] if per_doc else ("", 0)
        return {
            "documents": len(per_doc),
            "judged_under_more_than_one_topic": len(multi),
            "max_topics_for_one_document": most[1],
            "documents_at_max": sum(1 for c in per_doc.values() if c == most[1]),
            "multi_topic_with_differing_labels": differing,
        }

    # -- question 8 --------------------------------------------------------

    def integrity(self, missing: dict) -> dict:
        judged = {j.pmid for j in self.judgments}
        fetched = set(self.documents)
        unaccounted = sorted(judged - fetched - set(missing))
        return {
            "judged": len(judged),
            "fetched": len(fetched & judged),
            "missing": len(set(missing) & judged),
            "missing_reasons": dict(Counter(missing.values()).most_common()),
            "unaccounted": len(unaccounted),
            "balances": len(unaccounted) == 0,
            "extra_fetched_not_judged": len(fetched - judged),
        }

    # ---------------------------------------------------------------------

    def run(self, missing: dict) -> dict:
        self.results = {
            "label_spread": self.label_spread(),
            "unanswerable": self.unanswerable_topics(),
            "empty_abstracts": self.empty_abstracts(),
            "non_evidence": self.non_evidence(),
            "variant_literacy": self.variant_literacy(),
            "ceilings": self.ceilings(),
            "shared_documents": self.shared_documents(),
            "integrity": self.integrity(missing),
        }
        integrity = self.results["integrity"]
        if not integrity["balances"]:
            raise AuditError(
                f"audit question 8 fails: {integrity['unaccounted']} judged PMIDs are "
                "neither in the snapshot nor listed as missing with a reason. "
                "A silent gap would inflate precision, because a document that was "
                "never retrievable cannot be retrieved wrongly."
            )
        return self.results


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def write_report(path: Path, audit: Audit, split: dict, manifest_notes: list) -> Path:
    r = audit.results
    ls, un = r["label_spread"], r["unanswerable"]
    ea, ne = r["empty_abstracts"], r["non_evidence"]
    vl, ce = r["variant_literacy"], r["ceilings"]
    sd, it = r["shared_documents"], r["integrity"]

    L = []
    w = L.append
    w("# Folio — corpus audit")
    w("")
    w(f"TREC Precision Medicine 2019, abstracts task. Snapshot retrieved {audit.retrieved}.")
    w("")
    w("Generated by `folio audit` from the frozen snapshot. Milestone 1 fits nothing")
    w("and retrieves nothing; this report is the whole of its output besides the")
    w("snapshot itself and the pre-registration.")
    w("")

    w("## 1 · How the judgments divide")
    w("")
    w(f"**{ls['judgments']:,} judgments across {ls['topics']} topics.**")
    w("")
    w("| Label | Meaning | Count |")
    w("| --- | --- | ---: |")
    for value, name in RELEVANCE.items():
        w(f"| {value} | {name} | {ls['labels'][value]:,} |")
    w("")
    w(
        f"Judgments per topic: median {_fmt(ls['per_topic_median'])}, "
        f"min {ls['per_topic_min']}, max {ls['per_topic_max']}."
    )
    w("")

    w("## 2 · Topics with no definitely-relevant document")
    w("")
    w(
        f"**{un['count']} of {ls['topics']} topics have no document an assessor "
        "called definitely relevant.**"
    )
    w("")
    if un["topics"]:
        w("| Topic | Disease | Gene | Judged | Definitely | Partially | Not relevant |")
        w("| ---: | --- | --- | ---: | ---: | ---: | ---: |")
        for t in un["topics"]:
            w(
                f"| {t['topic']} | {t['disease']} | {t['gene']} | {t['judged']:,} | "
                f"{t['definitely']} | {t['partially']:,} | {t['not_relevant']:,} |"
            )
        w("")
        w("For these topics, returning nothing is the correct behaviour. They are kept")
        w("in the benchmark and reported separately, never dropped from a mean")
        w("(pre-registration section 4), and a system that declines them earns credit")
        w("under the abstention measure.")
    w("")

    w("## 3 · Judged documents with no abstract")
    w("")
    w(
        f"**{ea['empty']:,} of {ea['documents']:,} documents "
        f"({ea['share']*100:.1f}%) carry no abstract text at all.**"
    )
    w("")
    w(f"- Judged relevant at least once: **{ea['empty_and_relevant']:,}**")
    w(f"- Judged *definitely* relevant at least once: **{ea['empty_and_definitely_relevant']:,}**")
    w("")
    w("These were judged by an assessor who could see more than an abstract-only")
    w("retriever can. They are kept with `empty_abstract: true` and never dropped:")
    w("dropping them would shrink the denominator of every recall figure without")
    w("saying so. The second number is an upper bound on what this corpus costs a")
    w("system that reads only abstracts.")
    w("")

    w("## 4 · Retractions, errata and comments")
    w("")
    w(f"**{ne['flagged']:,} documents carry a publication type that is not primary evidence.**")
    w("")
    if ne["kinds"]:
        w("| Publication type | Documents |")
        w("| --- | ---: |")
        for kind, n in ne["kinds"].items():
            w(f"| {kind} | {n:,} |")
        w("")
    w(f"Of those, **{ne['flagged_and_relevant']:,} were judged relevant to some topic.**")
    w("A retraction notice can be relevant to a query and still be the wrong thing to")
    w("cite as evidence for a clinical claim. The flag is carried; what M3 does with")
    w("it is that milestone's decision.")
    w("")

    w("## 5 · Does the variant ever appear in the relevant documents?")
    w("")
    w("**Two different things had to be separated here, and conflating them would")
    w("have sent the M3 gate design the wrong way.**")
    w("")
    w(
        f"Of the {vl['topics_naming_a_variant'] + vl['topics_naming_no_variant']} topics, "
        f"**{vl['topics_naming_a_variant']} name a specific variant** "
        f"(`EGFR (D770N)`, `ATM deletion`) and "
        f"**{vl['topics_naming_no_variant']} name only a gene** "
        f"(`TP53`, `BRCA1`). A gene-only topic has no variant string to find, so "
        "counting it as \"the variant never appears\" would be a true number "
        "answering a question nobody asked."
    )
    w("")
    w(
        f"Among the {vl['topics_naming_a_variant']} topics that do name a variant, the "
        f"median share of relevant documents containing that variant string is "
        f"**{vl['median_variant_share_where_named']*100:.1f}%**. Across all topics the "
        f"bare **gene symbol** appears in a median of "
        f"**{vl['median_gene_share']*100:.1f}%** of relevant documents."
    )
    w("")
    w(
        f"**{vl['topics_where_a_named_variant_never_appears']} topics name a variant "
        "that appears in none of their relevant documents.**"
    )
    w("")
    w("This is the question that decides the M3 coverage gate, and the answer is that")
    w("a gate requiring a literal variant match cannot work. The gene symbol is")
    w("almost always present; the variant usually is not. So the gate has to work on")
    w("normalised forms and on the gene when no variant is named — which is Variant's")
    w("normalizer problem arriving in a new project, on free text rather than curated")
    w("records.")
    w("")
    w("Topic 6 shows why this matters. Of its 385 relevant documents, **381 name EGFR")
    w("and none names D770N**. That is the same fact the assessors recorded when they")
    w("marked all 385 merely partially relevant and none definitely relevant: the")
    w("literature is about the gene, not about this patient's change in it.")
    w("")
    w("| Topic | Gene | Names a variant | Relevant | Variant present | Gene present | Neither |")
    w("| ---: | --- | :---: | ---: | ---: | ---: | ---: |")
    for row in vl["rows"]:
        named = "yes" if row["names_a_variant"] else "no"
        present = f"{row['variant_present']:,}" if row["names_a_variant"] else "—"
        w(
            f"| {row['topic']} | {row['gene']} | {named} | {row['relevant']:,} | "
            f"{present} | {row['gene_present']:,} | {row['neither']:,} |"
        )
    w("")

    w("## 6 · Each topic's ceiling")
    w("")
    w(
        f"Relevant documents per topic run from **{ce['relevant_min']} to "
        f"{ce['relevant_max']}**, median {_fmt(ce['relevant_median'])}. "
        f"Definitely-relevant run from **{ce['definitely_min']} to "
        f"{ce['definitely_max']}**, median {_fmt(ce['definitely_median'])}."
    )
    w("")
    w(
        f"**{ce['topics_under_10_definitely']} topics have fewer than 10 "
        "definitely-relevant documents**, and "
        f"**{ce['topics_under_10_relevant']} have fewer than 10 relevant documents of "
        "any grade.**"
    )
    w("")
    w("So recall at 10 cannot reach 1 for a large part of the benchmark. Every recall")
    w("figure in this project is reported beside the ceiling the judgments allow, the")
    w("way Ligand reports enrichment beside what the base rate permits.")
    w("")

    w("## 7 · Documents judged under several topics")
    w("")
    w(
        f"**{sd['judged_under_more_than_one_topic']:,} of {sd['documents']:,} documents "
        "are judged under more than one topic.** The most-judged document appears under "
        f"**{sd['max_topics_for_one_document']} topics** "
        f"({sd['documents_at_max']} documents reach that number)."
    )
    w("")
    w(
        f"**{sd['multi_topic_with_differing_labels']:,} of them carry different labels "
        "under different topics.**"
    )
    w("")
    w("Relevance belongs to the topic-document pair, not to the paper. Any code that")
    w("caches a relevance against a PMID alone is wrong, and this count is what would")
    w("catch a parsing bug that collapsed topics together.")
    w("")

    w("## 8 · Did the corpus arrive intact?")
    w("")
    w("| | |")
    w("| --- | ---: |")
    w(f"| Judged PMIDs | {it['judged']:,} |")
    w(f"| Fetched into the snapshot | {it['fetched']:,} |")
    w(f"| Missing, with a recorded reason | {it['missing']:,} |")
    w(f"| Unaccounted for | {it['unaccounted']:,} |")
    w("")
    if it["missing_reasons"]:
        w("Reasons:")
        w("")
        for reason, n in it["missing_reasons"].items():
            w(f"- {reason}: {n:,}")
        w("")
    w("The audit fails if the last row is not zero. A silent gap would inflate")
    w("precision, because a document that was never retrievable cannot be retrieved")
    w("wrongly.")
    w("")

    w("## The split, fixed before any retrieval exists")
    w("")
    w(
        f"{len(split['dev'])} development topics and {len(split['heldout'])} held-out, "
        f"by seed `{split['seed']}`, stratified by {split['stratified_by']}."
    )
    w("")
    w(f"- **Development:** {', '.join(str(n) for n in split['dev'])}")
    w(f"- **Held-out:** {', '.join(str(n) for n in split['heldout'])}")
    w("")
    w(split["rule"])
    w("")

    if manifest_notes:
        w("## Notes recorded with the snapshot")
        w("")
        for note in manifest_notes:
            w(f"- {note}")
        w("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L).rstrip() + "\n", encoding="utf-8")
    return path
